"""מאגר תקלות מרכזי v2 של הגשר (יקיר 01.12.2026).

הקוד של הגשר כותב לכאן הכול; בינה קוראת בלבד (כלל 27.11). SQLite (WAL) במקום JSONL: אין עדכון אבוד בין שרשורים/תהליכים,
אין תקרה שדוחקת תקלה פתוחה החוצה, ולכל תקלה טביעת אצבע, מצב, תפיסה (claim) ויומן ניסיונות תיקון.

מצבים: open · investigating · fix_attempted · verified · quiet_closed · needs_help · ignored
  verified      = פקודת/פונקציית האימות עברה (נסגרה באמת)
  quiet_closed  = לא חזרה N שעות ואין אימות מפורש — נסגרת בכנות כ"שקטה", לא כ"מאומתת"
חזרה אחרי סגירה: עד 7 ימים — אותה תקלה נפתחת מחדש (reopen_count+1); אחרי כן — תקלה חדשה שמקושרת לישנה.

שימוש מהקוד: record(text, component=..., kind=None) · claim · attempt · close_verified · sweep · digest_data · format_digest
שורת פקודה (קריאה): python tools/fault_store.py list|show <id>|migrate|sweep
"""
import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(ROOT, "whatsapp-bridge", "store", "faults.db")
OPEN_STATES = ("open", "investigating", "fix_attempted", "needs_help")
QUIET_HOURS = 72
REOPEN_DAYS = 7
MAX_EVENTS_PER_FAULT = 50
SAMPLE_MAX = 6000
STATES_HE = {"open": "פתוחה", "investigating": "בבדיקה", "fix_attempted": "נוסה תיקון", "verified": "תוקנה ואומתה",
             "quiet_closed": "שקטה (לא אומתה)", "needs_help": "צריכה עזרה", "ignored": "מתעלמים"}

_commit = None


def db_path():
    p = os.environ.get("FAULTS_DB")
    if p:
        return p
    if os.environ.get("PYTEST_CURRENT_TEST"):
        raise RuntimeError("fault_store: under pytest set FAULTS_DB to a temp file — the real fault database must never be touched by tests")
    return DEFAULT_DB


def commit():
    """The code revision this process runs (read once: later commits on disk are NOT what is running)."""
    global _commit
    if _commit is None:
        try:
            _commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=10).stdout.strip() or "?"
        except Exception:  # noqa: BLE001
            _commit = "?"
    return _commit


_schema_done = set()


def connect():
    path = db_path()
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    if path in _schema_done:
        return db
    try:
        db.execute("PRAGMA journal_mode=WAL")
    except sqlite3.Error:
        pass
    db.executescript("""
    CREATE TABLE IF NOT EXISTS faults(
      id INTEGER PRIMARY KEY AUTOINCREMENT, fp TEXT NOT NULL, title TEXT NOT NULL, component TEXT DEFAULT '', severity INTEGER DEFAULT 3,
      state TEXT DEFAULT 'open', first_seen TEXT, last_seen TEXT, count INTEGER DEFAULT 0, commit_first TEXT DEFAULT '', commit_last TEXT DEFAULT '',
      machine TEXT DEFAULT '', sample TEXT DEFAULT '', claim_by TEXT DEFAULT '', claim_until TEXT DEFAULT '', verify_cmd TEXT DEFAULT '',
      closed_at TEXT DEFAULT '', reopen_count INTEGER DEFAULT 0, merged_into INTEGER, legacy_id INTEGER, related_to INTEGER, note TEXT DEFAULT '');
    CREATE INDEX IF NOT EXISTS faults_fp ON faults(fp);
    CREATE INDEX IF NOT EXISTS faults_state ON faults(state);
    CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, fault_id INTEGER, at TEXT, commit_ TEXT, machine TEXT, text TEXT);
    CREATE INDEX IF NOT EXISTS events_fault ON events(fault_id);
    CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY AUTOINCREMENT, fault_id INTEGER, at TEXT, who TEXT, action TEXT, result TEXT, output TEXT);
    CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
    """)
    _schema_done.add(path)
    return db


