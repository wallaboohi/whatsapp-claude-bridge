package main

// יכולות ווצאפ נוספות (יקיר 25.11.2026): מיקום חי, מדבקה, GIF, אלבום, הודעות נעלמות, ערוצים וקהילות.
// הודעות לאחרים עוברות את אותו מסלול טיוטה/אישור כמו סקר ואירוע (buildSpecial → gate). פעולות ניהול (נעלמות, ערוצים,
// קהילות) הן על חשבון יקיר ופועלות רק בהוראתו, כמו שאר /api/* של הניהול.
// אין הודעת "בקשת מיקום" ייעודית בפרוטוקול של ווצאפ (ב-whatsmeow רק ביטול עדכון מיקום חי); מבקשים מיקום בטקסט.

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"

	"go.mau.fi/whatsmeow"
	"go.mau.fi/whatsmeow/proto/waCommon"
	"go.mau.fi/whatsmeow/proto/waE2E"
	"go.mau.fi/whatsmeow/types"
	"google.golang.org/protobuf/proto"
)

// buildMedia builds live_location / sticker / gif / album(parent). It returns handled=false for other kinds.
func buildMedia(client *whatsmeow.Client, kind string, sp specialPayload) (msg *waE2E.Message, desc string, handled bool, err error) {
	switch kind {
	case "live_location":
		if sp.Lat == 0 && sp.Lng == 0 {
			return nil, "", true, errString("live_location needs lat and lng")
		}
		l := &waE2E.LiveLocationMessage{DegreesLatitude: proto.Float64(sp.Lat), DegreesLongitude: proto.Float64(sp.Lng),
			SequenceNumber: proto.Int64(time.Now().UnixMilli())}
		if sp.Text != "" {
			l.Caption = proto.String(sp.Text)
		}
		return &waE2E.Message{LiveLocationMessage: l}, describeRich(&waE2E.Message{LiveLocationMessage: l}), true, nil
	case "sticker":
		data, ferr := readSmall(sp.File)
		if ferr != nil {
			return nil, "", true, ferr
		}
		if !strings.EqualFold(filepath.Ext(sp.File), ".webp") {
			return nil, "", true, errString("sticker file must be .webp")
		}
		up, uerr := client.Upload(context.Background(), data, whatsmeow.MediaImage)
		if uerr != nil {
			return nil, "", true, fmt.Errorf("sticker upload: %w", uerr)
		}
		st := &waE2E.StickerMessage{Mimetype: proto.String("image/webp"), URL: &up.URL, DirectPath: &up.DirectPath,
			MediaKey: up.MediaKey, FileEncSHA256: up.FileEncSHA256, FileSHA256: up.FileSHA256, FileLength: &up.FileLength}
		return &waE2E.Message{StickerMessage: st}, "🏷 מדבקה", true, nil
	case "gif":
		data, ferr := readSmall(sp.File)
		if ferr != nil {
			return nil, "", true, ferr
		}
		if !strings.EqualFold(filepath.Ext(sp.File), ".mp4") {
			return nil, "", true, errString("gif file must be a short .mp4 (WhatsApp plays GIFs as muted looping mp4)")
		}
		up, uerr := client.Upload(context.Background(), data, whatsmeow.MediaVideo)
		if uerr != nil {
			return nil, "", true, fmt.Errorf("gif upload: %w", uerr)
		}
		v := &waE2E.VideoMessage{Mimetype: proto.String("video/mp4"), URL: &up.URL, DirectPath: &up.DirectPath, MediaKey: up.MediaKey,
			FileEncSHA256: up.FileEncSHA256, FileSHA256: up.FileSHA256, FileLength: &up.FileLength, GifPlayback: proto.Bool(true)}
		if sp.Text != "" {
			v.Caption = proto.String(sp.Text)
		}
		return &waE2E.Message{VideoMessage: v}, "🎞 GIF " + sp.Text, true, nil
	case "album":
		if len(sp.Files) < 2 {
			return nil, "", true, errString("album needs at least 2 image files")
		}
		a := &waE2E.AlbumMessage{ExpectedImageCount: proto.Uint32(uint32(len(sp.Files)))}
		return &waE2E.Message{AlbumMessage: a, MessageContextInfo: &waE2E.MessageContextInfo{MessageSecret: secret32()}},
			fmt.Sprintf("🖼 אלבום: %d תמונות", len(sp.Files)), true, nil
	}
	return nil, "", false, nil
}

func readSmall(path string) ([]byte, error) {
	if path == "" {
		return nil, errString("file is required (absolute path)")
	}
	st, err := os.Stat(path)
	if err != nil || st.IsDir() {
		return nil, errString("file not found: " + path)
	}
	if st.Size() > 64<<20 {
		return nil, errString("file too large")
	}
	return os.ReadFile(path)
}

// sendAlbumChildren sends the images of an album after its parent message, linked to it (MEDIA_ALBUM association).
func sendAlbumChildren(client *whatsmeow.Client, to types.JID, parentID types.MessageID, files []string) error {
	for _, f := range files {
		data, err := readSmall(f)
		if err != nil {
			return err
		}
		up, err := client.Upload(context.Background(), data, whatsmeow.MediaImage)
		if err != nil {
			return err
		}
		img := &waE2E.ImageMessage{Mimetype: proto.String(mimeOfImage(f)), URL: &up.URL, DirectPath: &up.DirectPath, MediaKey: up.MediaKey,
			FileEncSHA256: up.FileEncSHA256, FileSHA256: up.FileSHA256, FileLength: &up.FileLength}
		assoc := waE2E.MessageAssociation_MEDIA_ALBUM
		m := &waE2E.Message{ImageMessage: img, MessageContextInfo: &waE2E.MessageContextInfo{
			MessageAssociation: &waE2E.MessageAssociation{AssociationType: &assoc,
				ParentMessageKey: &waCommon.MessageKey{RemoteJID: proto.String(to.String()), FromMe: proto.Bool(true), ID: proto.String(parentID)}}}}
		if _, err := client.SendMessage(context.Background(), to, m); err != nil {
			return err
		}
		time.Sleep(600 * time.Millisecond)
	}
	return nil
}

