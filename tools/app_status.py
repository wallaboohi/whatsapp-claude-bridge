"""בדיקת מצב אחת לכל רכיבי הגשר-אפליקציה-טלפון (יקיר 1.12.2026): מדפיס ✅/❌ לכל רכיב, בעברית, ומה לעשות כשנכשל.
    python tools/pyenv.py run -X utf8 tools/app_status.py          (קריאה בלבד; לא נוגע במסך הטלפון)"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
NOWIN = 0x08000000


def run(args, timeout=25):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, creationflags=NOWIN)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:  # noqa: BLE001
        return -1, str(e)[:80]


def http(url, headers=None, timeout=8):
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}), timeout=timeout)
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except Exception:  # noqa: BLE001
        return 0, b""


def tok(name):
    try:
        return open(f"{ROOT}/secrets/{name}", encoding="utf-8").read().strip()
    except OSError:
        return ""


def checks():
    out = []
    add = lambda name, ok, note="", fix="": out.append((name, ok, note, fix))  # noqa: E731
    # נייח
    code, body = http("http://127.0.0.1:8807/api/ping", {"Authorization": "Bearer " + tok("app_server.token")})
    ping = json.loads(body) if code == 200 else {}
    add("שרת האפליקציה (8807)", code == 200, "" if code == 200 else f"http={code}", "Start-ScheduledTask 'YB app server'")
    add("סוכן הגשר חי (heartbeat)", bool(ping.get("agent_alive")), "", "להפעיל מחדש את הגשר")
    add("שרת הנגן (8806)", http("http://127.0.0.1:8806/")[0] == 200, "", "Start-ScheduledTask 'YB walkman server'")
    add("שרת הקול (8804)", http("http://127.0.0.1:8804/")[0] in (200, 404, 405), "", "tools/tts_server.py")
    # מנהרות
    rc, o = run(["ssh", "-o", "ConnectTimeout=20", "-o", "BatchMode=yes", "phone", "echo ok"], 40)
    add("SSH לטלפון (Tailscale)", rc == 0 and "ok" in o, o.strip()[-60:] if rc else "", "python tools/phone_station.py enqueue heal (או לפתוח את אפליקציית בוח בוט)")
    rc, o = run(["ssh", "-o", "ConnectTimeout=20", "-o", "BatchMode=yes", "phone",
                 "curl -s -o /dev/null -w '%{http_code}' -m 6 -H 'Authorization: Bearer " + tok("app_server.token") + "' http://localhost:8807/api/ping"], 40)
    add("מהטלפון אל שרת האפליקציה (מנהרת -R)", o.strip().endswith("200"), o.strip()[-40:], "Start-ScheduledTask 'YB phone tunnel'")
    rc, o = run(["tailscale", "ping", "-c", "1", "--timeout", "4s", "100.115.100.33"], 15)
    add("Tailscale (גיבוי)", "pong" in o, "", "tools/tailscale_watch.py")
    # טלפון: תהליכים
    rc, o = run(["ssh", "-o", "ConnectTimeout=20", "-o", "BatchMode=yes", "phone",
                 "pgrep -f '[b]ridge-phone.sh' | wc -l; pgrep -x sshd | wc -l; pgrep -f '[p]wrp daemon' | wc -l"], 40)
    nums = [int(x) for x in o.split() if x.isdigit()]
    add("מאזין ntfy בטלפון", len(nums) == 3 and nums[0] > 0, "", "sh ~/bin/start-listener.sh")
    add("sshd בטלפון", len(nums) == 3 and nums[1] > 0, "", "python tools/phone_station.py enqueue heal")
    # 1.12: האפליקציה כתחנת קבלה, ושתי המנהרות המגבות
    try:
        stn = json.loads(http("http://127.0.0.1:8807/api/phone/station", {"Authorization": "Bearer " + tok("app_server.token")})[1])
    except Exception:  # noqa: BLE001
        stn = {}
    add("תחנת הקבלה (האפליקציה פונה לגשר)", bool(stn.get("alive")), f"נראתה לפני {stn.get('last_seen_s')} שניות", "לפתוח את אפליקציית בוח בוט / התקנה מחדש")
    add("מנהרת האפליקציה בנייח (ציבורית)", http("http://jqkuzxrn.free.tryportwarp.cc:10017/api/ping")[0] in (200, 403), "", "Start-ScheduledTask 'YB app tunnel forward'")
    # ntfy וטלגרם
    t = tok("phone_ntfy.topic")
    code, _ = http(f"https://ntfy.sh/{t}/json?poll=1&since=1s") if t else (0, b"")
    add("ntfy.sh זמין", code == 200, "", "")
    code, body = http(f"https://api.telegram.org/bot{tok('telegram_bot.token')}/getMe") if tok("telegram_bot.token") else (0, b"")
    add("בוט טלגרם", code == 200, "", "")
    # ניטור אחרון
    try:
        last = [json.loads(x) for x in open(ROOT + "/agent/portwarp_monitor.jsonl", encoding="utf-8")][-1]
        age = time.time() - time.mktime(time.strptime(last["t"], "%Y-%m-%d %H:%M:%S"))
        add("מעקב היציבות רץ (בדיקה אחרונה)", age < 900, f"לפני {int(age // 60)} דקות", "Start-ScheduledTask 'YB portwarp monitor'")
    except Exception as e:  # noqa: BLE001
        add("מעקב היציבות רץ", False, str(e)[:50], "")
    # אתחול אוטומטי (קריאה בלבד)
    rc, o = run(["powershell", "-NoProfile", "-Command",
                 "(Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Winlogon' -Name AutoAdminLogon -EA SilentlyContinue).AutoAdminLogon"], 15)
    add("התחברות אוטומטית של הנייח אחרי הפסקת חשמל", o.strip() == "1", "כבויה: אחרי הפסקת חשמל הכל מחכה שמישהו יתחבר לנייח" if o.strip() != "1" else "",
        "החלטה של יקיר: Sysinternals Autologon (או UPS)")
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    res = checks()
    for name, ok, note, fix in res:
        print(("✅ " if ok else "❌ ") + name + (f"  [{note}]" if note else "") + (f"  ← {fix}" if (not ok and fix) else ""))
    bad = [r for r in res if not r[1]]
    print(f"\n{len(res) - len(bad)}/{len(res)} תקינים")
    sys.exit(1 if bad else 0)