def now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _parse(ts):
    return dt.datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")


# ---------- fingerprint ----------

_TPL = [(re.compile(r"[A-Za-z]:\\[^\s'\"]+|/[\w./-]{6,}"), "<path>"), (re.compile(r"\b\d+@(?:g\.us|s\.whatsapp\.net|lid)\b"), "<jid>"),
        (re.compile(r"\b[0-9a-f]{8,}\b", re.I), "<hex>"), (re.compile(r"'[^']{0,80}'|\"[^\"]{0,80}\""), "<str>"), (re.compile(r"\d+"), "#")]
_EXC = re.compile(r"^([A-Za-z_][\w.]*(?:Error|Exception|Timeout\w*|Interrupt|Exit))\b[: ]?(.*)$")
_FRAME = re.compile(r'File "([^"]+)", line \d+, in (\S+)')
_PROJECT = ("whatsapp-mcp", "ppe-tracker")


def template(s):
    s = (s or "").strip().splitlines()[0] if (s or "").strip() else ""
    for rx, rep in _TPL:
        s = rx.sub(rep, s)
    return " ".join(s.split())[:140]


def fingerprint(text, kind=None):
    """(fp, title). kind = an explicit name from the call site (best); else from the traceback (exception class + innermost project
    frame without line number + message template); else the first line's template. Words of a traceback never enter the identity."""
    text = text or ""
    if kind:
        return hashlib.sha1(("kind|" + kind).encode("utf-8")).hexdigest()[:16], kind
    lines = text.splitlines()
    first = template(lines[0]) if lines else ""
    if "Traceback (most recent call last)" in text:
        frames = [(f, fn) for f, fn in _FRAME.findall(text) if any(p in f for p in _PROJECT) and "site-packages" not in f and ".venv" not in f]
        frame = f"{os.path.basename(frames[-1][0])}:{frames[-1][1]}" if frames else "?"
        exc = ""
        for ln in reversed(lines):
            m = _EXC.match(ln.strip())
            if m:
                exc = m.group(1) + ": " + template(m.group(2))
                break
        title = f"{first} · {exc.split(':')[0] or 'Traceback'} @ {frame}"
        return hashlib.sha1(f"tb|{exc}|{frame}".encode("utf-8")).hexdigest()[:16], title[:200]
    return hashlib.sha1(("line|" + first).encode("utf-8")).hexdigest()[:16], first


# lines that match the fault words but are not faults (a recovery notice, a success result) — never recorded (found 30.11: #4 "claude usage back", #143 "phone photos ok:true")
NOISE = re.compile(r'(?i)(usage back after|"ok": true|no errors?)')

SEVERE = re.compile(r"(?i)(send\b.*(false|fail)|could not be sent|logged.?out|device_removed|bridge (down|did not answer)|agent\.db locked|database is locked|stream_replaced)")


def severity_of(text, component=""):
    if SEVERE.search(text or ""):
        return 1
    if component.startswith("provider") or "provider run failed" in (text or "") or "direct run failed" in (text or ""):
        return 3
    return 2 if "Traceback" in (text or "") else 3


# ---------- write side ----------

