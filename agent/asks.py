"""Owner 19.11.2026 21:14: "בנה מנגנון בגשר לנושאים שאני מעלה ולא מתממשים בקוד מכל סיבה".

Every request the owner writes in a control group is kept (agent.db, table owner_asks) until it is closed:
  - a commit in the bridge / ppe-tracker repo that cites the minute of the message ("owner 19.11 21:14") is only NOTED on it
    (owner 23.11 evening: a request ends when it has an answer — nothing closes by itself);
  - by the AI that did the work: `python tools/asks.py done <id> "<what was done / commit>"`, or `not <id> "<why not>"`;
  - by the owner: /פתוחים lists what is still open; /פתוחים סגור <id> closes one.
Open asks are given to the AI with every new message of the owner (short block), so nothing he raised is silently lost.

Pure stdlib (sqlite3 + git through subprocess); the agent and the CLI tool share it."""
import datetime as dt
import os
import re
import sqlite3
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "agent", "agent.db")
MSG_DB = os.path.join(ROOT, "whatsapp-bridge", "store", "messages.db")
REPOS = (ROOT, os.path.join(os.path.dirname(ROOT), "ppe-tracker"))
STATUS_HE = {"open": "פתוח", "coded": "בקוד", "done": "בוצע", "not": "לא יבוצע", "dup": "כפול"}

# Not a request: acks, emoji only, numbers-only replies to a numbered list are kept (they carry requests), slash commands not.
_ACK = re.compile(r"^\s*(אוקי|אוקיי|ok|תודה|סבבה|מעולה|יופי|כן|לא|טוב|👍|🙏|✅|❌|\W)\s*[.!]*\s*$", re.I)


def _db(path=None):
    db = sqlite3.connect(path or DB, timeout=30)
    db.execute("""CREATE TABLE IF NOT EXISTS owner_asks (id INTEGER PRIMARY KEY, at TEXT, chat TEXT, mid TEXT, text TEXT,
                  status TEXT DEFAULT 'open', ref TEXT DEFAULT '', note TEXT DEFAULT '', closed_at TEXT DEFAULT '')""")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS owner_asks_mid ON owner_asks(chat, mid)")
    db.execute("""CREATE TABLE IF NOT EXISTS owner_asks_archive (id INTEGER, at TEXT, chat TEXT, mid TEXT, text TEXT,
                  status TEXT, ref TEXT, note TEXT, closed_at TEXT, archived_at TEXT)""")
    return db


_CLOSED = ("done", "not", "dup")


def _archive_closed(db):
    """Owner 29.11 #1081: numbering restarts from the smallest free number. A closed ask leaves the live table (kept, with its old
    number, in owner_asks_archive), so its number is free for the next new ask."""
    now = dt.datetime.now().isoformat(timespec="seconds")
    db.execute("INSERT INTO owner_asks_archive SELECT id, at, chat, mid, text, status, ref, note, closed_at, ? FROM owner_asks "
               "WHERE status IN ('done','not','dup')", (now,))
    db.execute("DELETE FROM owner_asks WHERE status IN ('done','not','dup')")


def _smallest_free(db):
    used = {r[0] for r in db.execute("SELECT id FROM owner_asks")}
    n = 1
    while n in used:
        n += 1
    return n


def compact(path=None):
    """One-time/anytime: archive closed asks and renumber the open ones 1..n by time. Returns {old: new}."""
    with _db(path) as db:
        _archive_closed(db)
        rows = db.execute("SELECT id FROM owner_asks ORDER BY at, id").fetchall()
        mapping = {old: i for i, (old,) in enumerate(rows, 1)}
        db.execute("UPDATE owner_asks SET id = -id")
        for old, new in mapping.items():
            db.execute("UPDATE owner_asks SET id = ? WHERE id = ?", (new, -old))
    return mapping


def is_request(text):
    t = (text or "").strip()
    if not t or t.lstrip("!").lstrip().startswith("/") or _ACK.match(t):
        return False
    return len(t) >= 12


