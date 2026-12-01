"""ערוץ טלגרם לגשר (יקיר 30.11): בוט @boohbootbot כערוץ שליטה שני לצד ntfy, מהנייח לטלפון ולהפך.
הבוט עונה רק לצ'אט המורשה (secrets/telegram_allowed_chat.txt); כל השאר נדחה בשקט ונרשם ביומן. הטוקן ב-secrets/telegram_bot.token.
    python tools/telegram_channel.py send "טקסט"     שולח הודעה ליקיר
    python tools/telegram_channel.py poll [שניות]    מאזין להודעות מורשות ומדפיס אותן (ברירת מחדל 20)
    python tools/telegram_channel.py status          בדיקת תקינות (getMe)
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
TOKEN_FILE = ROOT + "/secrets/telegram_bot.token"
CHAT_FILE = ROOT + "/secrets/telegram_allowed_chat.txt"
OFFSET_FILE = ROOT + "/agent/telegram_offset.json"
LOG = ROOT + "/agent/telegram_channel.log"


def _read(path):
    try:
        return open(path, encoding="utf-8").read().strip()
    except OSError:
        return ""


def _api(method, params=None, timeout=30):
    t = _read(TOKEN_FILE)
    if not t:
        raise RuntimeError("חסר secrets/telegram_bot.token")
    data = urllib.parse.urlencode(params or {}).encode("utf-8")
    r = urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{t}/{method}", data), timeout=timeout)
    return json.load(r)


def _log(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%F %T')} {msg}\n")


def allowed_chat():
    return _read(CHAT_FILE)


def send(text):
    """שולח ליקיר (הצ'אט המורשה). מחזיר True כשטלגרם אישר."""
    chat = allowed_chat()
    if not chat:
        raise RuntimeError("חסר מזהה צ'אט מורשה")
    return bool(_api("sendMessage", {"chat_id": chat, "text": text}).get("ok"))


def _offset():
    try:
        return int(json.load(open(OFFSET_FILE, encoding="utf-8")).get("offset", 0))
    except (OSError, ValueError):
        return 0


def poll(wait=20):
    """מושך הודעות חדשות (long polling) ומחזיר רק את אלה מהצ'אט המורשה. הודעות של אחרים נדחות ונרשמות ביומן (ללא תוכן)."""
    res = _api("getUpdates", {"offset": _offset(), "timeout": wait}, timeout=wait + 15).get("result", [])
    out = []
    chat = allowed_chat()
    for u in res:
        m = u.get("message") or {}
        cid = str((m.get("chat") or {}).get("id", ""))
        if cid == chat and m.get("text"):
            out.append({"text": m["text"], "date": m.get("date")})
        else:
            _log(f"נדחתה הודעה מצ'אט לא מורשה {cid}")
    if res:
        os.makedirs(os.path.dirname(OFFSET_FILE), exist_ok=True)
        json.dump({"offset": res[-1]["update_id"] + 1}, open(OFFSET_FILE, "w", encoding="utf-8"))
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "send":
        print(send(" ".join(sys.argv[2:])))
    elif cmd == "poll":
        print(poll(int(sys.argv[2]) if len(sys.argv) > 2 else 20))
    else:
        print(_api("getMe")["result"]["username"])