def record(text, component="agent", kind=None, machine=None, severity=None, n=1):
    """Record `n` occurrences (n>1 = a coalesced burst; `text` is the last one). Returns (fault_id, is_new, reopened)."""
    if NOISE.search((text or "")[:300]):
        return 0, False, False
    fp, title = fingerprint(text, kind)
    machine = machine if machine is not None else os.environ.get("COMPUTERNAME", "")
    t = now()
    cm = commit()
    db = connect()
    try:
        with db:
            row = db.execute("SELECT * FROM faults WHERE fp = ? AND merged_into IS NULL ORDER BY id DESC LIMIT 1", (fp,)).fetchone()
            new = reopened = False
            prev_id = None
            if row and row["state"] in ("verified", "quiet_closed"):
                age = (_parse(t) - _parse(row["closed_at"] or row["last_seen"] or t)).days
                if age <= REOPEN_DAYS:
                    db.execute("UPDATE faults SET state='open', closed_at='', reopen_count=reopen_count+1 WHERE id=?", (row["id"],))
                    reopened = True
                else:
                    prev_id, row = row["id"], None
            if not row:
                new = True
                sev = severity or severity_of(text, component)
                cur = db.execute("INSERT INTO faults(fp,title,component,severity,state,first_seen,last_seen,count,commit_first,commit_last,machine,sample,related_to) "
                                 "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                 (fp, title, component, sev, "open", t, t, 0, cm, cm, machine, "", prev_id))
                fid = cur.lastrowid
            else:
                fid = row["id"]
            db.execute("UPDATE faults SET last_seen=?, count=count+?, commit_last=?, sample=?, machine=? WHERE id=?", (t, n, cm, (text or "")[:SAMPLE_MAX], machine, fid))
            db.execute("INSERT INTO events(fault_id,at,commit_,machine,text) VALUES(?,?,?,?,?)", (fid, t, cm, machine, (text or "")[:SAMPLE_MAX]))
            db.execute("DELETE FROM events WHERE fault_id=? AND id NOT IN (SELECT id FROM events WHERE fault_id=? ORDER BY id DESC LIMIT ?)",
                       (fid, fid, MAX_EVENTS_PER_FAULT))
        return fid, new, reopened
    finally:
        db.close()


def claim(fault_id, by, minutes=10):
    """Lease so that only one AI provider / runbook works on a fault. True = you hold it now."""
    t, until = now(), (dt.datetime.now() + dt.timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")
    db = connect()
    try:
        with db:
            n = db.execute("UPDATE faults SET claim_by=?, claim_until=?, state=CASE WHEN state='open' THEN 'investigating' ELSE state END "
                           "WHERE id=? AND state IN ('open','investigating','fix_attempted','needs_help') AND (claim_until='' OR claim_until<? OR claim_by=?)",
                           (by, until, fault_id, t, by)).rowcount
        return n == 1
    finally:
        db.close()


def release(fault_id, by):
    db = connect()
    try:
        with db:
            db.execute("UPDATE faults SET claim_by='', claim_until='' WHERE id=? AND claim_by=?", (fault_id, by))
    finally:
        db.close()


def attempt(fault_id, who, action, result="", output="", state=None):
    db = connect()
    try:
        with db:
            db.execute("INSERT INTO attempts(fault_id,at,who,action,result,output) VALUES(?,?,?,?,?,?)", (fault_id, now(), who, action, result, (output or "")[-3000:]))
            if state:
                db.execute("UPDATE faults SET state=? WHERE id=?", (state, fault_id))
    finally:
        db.close()


def close_verified(fault_id, how):
    db = connect()
    try:
        with db:
            db.execute("UPDATE faults SET state='verified', closed_at=?, claim_by='', claim_until='' WHERE id=?", (now(), fault_id))
            db.execute("INSERT INTO attempts(fault_id,at,who,action,result,output) VALUES(?,?,?,?,?,?)", (fault_id, now(), "bridge", "verify", "passed", how[:3000]))
    finally:
        db.close()


def close_matching(substr, why):
    """A recovery event ("claude usage back", "db lock released") closes the open faults whose title contains `substr`."""
    db = connect()
    try:
        with db:
            ids = [r[0] for r in db.execute("SELECT id FROM faults WHERE state IN ('open','investigating','fix_attempted') AND title LIKE ?", (f"%{substr}%",))]
            for i in ids:
                db.execute("UPDATE faults SET state='verified', closed_at=? WHERE id=?", (now(), i))
                db.execute("INSERT INTO attempts(fault_id,at,who,action,result,output) VALUES(?,?,?,?,?,?)", (i, now(), "bridge", "recovery event", "closed", why[:300]))
        return ids
    finally:
        db.close()


def sweep(quiet_hours=QUIET_HOURS):
    """Faults that did not recur for `quiet_hours` close as quiet_closed (honest: not verified). Returns the ids closed."""
    cutoff = (dt.datetime.now() - dt.timedelta(hours=quiet_hours)).strftime("%Y-%m-%d %H:%M:%S")
    db = connect()
    try:
        with db:
            ids = [r[0] for r in db.execute("SELECT id FROM faults WHERE state IN ('open','investigating','fix_attempted') AND last_seen < ? AND merged_into IS NULL", (cutoff,))]
            for i in ids:
                db.execute("UPDATE faults SET state='quiet_closed', closed_at=? WHERE id=?", (now(), i))
                db.execute("INSERT INTO attempts(fault_id,at,who,action,result,output) VALUES(?,?,?,?,?,?)",
                           (i, now(), "bridge", "quiet close", "closed", f"no recurrence for {quiet_hours}h; not verified by a command"))
        return ids
    finally:
        db.close()


# ---------- legacy migration ----------

def _group_key(title):
    return " ".join(re.sub(r"[^\w ]+", " ", title.lower()).split()[:3])


def migrate_legacy():
    """Import faults.jsonl + faults_history.jsonl (originals untouched), then fold rows of the same kind into the oldest. Idempotent."""
    db = connect()
    try:
        if db.execute("SELECT v FROM meta WHERE k='migrated_v1'").fetchone():
            return 0
        rows = []
        for name in ("faults_history.jsonl", "faults.jsonl"):
            p = os.path.join(os.path.dirname(db_path()), name)
            if os.path.exists(p):
                rows += [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
        rows.sort(key=lambda r: r["id"])
        n = 0
        with db:
            seen = {}
            for r in rows:
                ev = r.get("events") or []
                last = ev[-1]["at"] if ev else r["opened"]
                gk = _group_key(r["error"])
                if gk in seen:
                    keep = seen[gk]
                    db.execute("UPDATE faults SET count=count+?, last_seen=MAX(last_seen,?) WHERE id=?", (max(1, len(ev)), last, keep))
                    db.execute("INSERT INTO faults(fp,title,state,first_seen,last_seen,count,legacy_id,merged_into,note) VALUES(?,?,?,?,?,?,?,?,?)",
                               (f"legacy:{r['id']}", r["error"][:200], "open", r["opened"], last, len(ev), r["id"], keep, "merged by kind"))
                else:
                    cur = db.execute("INSERT INTO faults(fp,title,component,state,first_seen,last_seen,count,machine,sample,legacy_id,severity) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                                     (f"legacy:{r['id']}", r["error"][:200], r.get("provider", ""), "closed" if r.get("status") == "fixed" else "ignored" if NOISE.search(r["error"]) else "open", r["opened"], last,
                                      len(ev), (ev[0].get("machine") if ev else ""), (ev[-1].get("details", "") if ev else "")[:SAMPLE_MAX], r["id"], 3))
                    seen[gk] = cur.lastrowid
                n += 1
            db.execute("INSERT OR REPLACE INTO meta VALUES('migrated_v1', ?)", (now(),))
        return n
    finally:
        db.close()


# ---------- reading / digest ----------

def meta_get(k, default=""):
    db = connect()
    try:
        r = db.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return r[0] if r else default
    finally:
        db.close()


def meta_set(k, v):
    db = connect()
    try:
        with db:
            db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, str(v)))
    finally:
        db.close()


