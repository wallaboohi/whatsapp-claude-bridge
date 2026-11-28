"""The bridge's daily ledger (owner 28.11): "בנה מנגנון בגשר שידע לשמור בכל יום את העניינים שבעבודה, את העניינים שנבנו, ומה אלו שלא נסגרו —
זה יעזור לך להבא לבצע מעבר על כל ההודעות כדי לסכם אותי".

Pure code, no AI: the bridge, a script or any provider runs it, and the result is the same. For one day it writes
  agent/home/ledger/YYYY-MM-DD.md
with: what the owner asked (agent.db owner_asks), what was built (git commits of the day), what was closed, what is STILL OPEN, and the day's traffic
(message counts per chat — no message content), plus the state of the specs (Shmulik). And it rewrites the index agent/home/LEDGER.md: the open
items now, and the last 14 days with one line each, so a new session or a provider reads ONE short file instead of going over every message.

  python -X utf8 tools/daily_ledger.py              today (and fills yesterday if its file is missing)
  python -X utf8 tools/daily_ledger.py 2026-11-27   a given day
  python -X utf8 tools/daily_ledger.py backfill 14  the last 14 days from the data that exists

Called by Shmulik on every run (every 30 minutes), so today's file is never more than 30 minutes old; the file of a past day is final.
Mass closures by the owner's "clean all" (note starts with 'נוקה') are counted, not listed.
"""
import datetime as dt
import glob
import json
import os
import sqlite3
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
HOME = ROOT + "/agent/home"
OUT = HOME + "/ledger"
AGENT_DB = ROOT + "/agent/agent.db"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

import re  # noqa: E402

# secrets the owner pasted in a message must never be copied into a file that is indexed, backed up and read by providers
_SECRET = re.compile(r"(GOCSPX-[\w-]+|AIza[\w-]{20,}|AQ\.[\w.-]{20,}|sk-[\w-]{16,}|gh[pousr]_\w{20,}|xox[abp]-[\w-]+|\b\d{6,}-[\w]{20,}\.apps\.googleusercontent\.com"
                     r"|projects/\d{8,}|\b[A-Za-z0-9_\-]{32,}\b|[\w.+-]+@[\w-]+\.iam\.gserviceaccount\.com)")


def clean(s, n=140):
    """Hide secrets in the FULL text first, then shorten (a cut secret would slip past the patterns)."""
    return _SECRET.sub("[סוד הוסתר]", str(s or ""))[:n]


def _ro(path):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=20)


def _messages_db():
    try:
        cfg = json.load(open(ROOT + "/agent/config.json", encoding="utf-8"))
        store = cfg.get("store_dir") or ""
    except (OSError, ValueError):
        store = ""
    for c in (os.path.join(store, "messages.db") if store else "", ROOT + "/whatsapp-bridge/store/messages.db", ROOT + "/store/messages.db"):
        if c and os.path.exists(c):
            return c
    return ""


