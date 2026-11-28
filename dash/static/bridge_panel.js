// The bridge overview card (owner 28.11: "עדכן את הלוח בהכל"): the phone, the camera roll on Y:, the recordings, the incoming-events journal, the automations registry, Shmulik.
// Injected at the top of <main>; reads /phone/status (files only, cheap) every 30 seconds. Links go to the phone control page and to the generated documents.
(function () {
  const main = document.querySelector("main");
  if (!main) return;
  const card = document.createElement("section");
  card.className = "card";
  card.id = "bridgePanel";
  card.style.margin = "10px";
  card.innerHTML = '<h2 style="margin:0 0 6px;font-size:16px">🔧 הגשר — טלפון, יומנים ואוטומציות</h2><div id="bpBody" class="note tight">טוען…</div>';
  main.insertBefore(card, main.firstChild);
  const he = { whatsapp: "ווצאפ", sms: "SMS", calls: "שיחות", recordings: "הקלטות" };
  const ch = k => he[k] || k.replace("mail:", "מייל ");
  async function refresh() {
    try {
      const s = await (await fetch("/phone/status")).json(), p = s.phone || {};
      const rec = s.recordings || {}, inb = s.inbox || {}, ph = s.photos || {}, au = s.automations || {};
      const inboxLine = Object.keys(inb).length ? Object.entries(inb).map(([k, v]) => ch(k) + " " + v).join(" · ") : "—";
      document.getElementById("bpBody").innerHTML =
        '<div>📱 <b>טלפון:</b> סוללה ' + (p.battery ?? "?") + '%' + (p.charging ? " ⚡" : "") + ' · חום מעבד ' + (p.soc_c ? Math.round(p.soc_c) : "?") + '° · Termux ' + (p.termux ? "✅" : "❌") +
        ' · Tailscale ' + (p.tailscale ? "✅" : "❌") + ' · Shizuku ' + (p.shizuku ? "✅" : "❌") + ((p.alerts || []).length ? " · ⚠️ " + p.alerts.join(", ") : "") + '</div>' +
        '<div>📸 <b>מצלמה → Y:</b> הועברו ' + (ph.on_Y ?? "?") + ' · פונו מהטלפון ' + (ph.freed ?? "?") + '</div>' +
        '<div>🎙️ <b>הקלטות היום:</b> נשמרו ' + (rec.transcribed || 0) + ' · נמחקו כרעש ' + (rec.discarded || 0) + '</div>' +
        '<div>📥 <b>נכנס היום:</b> ' + inboxLine + '</div>' +
        '<div>⚙️ <b>אוטומציות:</b> ' + (au.live ?? "?") + ' חיות, ' + (au.sending ?? "?") + ' שולחות הודעות · <b>שמוליק:</b> ' + (s.shmulik_gaps ?? "?") + ' פערים</div>' +
        '<div style="margin-top:6px"><a class="btn small primary" href="phone.html" target="_blank">📱 שליטה ומראה בטלפון</a></div>';
    } catch (e) { document.getElementById("bpBody").textContent = "לא נטען: " + e; }
  }
  refresh(); setInterval(refresh, 30000);
})();