def digest_data(since, upto=None):
    """Sections for the report over the half-open range (since, upto] ('YYYY-MM-DD HH:MM:SS'): nothing is reported twice or skipped."""
    upto = upto or now()
    db = connect()
    try:
        q = lambda sql, *a: [dict(r) for r in db.execute(sql, a)]  # noqa: E731
        return {
            "new": q("SELECT * FROM faults WHERE first_seen > ? AND first_seen <= ? AND merged_into IS NULL AND fp NOT LIKE 'legacy:%' ORDER BY severity, id", since, upto),
            "fixed": q("SELECT * FROM faults WHERE state IN ('verified','quiet_closed') AND closed_at > ? AND closed_at <= ? AND fp NOT LIKE 'legacy:%' ORDER BY id", since, upto),
            "open": q("SELECT * FROM faults WHERE state IN ('open','investigating','fix_attempted') AND merged_into IS NULL AND last_seen > ? AND last_seen <= ? "
                      "AND first_seen <= ? ORDER BY severity, count DESC", since, upto, since),
            "needs_help": q("SELECT * FROM faults WHERE state='needs_help' AND merged_into IS NULL ORDER BY severity, id"),
            "recurring": q("SELECT * FROM faults WHERE reopen_count > 0 AND last_seen > ? AND last_seen <= ? AND merged_into IS NULL ORDER BY reopen_count DESC", since, upto),
        }
    finally:
        db.close()