def asks_of(day):
    """(asked today, closed today, cleaned in bulk today, open now) from owner_asks."""
    d0, d1 = day + " 00:00", (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat() + " 00:00"
    try:
        db = _ro(AGENT_DB)
    except sqlite3.Error:
        return [], [], 0, []
    try:
        asked = db.execute("SELECT id, substr(at,12,5), status, replace(text, char(10), ' ') FROM owner_asks WHERE at >= ? AND at < ? ORDER BY id", (d0, d1)).fetchall()
        closed = db.execute("SELECT id, status, replace(text, char(10), ' '), note FROM owner_asks WHERE closed_at >= ? AND closed_at < ? AND status != 'open' "
                            "AND note NOT LIKE 'נוקה%' ORDER BY id", (d0, d1)).fetchall()
        bulk = db.execute("SELECT COUNT(*) FROM owner_asks WHERE closed_at >= ? AND closed_at < ? AND note LIKE 'נוקה%'", (d0, d1)).fetchone()[0]
        still = db.execute("SELECT id, substr(at,1,10), status, replace(text, char(10), ' ') FROM owner_asks WHERE status IN ('open','coded') ORDER BY id").fetchall()
    except sqlite3.Error:
        return [], [], 0, []
    finally:
        db.close()
    return asked, closed, bulk, still


def commits_of(day):
    since, until = day + " 00:00", (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat() + " 00:00"
    try:
        r = subprocess.run(["git", "-C", ROOT, "log", f"--since={since}", f"--until={until}", "--no-merges", "--format=%h|%ad|%s", "--date=format:%H:%M"],
                           capture_output=True, timeout=60, creationflags=NO_WINDOW)
        rows = [l.split("|", 2) for l in r.stdout.decode("utf-8", "replace").splitlines() if l.count("|") >= 2]
    except Exception:
        rows = []
    return [(h, t, s[:170]) for h, t, s in rows]


def traffic_of(day):
    p = _messages_db()
    if not p:
        return []
    try:
        db = _ro(p)
        rows = db.execute("SELECT c.name, COUNT(*) FROM messages m LEFT JOIN chats c ON c.jid = m.chat_jid WHERE substr(m.timestamp,1,10) = ? "
                          "GROUP BY m.chat_jid ORDER BY COUNT(*) DESC LIMIT 10", (day,)).fetchall()
        db.close()
        return [(n or "?", c) for n, c in rows]
    except sqlite3.Error:
        return []


def write_day(day):
    asked, closed, bulk, still = asks_of(day)
    commits = commits_of(day)
    traffic = traffic_of(day)
    st = {"he": {"open": "פתוח", "coded": "בקוד, ממתין לשחרור", "done": "בוצע", "not": "לא יבוצע", "dup": "כפול"}}["he"]
    L = [f"# פנקס יומי — {day}", "", "נוצר אוטומטית ע\"י `tools/daily_ledger.py` (קוד, בלי בינה). היום הזה נסגר בסוף היום; היום הנוכחי מתעדכן כל חצי שעה.", "",
         f"## מה יקיר ביקש ({len(asked)})"]
    L += [f"- #{i} {t} [{st.get(s, s)}] {clean(x)}" for i, t, s, x in asked] or ["- אין בקשות רשומות"]
    L += ["", f"## מה נבנה ({len(commits)} קומיטים)"] + ([f"- {t} `{h}` {clean(s)}" for h, t, s in commits] or ["- אין קומיטים"])
    L += ["", f"## מה נסגר ({len(closed)}" + (f" + {bulk} בניקוי כללי" if bulk else "") + ")"]
    L += [f"- #{i} [{st.get(s, s)}] {clean(x)}" + (f" — {clean(n)}" if n else "") for i, s, x, n in closed] or ["- אין"]
    L += ["", f"## מה עדיין לא נסגר ({len(still)})"]
    L += [f"- #{i} ({d}) [{st.get(s, s)}] {clean(x)}" for i, d, s, x in still[:40]] or ["- אין"]
    if len(still) > 40:
        L.append(f"- ועוד {len(still) - 40}")
    try:
        import phone_map
        pr = phone_map.report(day)
        if pr.get("readings"):
            L += ["", "## מצב הטלפון", f"- {pr['readings']} קריאות · adb לא ענה {pr['adb_down']} פעמים · סוללה {pr['battery'][0]}-{pr['battery'][1]}% · חום סוללה מרבי {pr['battery_c_max']}° · חום מעבד מרבי {pr['soc_c_max']}°"
                  + (" · התראות: " + "; ".join(f"{k} ({v})" for k, v in pr["alerts"].items()) if pr["alerts"] else " · בלי התראות")]
    except Exception:
        pass
    if traffic:
        L += ["", "## תנועה בקבוצות (מספר הודעות, בלי תוכן)"] + [f"- {n}: {c}" for n, c in traffic]
    path = f"{OUT}/{day}.md"
    os.makedirs(OUT, exist_ok=True)
    new = "\n".join(L) + "\n"
    if not os.path.exists(path) or open(path, encoding="utf-8").read() != new:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)
    return {"day": day, "asked": len(asked), "commits": len(commits), "closed": len(closed), "bulk": bulk, "open_now": len(still)}


def write_index():
    days = sorted(glob.glob(OUT + "/*.md"), reverse=True)[:14]
    _a, _c, _b, still = asks_of(dt.date.today().isoformat())
    L = ["# פנקס העניינים של הגשר (אינדקס; נוצר אוטומטית ע\"י `tools/daily_ledger.py`)", "",
         "קרא את הקובץ הזה במקום לעבור על כל ההודעות: מה פתוח עכשיו, ולכל יום קובץ משלו ב-`agent/home/ledger/`.", "",
         f"## עניינים שלא נסגרו עכשיו ({len(still)})"]
    L += [f"- #{i} ({d}) [{s}] {clean(x)}" for i, d, s, x in still[:60]] or ["- אין"]
    L += ["", "## הימים האחרונים"]
    for p in days:
        day = os.path.basename(p)[:-3]
        t = open(p, encoding="utf-8").read()

        def n(h):
            import re
            m = re.search(r"## " + h + r" \((\d+)", t)
            return m.group(1) if m else "0"
        L.append(f"- [{day}](ledger/{day}.md) — בקשות {n('מה יקיר ביקש')} · נבנה {n('מה נבנה')} · נסגר {n('מה נסגר')}")
    with open(HOME + "/LEDGER.md", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L) + "\n")


def run(args):
    today = dt.date.today()
    if args and args[0] == "backfill":
        days = [(today - dt.timedelta(days=i)).isoformat() for i in range(int(args[1]) if len(args) > 1 else 14)]
    elif args:
        days = [args[0]]
    else:
        days = [today.isoformat()] + [(today - dt.timedelta(days=1)).isoformat()] * (not os.path.exists(f"{OUT}/{(today - dt.timedelta(days=1)).isoformat()}.md"))
    res = [write_day(d) for d in days]
    write_index()
    return res


if __name__ == "__main__":
    for r in run(sys.argv[1:]):
        print(json.dumps(r, ensure_ascii=False))
