package main

import (
	"context"
	"encoding/json"
	"fmt"
	"strings"
	"time"

	"go.mau.fi/whatsmeow"
	"go.mau.fi/whatsmeow/types"
)

// bulkMarker opens the text of a bulk draft card; draftCardText uses it to show the special-exception footer.
const bulkMarker = "🚨 *החרגה מיוחדת*"

type bulkItem struct {
	To   string `json:"to"`
	Name string `json:"name"`
	Text string `json:"text"`
}

// registerBulkAPI (owner 26.11.2026): ONE draft card for a list of people, each gets his own personal message on a single ✅.
// A special, loudly marked exception to "one approval = one message" that holds only for this draft and its listed recipients.
// Body: {"title": "...", "items": [{"to": "9725...", "name": "...", "text": "..."}], "card_chat": "<group jid>"}
func registerBulkAPI(client *whatsmeow.Client) {
	adminHandler("/api/bulk_draft", func(ctx context.Context, b map[string]any) (map[string]any, error) {
		var items []bulkItem
		raw, _ := json.Marshal(b["items"])
		if err := json.Unmarshal(raw, &items); err != nil || len(items) == 0 {
			return nil, fmt.Errorf("items required")
		}
		seen := map[string]bool{}
		for _, it := range items {
			if it.To == "" || it.Text == "" || it.Name == "" {
				return nil, fmt.Errorf("item without to/name/text")
			}
			if seen[it.To] {
				return nil, fmt.Errorf("duplicate recipient %s", it.Name)
			}
			seen[it.To] = true
		}
		policyMu.Lock()
		p := loadPolicy()
		policyMu.Unlock()
		card := p.cardChatFor(str(b, "card_chat"))
		title := str(b, "title")
		var sb strings.Builder
		sb.WriteString(bulkMarker + fmt.Sprintf(": אישור אחד שולח %d הודעות אישיות, כל אחד לנמען שלו בלבד.*\n", len(items)))
		sb.WriteString("_נוסח לדוגמה (הראשון ברשימה):_\n" + items[0].Text + "\n\n*הנמענים:*\n")
		for i, it := range items {
			sb.WriteString(fmt.Sprintf("%d. %s\n", i+1, it.Name))
		}
		message := sb.String()
		payload, _ := json.Marshal(map[string]any{"items": items})
		name := fmt.Sprintf("%s (%d נמענים)", title, len(items))
		r, err := globalStore.db.Exec(`INSERT INTO drafts (recipient, name, message, media_path, created, status, kind, payload, card_chat) VALUES (?, ?, ?, '', ?, 'pending', 'bulk', ?, ?)`,
			card, name, message, time.Now(), string(payload), card)
		if err != nil {
			return nil, err
		}
		id, _ := r.LastInsertId()
		jid, _ := types.ParseJID(card)
		ok, res := sendWhatsAppMessage(client, card, draftCardText(id, name, jid, message, ""), "")
		if !ok {
			return nil, fmt.Errorf("card could not be posted: %s", res)
		}
		if cid := sentID(res); cid != "" {
			globalStore.db.Exec("UPDATE drafts SET card_id = ? WHERE id = ?", cid, id)
		}
		if p.LogGroup != "" && p.LogGroup != card {
			ok2, res2 := sendWhatsAppMessage(client, p.LogGroup, "📋 _עותק לתיעוד — אפשר לאשר (✅/❌) גם כאן; האישור הראשון קובע_\n"+draftCardText(id, name, jid, message, ""), "")
			if lid := sentID(res2); ok2 && lid != "" {
				globalStore.db.Exec("UPDATE drafts SET log_card_id = ? WHERE id = ?", lid, id)
			}
		}
		return map[string]any{"draft_id": id, "recipients": len(items)}, nil
	})
}

// sendApprovedBulk sends every personal message of an approved bulk draft, one by one (paced), and reports each result.
func sendApprovedBulk(client *whatsmeow.Client, payload string) (bool, string) {
	var sp struct {
		Items []bulkItem `json:"items"`
	}
	if err := json.Unmarshal([]byte(payload), &sp); err != nil || len(sp.Items) == 0 {
		return false, "bad bulk payload"
	}
	var failed []string
	for i, it := range sp.Items {
		if ok, detail := sendCore(client, it.To, it.Text, "", "", true); !ok {
			failed = append(failed, it.Name+": "+detail)
		}
		if i < len(sp.Items)-1 {
			time.Sleep(4 * time.Second)
		}
	}
	sent := len(sp.Items) - len(failed)
	if len(failed) > 0 {
		return false, fmt.Sprintf("נשלחו %d מתוך %d. נכשלו: %s", sent, len(sp.Items), strings.Join(failed, " | "))
	}
	return true, fmt.Sprintf("נשלחו %d הודעות אישיות", sent)
}
