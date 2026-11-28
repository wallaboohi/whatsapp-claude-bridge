"""A private group's OWN context (owner 28.11: "Rif gets a mechanism that builds her own context, Rita too; each one's context is hers,
unrelated to me except the bridge's rules and tools").

For one private group (Rita's, Rif's) it files the facts of ITS OWN conversation — sentences that were actually said and carry something
(an amount, a time, an agreement, a thing to do) — into a database that lives in that group's own folder (<home>/context.db). It never reads
another chat, the owner's branches, his contacts or his history. block() gives the AI of that group a short block: the memory file it keeps
(memory.md) and the facts of this conversation that match the message in front of it.

  import group_context as gc;  gc.block(msg_db_path, chat_jid, home, speaker, text)   ("" when there is nothing yet)
Incremental and idempotent: each call files only the messages it has not seen."""
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from branches import facts_of  # noqa: E402  (the same "what is a fact" rule as the owner's branches; the data is separate)


def _db(home):
    os.makedirs(home, exist_ok=True)
    c = sqlite3.connect(os.path.join(home, "context.db"), timeout=30)
    c.executescript("""CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
    CREATE TABLE IF NOT EXISTS facts(id INTEGER PRIMARY KEY AUTOINCREMENT, mid TEXT UNIQUE, ts TEXT, who TEXT, text TEXT);""")
    return c


def ingest(msg_db, chat, home, speaker, owner_name="אבא"):
    c = _db(home)
    last = (c.execute("SELECT v FROM meta WHERE k='last_ts'").fetchone() or ("",))[0]
    try:
        m = sqlite3.connect(f"file:{msg_db}?mode=ro", uri=True, timeout=30)
        rows = m.execute("SELECT id, timestamp, is_from_me, sender, content FROM messages WHERE chat_jid = ? AND timestamp > ? AND coalesce(content,'') != '' "
                         "ORDER BY timestamp LIMIT 400", (chat, last)).fetchall()
        m.close()
    except sqlite3.Error:
        return c, 0
    n = 0
    for mid, ts, mine, _sender, content in rows:
        if "━━━" in content or content.lstrip().startswith("_"):
            continue  # the bridge's own status / answer frames are not what was said
        who = owner_name if mine else speaker
        for f in facts_of(content, limit=3):
            n += c.execute("INSERT OR IGNORE INTO facts(mid, ts, who, text) VALUES (?,?,?,?)", (f"{mid}:{f['text'][:20]}", str(ts)[:16], who, f["text"])).rowcount
        last = str(ts)
    c.execute("INSERT INTO meta(k, v) VALUES('last_ts', ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (last,))
    c.commit()
    return c, n


def block(msg_db, chat, home, speaker, text, max_chars=1400):
    c, _ = ingest(msg_db, chat, home, speaker)
    words = [w for w in re.findall(r"\w{3,}", text or "")]
    rows = c.execute("SELECT ts, who, text FROM facts ORDER BY ts DESC LIMIT 300").fetchall()
    c.close()
    scored = sorted(((sum(w in t for w in words), ts, who, t) for ts, who, t in rows), key=lambda x: (x[0], x[1]), reverse=True)
    pick = [x for x in scored if x[0] > 0][:5] or [(0, ts, who, t) for ts, who, t in rows[:3]]  # what matches the message, else the newest facts
    lines = []
    try:
        mem = open(os.path.join(home, "memory.md"), encoding="utf-8").read().strip()[-1500:]
        if mem:
            lines.append(f"הזיכרון שלך על {speaker} (memory.md בתיקיית הקבוצה; אתה מעדכן אותו):\n{mem}")
    except OSError:
        pass
    if pick:
        lines.append("📌 מהשיחות הקודמות בקבוצה הזו בלבד (משפטים שנאמרו):\n" + "\n".join(f"- [{ts[5:10].replace('-', '/')} {ts[11:16]}] {who}: {t}" for _s, ts, who, t in pick))
    return "\n\n".join(lines)[:max_chars + 1500]
