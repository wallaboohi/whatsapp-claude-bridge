"""One journal of everything that reaches the owner (owner 28.11: "הודעה נכנסה — מאיפה — מתי — מה המסר; יומן סיכום למיילים, כולם בהפרדה: לאסאםאסים, לווצאפ, לתוכן
המוקלט ועוד"). Pure code, no AI: the same journal for the bridge, a script or any provider. It feeds the future SecondBrain.

Channels (kept apart, each with its own daily file):
  whatsapp        incoming WhatsApp messages (messages.db)
  sms             SMS (agent/sms.db)
  mail:<account>  mail of each connected mailbox (Gmail API: sender, subject, snippet)
  calls           the phone's call log (in / out / missed)
  recordings      what was said and recorded (phone_audio transcripts)

    python tools/pyenv.py run tools/inbox_log.py ingest         take in everything new since the last run (all channels; each one is isolated: one failing does not stop the others)
    python tools/pyenv.py run tools/inbox_log.py day [YYYY-MM-DD]   write agent/home/inbox/<day>/<channel>.md (+ the index agent/home/INBOX.md)
    python tools/pyenv.py run tools/inbox_log.py run            ingest + today's files   (Shmulik runs this every 30 minutes)

Only a short excerpt of each message is kept (240 characters); the full text stays where it came from (messages.db, Gmail, sms.db, the transcript files).
Database: agent/inbox.db (events: ts, channel, direction, who, subject, text, ref).
"""
import datetime as dt
import json
import os
import re
import sqlite3
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
DB = ROOT + "/agent/inbox.db"
OUT = ROOT + "/agent/home/inbox"
INDEX = ROOT + "/agent/home/INBOX.md"
EXCERPT = 240
CALL_TYPES = {1: "נכנסת", 2: "יוצאת", 3: "לא נענתה", 4: "הודעה קולית", 5: "נדחתה", 6: "נחסמה"}
CHANNEL_HE = {"whatsapp": "ווצאפ", "sms": "SMS", "calls": "שיחות", "recordings": "הקלטות ותמלולים"}


def con():
    c = sqlite3.connect(DB, timeout=30)
    c.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, day TEXT, channel TEXT, direction TEXT, who TEXT, subject TEXT, text TEXT, ref TEXT, "
              "UNIQUE(channel, ref))")
    c.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)")
    return c


def meta(c, k, default=""):
    r = c.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    return r[0] if r else default


def put(c, k, v):
    c.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (k, str(v)))


def add(c, ts, channel, direction, who, subject, text, ref):
    text = " ".join(str(text or "").split())[:EXCERPT]
    try:
        c.execute("INSERT INTO events (ts, day, channel, direction, who, subject, text, ref) VALUES (?,?,?,?,?,?,?,?)",
                  (ts, ts[:10], channel, direction, who, " ".join(str(subject or "").split())[:120], text, str(ref)))
        return 1
    except sqlite3.IntegrityError:
        return 0


def ingest_whatsapp(c):
    cfg = json.load(open(ROOT + "/agent/config.json", encoding="utf-8"))
    m = sqlite3.connect(f"file:{os.path.join(cfg['store_dir'], 'messages.db')}?mode=ro", uri=True, timeout=20)
    since = meta(c, "wa_since", (dt.datetime.now() - dt.timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"))
    n, last = 0, since
    for mid, chat, sender, content, ts, media, fn in m.execute(
            "SELECT m.id, COALESCE(c.name, m.chat_jid), m.sender, m.content, substr(m.timestamp,1,19), m.media_type, m.filename FROM messages m LEFT JOIN chats c ON c.jid = m.chat_jid "
            "WHERE m.is_from_me = 0 AND substr(m.timestamp,1,19) > ? ORDER BY m.timestamp", (since.replace("T", " "),)):
        body = content or (f"[{media}] {fn or ''}" if media else "")
        n += add(c, ts.replace(" ", "T"), "whatsapp", "in", f"{sender or ''}", chat, body, mid)
        last = ts
    put(c, "wa_since", last)
    m.close()
    return n


def ingest_sms(c):
    p = ROOT + "/agent/sms.db"
    if not os.path.exists(p):
        return 0
    s = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=20)
    last = int(meta(c, "sms_id", "0") or 0)
    n = 0
    for i, sender, ts, cls, body in s.execute("SELECT id, sender, ts, cls, body FROM sms WHERE id > ? ORDER BY id", (last,)):
        n += add(c, (ts or "").replace(" ", "T")[:19] or dt.datetime.now().isoformat(timespec="seconds"), "sms", "in", sender, cls or "", body, i)
        last = i
    put(c, "sms_id", last)
    s.close()
    return n


def ingest_mail(c):
    import google_api
    import gmail
    total = 0
    for acc in gmail.connected():
        ch = f"mail:{acc}"
        try:
            from googleapiclient.discovery import build
            svc = build("gmail", "v1", credentials=google_api.creds_of(acc), cache_discovery=False)
            ids = [m["id"] for m in svc.users().messages().list(userId="me", q="in:inbox newer_than:2d", maxResults=200).execute().get("messages", [])]
            for mid in ids:
                if c.execute("SELECT 1 FROM events WHERE channel=? AND ref=?", (ch, mid)).fetchone():
                    continue
                full = svc.users().messages().get(userId="me", id=mid, format="metadata", metadataHeaders=["From", "Subject", "Date"]).execute()
                hd = {h["name"].lower(): h["value"] for h in full.get("payload", {}).get("headers", [])}
                ts = dt.datetime.fromtimestamp(int(full.get("internalDate", "0")) / 1000).isoformat(timespec="seconds")
                total += add(c, ts, ch, "in", hd.get("from", ""), hd.get("subject", ""), full.get("snippet", ""), mid)
        except Exception as e:  # one mailbox down never stops the rest
            put(c, f"err:{ch}", f"{type(e).__name__} {str(e)[:100]}")
    return total


def ingest_calls(c):
    import phone_access as pa
    rc, o = pa.adb("shell", "content query --uri content://call_log/calls --projection number:name:date:duration:type --sort 'date DESC' | head -80", timeout=60)
    if rc:
        return 0
    n = 0
    for line in o.splitlines():
        m = re.match(r"Row: \d+ number=(.*?), name=(.*?), date=(\d+), duration=(\d+), type=(\d+)", line.strip())
        if not m:
            continue
        number, name, date, dur, typ = m.groups()
        ts = dt.datetime.fromtimestamp(int(date) / 1000).isoformat(timespec="seconds")
        who = name if name and name != "NULL" else number
        n += add(c, ts, "calls", "in" if typ in ("1", "3", "5") else "out", who, CALL_TYPES.get(int(typ), typ), f"{number} · {int(dur)} שניות", f"{date}-{number}")
    return n


def ingest_recordings(c):
    p = "Y:/YB-bridge-memory/phone-audio/phone_audio.db"
    if not os.path.exists(p):
        return 0
    r = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=20)
    last = int(meta(c, "rec_id", "0") or 0)
    n = 0
    for rid, started, kind, source, secs, text in r.execute("SELECT id, started, kind, source, seconds, transcript FROM rec WHERE status='transcribed' AND id > ? ORDER BY id", (last,)):
        if text:
            n += add(c, started, "recordings", "in", f"{kind}/{source}", f"{int(secs or 0)} שניות", text, rid)
        last = rid
    put(c, "rec_id", last)
    r.close()
    return n


