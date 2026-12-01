"""One-off exempt send at a set time (owner exemption), then mirror note + optional reminder cancel.
Usage: sched_exempt_send.py <jid> <utf8 text file> "YYYY-MM-DD HH:MM" <why> [reminder_id_to_cancel]"""
import datetime as dt, json, subprocess, sys, time, urllib.request, urllib.error
ROOT = "<<YB_HOME_FWD>>/whatsapp-mcp"
CFG = json.load(open(ROOT + "/agent/config.json", encoding="utf-8"))
TOK = open(ROOT + "/whatsapp-bridge/store/api_token").read().strip()

def bridge(path, body):
    req = urllib.request.Request(CFG["bridge_url"] + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + TOK})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=180).read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return json.loads(e.read().decode() or "{}")

jid, path, at, why = sys.argv[1:5]
rid = sys.argv[5] if len(sys.argv) > 5 else ""
text = open(path, encoding="utf-8").read().strip()
while dt.datetime.now() < dt.datetime.strptime(at, "%Y-%m-%d %H:%M"):
    time.sleep(20)
try:
    bridge("/policy", {"allow": [jid]})
    res = bridge("/send", {"recipient": jid, "message": text})
finally:
    bridge("/policy", {"allow": None})
ok = bool(res.get("success"))
note = (f"🤖 🪞 *מראה · הודעה מוחרגת יצאה* (בלי טיוטה)\n🧩 אוטומציה: מקטע D · {why}\n📍 נשלחה אל: {jid} · {'✅ נשלחה' if ok else '❌ נכשלה'}\n"
        + "\n".join("> " + l for l in text.replace("🤖", "", 1).splitlines()[:6] if l.strip()))
for g in (CFG.get("log_group"),):
    if g:
        bridge("/send", {"recipient": g, "message": note})
if ok and rid:
    subprocess.run(["uv", "run", "-q", "--no-project", "python", "-I", "-X", "utf8", ROOT + "/tools/wa_remind.py", "cancel", rid])
print(json.dumps(res, ensure_ascii=False)[:200])
