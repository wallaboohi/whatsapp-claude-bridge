"""Topic branches (ענפי עניינים) — owner 24.11.

Everything said in recorded calls (regular + WhatsApp) and in voice notes is filed into branches:
  - a PERSON branch per contact (the phone contact name first, like tools/people.py), and
  - TOPIC branches (the bridge's fixed topics, agent/history.py TOPICS).
Each item keeps its source (call #id / voice note), time, the text and the FACTS pulled out of it (times, dates, amounts,
agreements, things to do). A branch is read newest-first, so it is always the current state, short and exact.

retrieve(text) is the precise injection: the branches the current message is about (a person named in it, a topic it
touches) -> one short block of the newest facts with their sources, so the AI answers from real, recent information and
can quote the call itself (call_transcript #id). Nothing is invented: facts are sentences that were actually said.

Usage: python -I -X utf8 agent/branches.py ingest | list | get <key> | search <query> | retrieve <text>
Data: agent/branches.db (sources: agent/phone.db recordings + identities, agent/agent.db transcripts)."""
import datetime as dt
import json
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
DB = os.environ.get("WA_BRANCHES_DB") or os.path.join(HERE, "branches.db")
PHONE_DB = os.environ.get("WA_PHONE_DB") or os.path.join(HERE, "phone.db")
AGENT_DB = os.environ.get("WA_AGENT_DB") or os.path.join(HERE, "agent.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS branches (key TEXT PRIMARY KEY, kind TEXT, title TEXT, updated_at TEXT, items INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY AUTOINCREMENT, branch_key TEXT, source TEXT, ref TEXT, ts TEXT,
    who TEXT, text TEXT, facts TEXT, UNIQUE(branch_key, source, ref));