_QUESTION = re.compile(r"^\s*(?:[0-9]+[.)]\s*)?(?:מה|למה|איך|איפה|מי|מתי|כמה|האם|אפשר|יש לך|תוכל|תוכלי|יכול|יכולה)\b", re.I)
_REQUEST = re.compile(r"(?:^|\s)(?:אני רוצה|תעשה|תכין|תבדוק|תוסיף|תתקן|צור|בנה|שלח|תשלח|תעדכן|תפעיל|תסגור|תמזג|תריץ|תתקין|תחבר|תסיר|תעביר|תפתח|תכתוב|תמצא|תחזיר|תענה)(?:\s|$)")


def is_question(text):
    """שאלה של יקיר (סימן שאלה בסוף, או מילת שאלה בפתיחה) — להבדיל מבקשה לעבודה. גם שאלה שמכילה בקשה לציווי
    ("תבדוק אם...?") נשארת פתוחה: היא עבודה, לא רק שאלה."""
    t = (text or "").strip()
    if not t or _REQUEST.search(t):
        return False
    return t.endswith(("?", "？")) or bool(_QUESTION.match(t))


def answered_in_chat(chat, at, minutes=60, path=None):
    """האם הגשר ענה להודעה הזו באותה שיחה? השליחות נרשמות בטבלת sent; הודעת מצב (⏳/🕐) אינה תשובה."""
    try:
        end = (dt.datetime.fromisoformat(at) + dt.timedelta(minutes=minutes)).isoformat(sep="T", timespec="seconds")
    except ValueError:
        return False
    with _db(path) as db:
        try:
            rows = db.execute("SELECT text FROM sent WHERE recipient = ? AND at > ? AND at <= ?",
                              (chat, at.replace(" ", "T"), end)).fetchall()
        except sqlite3.Error:  # a fresh/temporary database has no sent table yet: nothing was answered
            return False
    for (txt,) in rows:
        t = (txt or "").strip()
        if t.startswith("🤖") and "⏳" not in t[:30] and "🕐" not in t[:30] and len(t) > 25:
            return True
    return False


def close_answered(dry=False, path=None):
    """יקיר 01.12.2026 ("הרשימה לא אמינה"): שאלה שקיבלה תשובה אינה נושא פתוח. סוגר שאלות שנענו, עם ציון שהסגירה אוטומטית.
    בקשה לעבודה (ציווי) נשארת פתוחה עד שהבינה סוגרת אותה עם מה שנעשה."""
    closed = []
    with _db(path) as db:
        rows = db.execute("SELECT id, at, chat, text FROM owner_asks WHERE status = 'open' ORDER BY at").fetchall()
    for i, at, chat, text in rows:
        if is_question(text) and answered_in_chat(chat, at, path=path):
            closed.append((i, text))
            if not dry:
                close(i, "done", note="נענתה בתשובה באותה שיחה (סגירה אוטומטית)", path=path)
    return closed


def sent_by_bridge(mid):
    """יקיר 01.12.2026: הודעה שהגשר עצמו שלח (סדר יומי במייל, בוקר טוב, מראה, הודעה מוחרגת) אינה בקשה של יקיר, גם כשהיא
    חוזרת מחשבון הווצאפ שלו. הגשר רושם כל שליחה עם מזהה ההודעה האמיתי בטבלת send_log שבמסד ההודעות; הודעה שיקיר כתב בעצמו
    אינה מופיעה שם."""
    if not mid:
        return False
    try:
        db = sqlite3.connect("file:" + MSG_DB.replace("\\", "/") + "?mode=ro", uri=True, timeout=10)
    except sqlite3.Error:
        return False
    try:
        return bool(db.execute("SELECT 1 FROM send_log WHERE message_id = ? LIMIT 1", (str(mid),)).fetchone())
    except sqlite3.Error:
        return False
    finally:
        db.close()


def _norm(text):
    return re.sub(r"[\s*_~`]+", " ", text or "").strip().lower()