def _line(f, he=lambda s: s):
    return f"• #{f['id']} {he(f['title'])[:110]} — {f['count']}× · אחרונה {str(f['last_seen'])[5:16]}"


def format_digest(data, he=lambda s: s, limit=15):
    """Hebrew WhatsApp text, up to `limit` lines; "" when there is nothing to say."""
    secs = [("🆕 *חדשות*", data["new"]), ("✅ *תוקנו*", data["fixed"]), ("🆘 *צריכות עזרה*", data["needs_help"]),
            ("🔁 *חוזרות*", data["recurring"]), ("⏳ *עדיין פתוחות*", data["open"])]
    if not any(v for _, v in secs):
        return ""
    out, used = ["🧯 *דוח תקלות*"], 0
    for title, items in secs:
        if not items:
            continue
        out.append(title)
        for f in items:
            if used >= limit:
                break
            tag = "" if f["state"] not in ("verified", "quiet_closed") else f" _({STATES_HE[f['state']]})_"
            out.append(_line(f, he) + tag)
            used += 1
    total = sum(len(v) for _, v in secs)
    if total > used:
        out.append(f"_ועוד {total - used} — tools/fault_store.py list_")
    return "\n".join(out)


def cmd_list(show_all=False):
    db = connect()
    try:
        sql = "SELECT * FROM faults WHERE merged_into IS NULL" + ("" if show_all else " AND state IN ('open','investigating','fix_attempted','needs_help')") + " ORDER BY severity, last_seen DESC"
        for f in db.execute(sql):
            print(f"#{f['id']} S{f['severity']} [{STATES_HE.get(f['state'], f['state'])}] {f['title'][:100]} | {f['count']}× | {f['first_seen']} → {f['last_seen']} | {f['commit_last']}")
    finally:
        db.close()


def cmd_show(fid):
    db = connect()
    try:
        f = db.execute("SELECT * FROM faults WHERE id=?", (fid,)).fetchone()
        if not f:
            sys.exit("not found")
        print(dict(f))
        for a in db.execute("SELECT * FROM attempts WHERE fault_id=? ORDER BY id", (fid,)):
            print("  attempt", dict(a))
        for e in db.execute("SELECT * FROM events WHERE fault_id=? ORDER BY id DESC LIMIT 3", (fid,)):
            print("  event", e["at"], e["commit_"], "\n" + e["text"][:1500])
    finally:
        db.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:] or ["list"]
    if a[0] == "list":
        cmd_list("--all" in a)
    elif a[0] == "show":
        cmd_show(int(a[1]))
    elif a[0] == "migrate":
        print("migrated:", migrate_legacy())
    elif a[0] == "sweep":
        print("closed:", sweep())
    else:
        sys.exit("list [--all] | show <id> | migrate | sweep")