func mimeOfImage(p string) string {
	if strings.EqualFold(filepath.Ext(p), ".png") {
		return "image/png"
	}
	return "image/jpeg"
}

// registerCapabilities2API registers the admin-only endpoints: disappearing messages for any chat, channels, communities.
func registerCapabilities2API(client *whatsmeow.Client) {
	// {"jid","seconds":0|86400|604800|7776000} — disappearing messages in any chat (0 = off)
	adminHandler("/api/set_disappearing", func(ctx context.Context, b map[string]any) (map[string]any, error) {
		to, err := types.ParseJID(str(b, "jid"))
		if err != nil {
			return nil, err
		}
		v, ok := b["seconds"].(float64)
		if !ok {
			return nil, errString("seconds is required (0, 86400, 604800 or 7776000)")
		}
		if v != 0 && v != 86400 && v != 604800 && v != 7776000 {
			return nil, errString("seconds must be 0, 86400 (24h), 604800 (7d) or 7776000 (90d)")
		}
		return nil, client.SetDisappearingTimer(ctx, to, time.Duration(v)*time.Second, time.Now())
	})

	// {"action":"list|info|follow|unfollow|mute|messages|create", "jid"|"invite", "name","description", "mute":bool, "count":n}
	adminHandler("/api/newsletter", func(ctx context.Context, b map[string]any) (map[string]any, error) {
		jidOf := func() (types.JID, error) { return types.ParseJID(str(b, "jid")) }
		switch str(b, "action") {
		case "list":
			l, err := client.GetSubscribedNewsletters(ctx)
			return map[string]any{"newsletters": l}, err
		case "info":
			if inv := str(b, "invite"); inv != "" {
				m, err := client.GetNewsletterInfoWithInvite(ctx, inv)
				return map[string]any{"newsletter": m}, err
			}
			j, err := jidOf()
			if err != nil {
				return nil, err
			}
			m, err := client.GetNewsletterInfo(ctx, j)
			return map[string]any{"newsletter": m}, err
		case "follow", "unfollow", "mute":
			j, err := jidOf()
			if err != nil {
				return nil, err
			}
			switch str(b, "action") {
			case "follow":
				return nil, client.FollowNewsletter(ctx, j)
			case "unfollow":
				return nil, client.UnfollowNewsletter(ctx, j)
			}
			mute, _ := b["mute"].(bool)
			return nil, client.NewsletterToggleMute(ctx, j, mute)
		case "messages":
			j, err := jidOf()
			if err != nil {
				return nil, err
			}
			n := 20
			if c, ok := b["count"].(float64); ok && c > 0 && c <= 100 {
				n = int(c)
			}
			msgs, err := client.GetNewsletterMessages(ctx, j, &whatsmeow.GetNewsletterMessagesParams{Count: n})
			return map[string]any{"messages": msgs}, err
		case "create":
			if str(b, "name") == "" || textOK(str(b, "name")) != nil || textOK(str(b, "description")) != nil {
				return nil, errString("name is required (valid UTF-8 text)")
			}
			m, err := client.CreateNewsletter(ctx, whatsmeow.CreateNewsletterParams{Name: str(b, "name"), Description: str(b, "description")})
			return map[string]any{"newsletter": m}, err
		}
		return nil, errString("action must be list, info, follow, unfollow, mute, messages or create")
	})

	// {"action":"create|link|unlink|info", "name", "participants":[phones], "parent":jid, "child":jid}
	adminHandler("/api/community", func(ctx context.Context, b map[string]any) (map[string]any, error) {
		switch str(b, "action") {
		case "create":
			name := str(b, "name")
			if name == "" || len([]rune(name)) > 25 || textOK(name) != nil {
				return nil, errString("name is required (up to 25 characters, valid UTF-8)")
			}
			req := whatsmeow.ReqCreateGroup{Name: name}
			req.IsParent = true
			if ps, ok := b["participants"].([]any); ok {
				for _, p := range ps {
					if j, ok := parseUserJID(fmt.Sprint(p)); ok {
						req.Participants = append(req.Participants, j)
					}
				}
			}
			g, err := client.CreateGroup(ctx, req)
			return map[string]any{"community": g}, err
		case "link", "unlink":
			p, err := types.ParseJID(str(b, "parent"))
			if err != nil {
				return nil, err
			}
			c, err := types.ParseJID(str(b, "child"))
			if err != nil {
				return nil, err
			}
			if str(b, "action") == "link" {
				return nil, client.LinkGroup(ctx, p, c)
			}
			return nil, client.UnlinkGroup(ctx, p, c)
		case "info":
			g, err := types.ParseJID(str(b, "parent"))
			if err != nil {
				return nil, err
			}
			info, err := client.GetGroupInfo(ctx, g)
			if err != nil {
				return nil, err
			}
			subs, serr := client.GetSubGroups(ctx, g)
			out := map[string]any{"community": info, "subgroups": subs}
			if serr != nil {
				out["subgroups_error"] = serr.Error()
			}
			return out, nil
		}
		return nil, errString("action must be create, link, unlink or info")
	})
}

var _ = json.Marshal
