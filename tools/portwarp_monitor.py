"""מעקב יציבות ערוצי הטלפון (יקיר 1.12.2026): כל 5 דקות בודק ומתעד בקובץ אחד:
  - ssh דרך Portwarp (phone-pw): הצליח/נכשל והשהיה
  - tailscale ping לטלפון: הצליח/נכשל והשהיה
  - אירועי המנהרה החדשים שהטלפון שולח ל-ntfy (webhook של pwrp, נושא <topic>-pw)
יומן: agent/portwarp_monitor.jsonl (שורה לכל בדיקה). סיכום: python tools/portwarp_monitor.py summary [שעות]
אין שליחה לאף אחד; רק יומן מקומי. אם 3 בדיקות רצופות של Portwarp נכשלו, נרשמת שורת alert (ולא יותר מפעם בשעה).
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
LOG = ROOT + "/agent/portwarp_monitor.jsonl"
STATE = ROOT + "/agent/portwarp_monitor_state.json"
TOPIC_FILE = ROOT + "/secrets/phone_ntfy.topic"
TS_IP = "100.115.100.33"
NOWIN = 0x08000000


def _run(args, timeout):
    t0 = time.time()
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, creationflags=NOWIN)
        return r.returncode, (r.stdout or "") + (r.stderr or ""), round(time.time() - t0, 2)
    except Exception as e:  # noqa: BLE001
        return -1, str(e)[:80], round(time.time() - t0, 2)


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def check():
    st = _state()
    rec = {"t": time.strftime("%F %T")}
    rc, out, dt = _run(["ssh", "-o", "ConnectTimeout=20", "-o", "BatchMode=yes", "phone-pw", "echo ok"], 40)
    rec["pw_ok"] = rc == 0 and "ok" in out
    rec["pw_s"] = dt
    rc, out, dt = _run(["tailscale", "ping", "-c", "1", "--timeout", "5s", TS_IP], 20)
    rec["ts_ok"] = "pong" in out
    rec["ts_s"] = dt
    # אירועי webhook חדשים מאז הבדיקה הקודמת
    try:
        topic = open(TOPIC_FILE, encoding="utf-8").read().strip()
        since = st.get("since", "10m")
        raw = urllib.request.urlopen(f"https://ntfy.sh/{topic}-pw/json?poll=1&since={since}", timeout=15).read().decode().splitlines()
        evs, last = [], st.get("last_id")
        seen = st.get("seen", [])
        for ln in raw:
            j = json.loads(ln)
            if j.get("event") == "message" and j.get("id") not in seen:
                try:
                    body = json.loads(j.get("message", "{}"))
                except ValueError:
                    body = {}
                if body.get("event") and "test" not in str(body.get("tunnel", "")).lower():
                    evs.append(body.get("event"))
                seen.append(j.get("id"))
        rec["pw_events"] = evs
        st["seen"] = seen[-200:]
        st["since"] = "10m"
    except Exception as e:  # noqa: BLE001
        rec["pw_events_err"] = str(e)[:60]
    # רצף כשלונות
    st["fails"] = 0 if rec["pw_ok"] else st.get("fails", 0) + 1
    if st["fails"] >= 3 and time.time() - st.get("alert_t", 0) > 3600:
        rec["alert"] = "Portwarp לא עונה 3 בדיקות ברצף"
        st["alert_t"] = time.time()
    json.dump(st, open(STATE, "w", encoding="utf-8"))
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def summary(hours=24):
    cut = time.time() - hours * 3600
    rows = []
    for ln in open(LOG, encoding="utf-8"):
        r = json.loads(ln)
        if time.mktime(time.strptime(r["t"], "%Y-%m-%d %H:%M:%S")) >= cut:
            rows.append(r)
    n = len(rows)
    if not n:
        return "אין נתונים"
    pw = sum(1 for r in rows if r.get("pw_ok"))
    ts = sum(1 for r in rows if r.get("ts_ok"))
    ev = [e for r in rows for e in r.get("pw_events", [])]
    lat = sorted(r["pw_s"] for r in rows if r.get("pw_ok"))
    p50 = lat[len(lat) // 2] if lat else None
    return (f"{n} בדיקות ב-{hours} שעות | Portwarp עובד {pw}/{n} ({100 * pw // n}%), חציון שניות: {p50} | "
            f"Tailscale עובד {ts}/{n} ({100 * ts // n}%) | אירועי מנהרה: {len(ev)} {sorted(set(ev))}")


def report(hours=48):
    """סיכום מעקב שנשלח ליקיר בטלגרם ובקבוצת הלוג בווצאפ (מופעל במשימה מתוזמנת חד-פעמית)."""
    sys.path.insert(0, ROOT + "/tools")
    text = "📊 *סיכום מעקב יציבות הטלפון (Portwarp ו-Tailscale)*\n" + summary(hours)
    sent = []
    try:
        import telegram_channel as tc
        tc.send(text.replace("*", ""))
        sent.append("טלגרם")
    except Exception as e:  # noqa: BLE001
        sent.append("טלגרם נכשל: " + str(e)[:50])
    try:
        import phone_packs
        phone_packs.post(text)
        sent.append("ווצאפ")
    except Exception as e:  # noqa: BLE001
        sent.append("ווצאפ נכשל: " + str(e)[:50])
    return sent


if __name__ == "__main__":
    if sys.stdout:  # pythonw (משימה מתוזמנת ללא חלון): אין stdout
        sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:2] == ["report"]:
        res = report(int(sys.argv[2]) if len(sys.argv) > 2 else 48)
    elif sys.argv[1:2] == ["summary"]:
        res = summary(int(sys.argv[2]) if len(sys.argv) > 2 else 24)
    else:
        res = check()
    if sys.stdout:
        print(res)