def ingest():
    c = con()
    res = {}
    for name, fn in (("whatsapp", ingest_whatsapp), ("sms", ingest_sms), ("mail", ingest_mail), ("calls", ingest_calls), ("recordings", ingest_recordings)):
        try:
            res[name] = fn(c)
        except Exception as e:
            res[name] = f"error {type(e).__name__} {str(e)[:80]}"
        c.commit()
    return res


def write_day(day=None):
    day = day or dt.date.today().isoformat()
    c = con()
    folder = f"{OUT}/{day}"
    os.makedirs(folder, exist_ok=True)
    rows = c.execute("SELECT channel, substr(ts,12,5), direction, who, subject, text FROM events WHERE day=? ORDER BY ts", (day,)).fetchall()
    by = {}
    for r in rows:
        by.setdefault(r[0], []).append(r)
    for ch, items in by.items():
        name = CHANNEL_HE.get(ch, ch.replace("mail:", "מייל · "))
        L = [f"# {name} — {day} ({len(items)})", "", "נוצר אוטומטית ע\"י `tools/inbox_log.py` (קוד). קטע קצר מכל הודעה; המלא במקור.", ""]
        for _, hm, d, who, subj, text in items:
            L.append(f"- {hm} · {'←' if d == 'in' else '→'} **{who or '?'}**" + (f" · {subj}" if subj else "") + (f" — {text}" if text else ""))
        open(f"{folder}/{ch.replace(':', '-')}.md", "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    # the index: the last 7 days, one line per channel
    days = [r[0] for r in c.execute("SELECT DISTINCT day FROM events ORDER BY day DESC LIMIT 7")]
    L = ["# יומן אירועים נכנסים (אינדקס; נוצר אוטומטית ע\"י `tools/inbox_log.py`)", "",
         "מה הגיע, ממי, מתי ומה המסר, בהפרדה לפי ערוץ. קובץ לכל ערוץ ביום: `agent/home/inbox/<יום>/<ערוץ>.md`.", ""]
    for d in days:
        cnt = c.execute("SELECT channel, COUNT(*) FROM events WHERE day=? GROUP BY channel ORDER BY channel", (d,)).fetchall()
        L.append(f"- **{d}** — " + " · ".join(f"{CHANNEL_HE.get(ch, ch.replace('mail:', 'מייל '))} {n}" for ch, n in cnt))
    errs = c.execute("SELECT k, v FROM meta WHERE k LIKE 'err:%'").fetchall()
    if errs:
        L += ["", "## ערוצים עם שגיאה אחרונה"] + [f"- {k[4:]}: {v}" for k, v in errs]
    open(INDEX, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    return {"day": day, "events": len(rows), "channels": {k: len(v) for k, v in by.items()}}


if __name__ == "__main__":
    a = sys.argv[1:] or ["run"]
    if a[0] == "ingest":
        print(json.dumps(ingest(), ensure_ascii=False))
    elif a[0] == "day":
        print(json.dumps(write_day(a[1] if len(a) > 1 else None), ensure_ascii=False))
    else:
        print(json.dumps({"ingest": ingest(), "day": write_day()}, ensure_ascii=False))