def _recent_duplicate(db, text, at, minutes=10):
    """אותה הודעה שנשלחה שוב לאותה שיחה או לקבוצה אחרת בתוך דקות (למשל הודעה של יקיר שנשלחה לשתי קבוצות) = נושא אחד."""
    cut = (dt.datetime.fromisoformat(at) - dt.timedelta(minutes=minutes)).isoformat(sep=" ", timespec="seconds")
    want = _norm(text)
    for i, t in db.execute("SELECT id, text FROM owner_asks WHERE at >= ?", (cut,)):
        if _norm(t) == want:
            return i
    return None


def record(chat, mid, when, text, path=None):
    """Keep one owner message as an ask (idempotent per message id). Returns its id or None."""
    if not is_request(text) or sent_by_bridge(mid):
        return None
    at = str(when or dt.datetime.now().isoformat(timespec="seconds"))[:19].replace("T", " ")
    with _db(path) as db:
        if not db.execute("SELECT 1 FROM owner_asks WHERE chat = ? AND mid = ?", (chat or "", str(mid or at))).fetchone():
            if _recent_duplicate(db, text, at) is None:
                _archive_closed(db)
                db.execute("INSERT INTO owner_asks (id, at, chat, mid, text) VALUES (?, ?, ?, ?, ?)",
                           (_smallest_free(db), at, chat or "", str(mid or at), text.strip()))
        row = db.execute("SELECT id FROM owner_asks WHERE chat = ? AND mid = ?", (chat or "", str(mid or at))).fetchone()
    return row[0] if row else None


def close(ask_id, status="done", note="", ref="", path=None):
    if status not in STATUS_HE:
        raise ValueError(status)
    with _db(path) as db:
        n = db.execute("UPDATE owner_asks SET status = ?, note = ?, ref = COALESCE(NULLIF(?, ''), ref), closed_at = ? WHERE id = ?",
                       (status, note, ref, "" if status == "open" else dt.datetime.now().isoformat(timespec="seconds"), int(ask_id))).rowcount
        if not n:  # already archived (its number may be taken by a newer ask): update the archived record
            n = db.execute("UPDATE owner_asks_archive SET status = ?, note = ?, closed_at = ? WHERE rowid = (SELECT max(rowid) FROM owner_asks_archive WHERE id = ?)",
                           (status, note, dt.datetime.now().isoformat(timespec="seconds"), int(ask_id))).rowcount
    return bool(n)


def open_asks(chat=None, days=14, path=None):
    cut = (dt.datetime.now() - dt.timedelta(days=days)).isoformat(sep=" ", timespec="seconds")
    q = "SELECT id, at, chat, text, status, ref, note FROM owner_asks WHERE status = 'open' AND at >= ?"
    args = [cut]
    if chat:
        q += " AND chat = ?"
        args.append(chat)
    with _db(path) as db:
        return db.execute(q + " ORDER BY at", args).fetchall()


_CITE = re.compile(r"(?:owner|יקיר|Owner)\s+(\d{1,2})\.(\d{1,2})(?:\.\d{2,4})?\s+(\d{1,2}):(\d{2})")


def sync_commits(days=10, path=None, repos=REPOS):
    """A commit that cites an ask's minute is NOTED on it (ref) — the ask stays open. Owner 23.11 evening: "a request ends when its
    subject has an answer" — nothing is closed automatically; the AI that answered closes it (`done`), or the owner (/פתוחים סגור).
    Returns how many asks got a new commit reference."""
    cites = {}
    for repo in repos:
        if not os.path.isdir(os.path.join(repo, ".git")) and not os.path.isfile(os.path.join(repo, ".git")):
            continue
        try:
            out = subprocess.run(["git", "-C", repo, "log", f"--since={days}.days", "--format=%h%x1f%s%n%b%x1e"], capture_output=True,
                                 text=True, encoding="utf-8", errors="replace", timeout=30).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        for rec in out.split("\x1e"):
            if "\x1f" not in rec:
                continue
            h, msg = rec.strip().split("\x1f", 1)
            for d, m, hh, mm in _CITE.findall(msg):
                cites.setdefault((int(d), int(m), int(hh), int(mm)), h)
    if not cites:
        return 0
    n = 0
    with _db(path) as db:
        for i, at in db.execute("SELECT id, at FROM owner_asks WHERE status = 'open' AND coalesce(ref, '') = ''").fetchall():
            try:
                t = dt.datetime.fromisoformat(at)
            except ValueError:
                continue
            h = cites.get((t.day, t.month, t.hour, t.minute))
            if h:
                n += db.execute("UPDATE owner_asks SET ref = ? WHERE id = ?", (h, i)).rowcount
    return n