CREATE INDEX IF NOT EXISTS items_branch_ts ON items(branch_key, ts);
CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(branch_key UNINDEXED, item_id UNINDEXED, body, tokenize='unicode61');
"""

# a sentence is a fact when it carries something you act on: a time, a date, an amount, an agreement, a task
FACT = re.compile(
    r"\b\d{1,2}:\d{2}\b|בשעה|מחר|מחרתיים|היום|הערב|בבוקר|ביום\s+[א-ו]['׳]?|\b\d{1,2}[./]\d{1,2}\b|ב-?\d{1,2}\s+ל|"
    r"₪|שקל|ש\"ח|\b\d{3,}\b|סיכמנו|נקבע|קבענו|מסכים|מאשר|אשלח|תשלח|לשלוח|צריך\s+ל|חייב|לא\s+לשכוח|תזכיר|"
    r"פגישה|להתקשר|אחזור|תחזור|כתובת|מחיר|הצעה|חוזה|תשלום", re.I)


def db():
    c = sqlite3.connect(DB, timeout=30)
    c.executescript(SCHEMA)
    return c


def _ro(path):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)


def sentences(text, segments=None):
    if segments:
        out = []
        for s in segments:
            t = (s.get("text") or "").strip()
            if t:
                out.append((t, f"{int(s.get('start', 0) // 60):02d}:{int(s.get('start', 0) % 60):02d}"))
        return out
    parts = re.split(r"(?<=[.!?])\s+|\n+", text or "")
    return [(p.strip(), None) for p in parts if p.strip()]


def facts_of(text, segments=None, limit=8):
    """Sentences that were actually said and carry something actionable (never rewritten)."""
    out, seen = [], set()
    for s, at in sentences(text, segments):
        if len(s) < 8 or not FACT.search(s):
            continue
        k = re.sub(r"\W+", "", s)[:60]
        if k in seen:
            continue
        seen.add(k)
        out.append({"text": s[:140], "at": at})
        if len(out) >= limit:
            break
    return out


def topics_of(text):
    try:
        import history
        low = (text or "").lower()
        return [t for t, kws in history.TOPICS.items() if any(k.lower() in low for k in kws)]
    except Exception:
        return []


def _person(pc, phone=None, lid=None):
    """(key, title) of a person: the phone contact name first, then WhatsApp names (agent/phone.db identities)."""
    row = None
    try:
        if phone:
            row = pc.execute("SELECT name, contact_name, wa_name, push_name, phone FROM identities WHERE phone=? LIMIT 1", (phone,)).fetchone()
        if not row and lid:
            row = pc.execute("SELECT name, contact_name, wa_name, push_name, phone FROM identities WHERE lid=? LIMIT 1", (lid,)).fetchone()
    except sqlite3.Error:
        row = None
    title = next((x for x in (row or ())[:4] if x), None) or phone or lid
    if not title:
        return None, None
    return "person:" + ((row[4] if row and row[4] else None) or phone or lid), title


def _add(c, key, kind, title, source, ref, ts, who, text, facts):
    c.execute("INSERT OR IGNORE INTO branches (key, kind, title, updated_at) VALUES (?,?,?,?)", (key, kind, title, ts))
    cur = c.execute("""INSERT OR IGNORE INTO items (branch_key, source, ref, ts, who, text, facts) VALUES (?,?,?,?,?,?,?)""",
                    (key, source, ref, ts, who, (text or "")[:4000], json.dumps(facts, ensure_ascii=False)))
    if cur.rowcount:
        c.execute("INSERT INTO items_fts (branch_key, item_id, body) VALUES (?,?,?)", (key, cur.lastrowid, f"{title} {who or ''} {text or ''}"))
        c.execute("""UPDATE branches SET title=?, items=items+1, updated_at=MAX(COALESCE(updated_at,''), ?) WHERE key=?""", (title, ts, key))
        return 1
    return 0


def _meta(c, k, v=None):
    if v is None:
        r = c.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return r[0] if r else None
    c.execute("INSERT INTO meta (k, v) VALUES (?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))


def ingest():
    """File every new transcribed call and voice note into its branches (incremental, idempotent)."""
    c = db()
    added = {"calls": 0, "voice": 0}
    pc = None
    if os.path.exists(PHONE_DB):
        pc = _ro(PHONE_DB)
        cols = {r[1] for r in pc.execute("PRAGMA table_info(recordings)")}
        has = lambda col: col in cols
        last = int(_meta(c, "last_recording") or 0)
        q = (f"SELECT id, phone, transcript, {'segments' if has('segments') else 'NULL'}, "
             f"{'started_ms' if has('started_ms') else 'NULL'}, mtime, {'source' if has('source') else 'NULL'} "
             "FROM recordings WHERE status='done' AND transcript IS NOT NULL AND id > ? ORDER BY id")
        for rid, phone, text, segs, started, mtime, source in pc.execute(q, (last,)).fetchall():
            segs = json.loads(segs) if segs else None
            ts = dt.datetime.fromtimestamp((started / 1000) if started else (mtime or 0)).isoformat(timespec="minutes")
            facts = facts_of(text, segs)
            key, title = _person(pc, phone=phone)
            src = "wa_call" if source == "whatsapp" else "call"
            ref = f"#{rid}"
            if key:
                added["calls"] += _add(c, key, "person", title, src, ref, ts, title, text, facts)
            for t in topics_of(text):
                _add(c, "topic:" + t, "topic", t, src, ref, ts, title, text, facts)
            _meta(c, "last_recording", rid)
    if os.path.exists(AGENT_DB):
        try:
            ac = _ro(AGENT_DB)
            last = int(_meta(c, "last_voice") or 0)
            rows = ac.execute("SELECT rowid, chat_jid, sender, ts, text FROM transcripts WHERE rowid > ? AND coalesce(text,'') != '' ORDER BY rowid",
                              (last,)).fetchall()
        except sqlite3.Error:
            rows = []
        for rowid, chat, sender, ts, text in rows:
            user = (sender or "").split("@")[0]
            key, title = _person(pc, phone=user, lid=user) if pc else (("person:" + user, user) if user else (None, None))
            facts = facts_of(text)
            ref = f"voice:{rowid}"
            t = str(ts or "")[:16].replace(" ", "T")
            if key:
                added["voice"] += _add(c, key, "person", title, "voice", ref, t, title, text, facts)
            for tp in topics_of(text):
                _add(c, "topic:" + tp, "topic", tp, "voice", ref, t, title, text, facts)
            _meta(c, "last_voice", rowid)
    # owner 28.11: the phone's listener (tools/phone_audio.py: dictaphone / room speech / calls kept as recordings with a transcript) files into the
    # same topic branches, so a talk with the kiosk seller reaches the "קיוסק" topic like any other talk; no new channel, no special case
    pa = os.environ.get("WA_PHONE_AUDIO_DB") or "Y:/YB-bridge-memory/phone-audio/phone_audio.db"
    if os.path.exists(pa):
        try:
            ac = _ro(pa)
            last = int(_meta(c, "last_ambient") or 0)
            rows = ac.execute("SELECT id, started, transcript FROM rec WHERE id > ? AND status='transcribed' AND coalesce(transcript,'') != '' ORDER BY id",
                              (last,)).fetchall()
        except sqlite3.Error:
            rows = []
        for rid, started, text in rows:
            facts, ref, t = facts_of(text), f"ambient:{rid}", str(started or "")[:16]
            for tp in topics_of(text):
                added["ambient"] = added.get("ambient", 0) + _add(c, "topic:" + tp, "topic", tp, "ambient", ref, t, "הקלטת סביבה", text, facts)
            _meta(c, "last_ambient", rid)
    _meta(c, "ingested_at", dt.datetime.now().isoformat(timespec="seconds"))
    c.commit()
    return {"added": added, "branches": c.execute("SELECT COUNT(*) FROM branches").fetchone()[0]}


SRC_HE = {"call": "שיחה", "wa_call": "שיחת ווצאפ", "voice": "הקלטה קולית", "ambient": "הקלטת סביבה"}


def branch(key, limit=12):
    c = db()
    b = c.execute("SELECT key, kind, title, updated_at, items FROM branches WHERE key=? OR title=?", (key, key)).fetchone()
    if not b:
        like = f"%{key}%"
        b = c.execute("SELECT key, kind, title, updated_at, items FROM branches WHERE title LIKE ? ORDER BY updated_at DESC LIMIT 1", (like,)).fetchone()
    if not b:
        return {"error": f"אין ענף בשם {key}"}
    rows = c.execute("SELECT source, ref, ts, who, facts, substr(text, 1, 240) FROM items WHERE branch_key=? ORDER BY ts DESC LIMIT ?",
                     (b[0], limit)).fetchall()
    return {"key": b[0], "kind": "אדם" if b[1] == "person" else "נושא", "title": b[2], "updated": b[3], "items": b[4],
            "latest": [{"source": SRC_HE.get(s, s), "ref": r, "when": t, "who": w, "facts": json.loads(f or "[]"), "start": x}
                       for s, r, t, w, f, x in rows]}


def branches(kind=None, limit=50):
    c = db()
    q = "SELECT key, kind, title, updated_at, items FROM branches" + (" WHERE kind=?" if kind else "") + " ORDER BY updated_at DESC LIMIT ?"
    rows = c.execute(q, ((kind,) if kind else ()) + (int(limit),)).fetchall()
    return {"branches": [{"key": k, "kind": "אדם" if t == "person" else "נושא", "title": ti, "updated": u, "items": n} for k, t, ti, u, n in rows]}


def search(query, limit=10):
    c = db()
    words = [w for w in re.findall(r"\w{2,}", query or "")]
    if not words:
        return {"results": []}
    fts = " OR ".join(f'"{w}"' for w in words)
    rows = c.execute("""SELECT i.branch_key, b.title, i.source, i.ref, i.ts, i.facts, snippet(items_fts, 2, '[', ']', '…', 12)
                        FROM items_fts f JOIN items i ON i.id = f.item_id JOIN branches b ON b.key = i.branch_key
                        WHERE items_fts MATCH ? ORDER BY i.ts DESC LIMIT ?""", (fts, int(limit))).fetchall()
    return {"results": [{"branch": t, "source": SRC_HE.get(s, s), "ref": r, "when": ts, "facts": json.loads(f or "[]"), "snippet": sn}
                        for _k, t, s, r, ts, f, sn in rows]}


def retrieve(text, max_chars=900, per_branch=3):
    """The precise injection: branches the message is about -> the newest facts, short, with sources. '' when none."""
    c = db()
    low = (text or "").lower()
    picked = []
    for key, kind, title in c.execute("SELECT key, kind, title FROM branches WHERE kind='person' ORDER BY updated_at DESC LIMIT 2000"):
        t = (title or "").strip()
        names = [t] + [w for w in t.split() if len(w) >= 3]
        if t and any(n.lower() in low for n in names):
            picked.append((key, title))
    try:   # a topic is injected only when the message clearly is about it (2+ of its words; "שעה" alone is not a meeting)
        import history
        hits = {t: sum(k.lower() in low for k in kws) for t, kws in history.TOPICS.items()}
    except Exception:
        hits = {}
    for tp, n in sorted(hits.items(), key=lambda x: -x[1]):
        if n >= 2 and c.execute("SELECT 1 FROM branches WHERE key=?", ("topic:" + tp,)).fetchone():
            picked.append(("topic:" + tp, tp))
    if not picked:
        return ""
    lines = ["📌 מידע מרוכז עדכני מענפי העניינים (משפטים שנאמרו בשיחות ובהקלטות, מהחדש לישן; ציטוט מלא: call_transcript #מספר):"]
    for key, title in picked[:4]:
        rows = c.execute("SELECT source, ref, ts, facts FROM items WHERE branch_key=? AND facts != '[]' ORDER BY ts DESC LIMIT ?",
                         (key, per_branch)).fetchall()
        if not rows:
            continue
        facts = []
        for s, r, ts, f in rows:
            for x in json.loads(f or "[]")[:2]:
                facts.append(f"{x['text']} ({SRC_HE.get(s, s)} {r}, {str(ts)[:16].replace('T', ' ')}{(' · ' + x['at']) if x.get('at') else ''})")
        if facts:
            lines.append(f"• {title}: " + " | ".join(facts))
    out = "\n".join(lines) if len(lines) > 1 else ""
    return out[:max_chars]


if __name__ == "__main__":
    cmd, args = (sys.argv[1] if len(sys.argv) > 1 else "list"), sys.argv[2:]
    if cmd == "ingest":
        out = ingest()
    elif cmd == "list":
        out = branches(args[0] if args else None)
    elif cmd == "get" and args:
        out = branch(" ".join(args))
    elif cmd == "search" and args:
        out = search(" ".join(args))
    elif cmd == "retrieve" and args:
        out = {"block": retrieve(" ".join(args))}
    else:
        print(__doc__)
        sys.exit(2)
    print(json.dumps(out, ensure_ascii=False, indent=1))