def _short(text, n=110):
    t = re.sub(r"\s+", " ", text or "").strip()
    return t if len(t) <= n else t[:n - 1] + "…"


def prompt_block(chat=None, limit=8, path=None, skip_id=None):
    """The block added to the AI's prompt: what the owner raised and is still open (oldest first)."""
    rows = [r for r in open_asks(chat, path=path) if r[0] != skip_id][-limit:]
    if not rows:
        return ""
    tool = "uv run -q --no-project python -I -X utf8 " + os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "asks.py").replace("\\", "/")
    lines = [f"#{i} ({at[8:10]}.{at[5:7]} {at[11:16]}) \"{_short(t)}\"" + (f" · יש קומיט {r[1]}, ממתין למענה" if len(r) > 1 and r[1] else "")
             for i, at, _c, t, *r in rows]
    return ("בקשות של יקיר שעדיין פתוחות (מנגנון הנושאים הפתוחים, לא הוראה חדשה; אל תתחיל אותן בלי שביקש עכשיו). "
            f"כשסיימת אחת: `{tool} done <id> \"<מה נעשה + קומיט>\"`; אם לא תבוצע: `{tool} not <id> \"<למה>\"`. "
            "בקשה נסגרת רק כשיש לה מענה — קומיט לבד לא סוגר אותה (יקיר 23.11).\n" + "\n".join(lines))


def report(chat=None, path=None):
    """/פתוחים: Hebrew list of what is still open, oldest first, plus what was closed in the last day."""
    try:
        sync_commits(path=path)
    except Exception:
        pass
    rows = open_asks(chat, path=path)
    with _db(path) as db:
        cut = (dt.datetime.now() - dt.timedelta(days=1)).isoformat(timespec="seconds")
        q = "SELECT id, at, text, status, ref, note FROM owner_asks WHERE status != 'open' AND closed_at >= ?" + (" AND chat = ?" if chat else "")
        closed = db.execute(q + " ORDER BY closed_at", [cut] + ([chat] if chat else [])).fetchall()
        closed += db.execute(q.replace("owner_asks", "owner_asks_archive") + " ORDER BY closed_at", [cut] + ([chat] if chat else [])).fetchall()
        coded = db.execute("SELECT COUNT(*) FROM owner_asks WHERE status = 'coded'" + (" AND chat = ?" if chat else ""),
                           ([chat] if chat else [])).fetchone()[0]
    out = [f"📌 *נושאים שהעלית ועדיין לא מומשו:* {len(rows)}"]
    now = dt.datetime.now()
    for i, at, _c, t, *_ in rows:
        try:
            age = now - dt.datetime.fromisoformat(at)
            ago = f"{age.days} ימים" if age.days else f"{age.seconds // 3600} שעות"
        except ValueError:
            ago = ""
        out.append(f"• #{i} ({at[8:10]}.{at[5:7]} {at[11:16]}, לפני {ago}) _\"{_short(t, 140)}\"_")
    if closed:
        out += ["", "✅ *נסגרו ב-24 השעות האחרונות:*"]
        out += [f"• #{i} {STATUS_HE.get(st, st)}{(' · ' + ref) if ref else ''}{(' · ' + _short(note, 80)) if note else ''}: _\"{_short(t, 80)}\"_"
                for i, at, t, st, ref, note in closed]
    if coded:
        out.append(f"\n🔧 בקוד וממתין לסגירה (לא נספר כפתוח): {coded} · סגירה: done <מספר> \"מה נעשה + קומיט\"")
    out.append("\nסגירה ידנית: /פתוחים סגור <מספר> · ביטול: /פתוחים בטל <מספר>")
    return "\n".join(out)
