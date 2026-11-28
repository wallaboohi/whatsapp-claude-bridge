"""The long-term memory of every AI on drive Y (owner 22.11, CONTINUITY-SPEC part B) — bridge software, no AI.

Y:/YB-bridge-memory/<provider>/
    journal/YYYY/MM/DD.jsonl   every message of the owner and every answer of that AI, written at once, filed by date
    index.sqlite               full-text search (FTS5): time, conversation, who, topics, text, the session summary's path
    topics.json                the topic headings: how many messages, first and last date
Topics come from keywords (up to 20 a message; a message may hold several). Up to 300 GB a provider: when full, the oldest days
leave and the caller tells the log group. search() rebuilds a missing index from the journal.
"""
import datetime as dt
import glob
import json
import os
import re
import sqlite3
import threading

DEFAULT_ROOT = "Y:/YB-bridge-memory"
QUOTA_GB = 300
_lock = threading.Lock()

# topic -> keywords (Hebrew and English, matched on word starts); the bridge's own fields first
TOPICS = {
    "טיוטות": ["טיוט", "draft", "אישור שליחה", "כרטיס אישור"],
    "מקטע D": ["מקטע", "segment", "4m", "4M-D", "מחסן", "החתמ", "ציוד", "טופס"],
    "הזמנת אוכל": ["ארוח", "אוכל", "צהריים", "הזמנת", "מנה", "lunch"],
    "מזג אוויר": ["מזג", "תחזית", "גשם", "טמפרטור", "forecast", "weather", "ארגמן"],
    "ספקים ומודלים": ["ספק", "מודל", "provider", "model", "gemini", "groq", "nvidia", "claude", "kilo", "openrouter", "קוואן", "ג'מיני"],
    "תקלות": ["תקל", "שגיא", "error", "נכשל", "נפל", "לא עונה", "לא זמין", "באג", "bug"],
    "הגשר": ["גשר", "bridge", "הפעל מחדש", "ריסטרט", "קוד", "גרסה", "github", "שחרור"],
    "קיוסק": ["קיוסק", "מוכר", "מוכרת", "יתרה", "קופה", "סינוס", "חשבון של ריף", "שוקו", "במבה"],  # owner 28.11: the kiosk talk is routed by the context system like any other
    "גיבוי ואחסון": ["גיבוי", "backup", "truenas", "nas", "כונן", "דיסק", "אחסון"],
    "טלפון": ["טלפון", "פלאפון", "phone", "termux", "אנדרואיד", "sms"],
    "תרגום ושפה": ["תרגום", "translat", "עברית", "אנגלית"],
    "קבצים ומסמכים": ["קובץ", "מסמך", "pdf", "אקסל", "excel", "docx", "תיקי"],
    "זיכרון והקשר": ["זיכרון", "הקשר", "תקציר", "סיכום", "תזכר", "שכחת", "אמרתי לך", "memory"],
    "כסף וחשבונות": ["כסף", "תשלום", "חשבונית", "קבלה", "מחיר", "הצעת מחיר", "שקל", "₪"],
    "אוטומציות": ["אוטומצ", "automation", "תזמון", "מתוזמ", "כל יום", "כל בוקר"],
    "חיפוש ברשת": ["חפש", "חיפוש", "search", "אתר", "דפדפן", "browser", "url"],
    "פגישות וזמנים": ["פגיש", "מחר", "היום", "שעה", "תאריך", "יומן", "calendar"],
    "אנשים": ["ריטה", "כאמל", "אסף", "מטיאס", "בר נוי", "דולב", "ציון"],
}
STOP = set("של את על עם זה זו הוא היא אני אתה אנחנו הם לא כן גם רק כל מה מי איך למה כי אם או אבל יש אין עוד כבר שלי שלך "
           "צריך צריכה תכין תבדוק תשלח שלח בדוק תעשה עשה אפשר רוצה רוצים יכול יכולה מתי איפה עכשיו היום מחר שעה בשעה "
           "תודה בבקשה הנה אחרי לפני כמו ממש מאוד the a an and or of to in on for is are be it this that with as at by from".split())
_PREFIX = re.compile(r"^(?:ו|ה|ב|ל|מ|ש|כ|וה|וב|ול|ומ|וש|שה|שב|של|מה|כש|לה|בה)(?=[֐-׿]{3,})")


def base_word(w):
    """A Hebrew word without its attached prefix letters (לכאמל → כאמל, ובמחסן → מחסן); other words as they are."""
    return _PREFIX.sub("", w) if re.match(r"[֐-׿]", w or "") else w


def _norm(text):
    """Every word and its form without the prefix, for the index (a search for כאמל finds לכאמל)."""
    out = []
    for w in re.findall(r"[\w֐-׿']+", text or ""):
        out.append(w)
        b = base_word(w)
        if b != w:
            out.append(b)
    return " ".join(out)


def root(base=None):
    return base or DEFAULT_ROOT


def available(base=None):
    try:
        os.makedirs(root(base), exist_ok=True)
        probe = os.path.join(root(base), ".alive")
        with open(probe, "w", encoding="utf-8") as f:
            f.write(dt.datetime.now().isoformat())
        return True
    except OSError:
        return False


def topics_for(text, limit=20):
    """Up to `limit` topics of a message: the fixed topics its words touch, then its most telling words as extra headings."""
    low = (text or "").lower()
    found = [t for t, kws in TOPICS.items() if any(k.lower() in low for k in kws)]
    # headings keep the word as written (stripping a prefix could make a wrong word: \u05de\u05e2\u05dc\u05d5\u05ea \u2192 \u05e2\u05dc\u05d5\u05ea); the search uses both forms
    words = re.findall(r"[\u0590-\u05ffA-Za-z][\u0590-\u05ffA-Za-z0-9'\-]{3,}", text or "")
    words = [w for w in words if len(w) >= 4 and w.lower() not in STOP and base_word(w).lower() not in STOP]
    seen, extra = set(), 0
    for w in sorted(words, key=lambda w: -len(w)):
        k = w.lower()
        if k in seen or any(k in t.lower() for t in found):
            continue
        seen.add(k)
        found.append("#" + w)
        extra += 1
        if len(found) >= limit or extra >= 6:  # the fixed topics first; at most 6 extra headings from its own words
            break
    return found[:limit]


def _prov_dir(provider, base=None):
    d = os.path.join(root(base), re.sub(r"[^0-9A-Za-z_\-]", "_", provider or "bridge"))
    os.makedirs(d, exist_ok=True)
    return d


def _db(provider, base=None):
    db = sqlite3.connect(os.path.join(_prov_dir(provider, base), "index.sqlite"), timeout=30)
    db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS msgs USING fts5(at, chat, chat_name, who, model, topics, text, summary, journal UNINDEXED, norm)")
    return db


def record(provider, chat, chat_name, who, text, model="", summary_path="", tools=None, base=None, when=None):
    """One message into the AI's journal and index, at once. Returns the journal file, or '' when drive Y is not available."""
    text = (text or "").strip()
    if not text:
        return ""
    when = when or dt.datetime.now()
    topics = topics_for(text)
    rec = {"at": when.isoformat(timespec="seconds"), "chat": chat, "chat_name": chat_name, "who": who, "model": model,
           "topics": topics, "text": text, "summary": summary_path, "tools": tools or []}
    try:
        with _lock:
            jd = os.path.join(_prov_dir(provider, base), "journal", f"{when:%Y}", f"{when:%m}")
            os.makedirs(jd, exist_ok=True)
            jf = os.path.join(jd, f"{when:%d}.jsonl")
            with open(jf, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            db = _db(provider, base)
            with db:
                db.execute("INSERT INTO msgs VALUES (?,?,?,?,?,?,?,?,?,?)", (rec["at"], chat, chat_name, who, model, " | ".join(topics),
                                                                            text, summary_path, jf, _norm(text)))
            db.close()
            _topics_note(provider, topics, rec["at"], base)
        return jf
    except OSError:
        return ""


def _topics_note(provider, topics, at, base=None):
    p = os.path.join(_prov_dir(provider, base), "topics.json")
    try:
        cur = json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        cur = {}
    for t in topics:
        e = cur.setdefault(t, {"count": 0, "first": at})
        e["count"] += 1
        e["last"] = at
    with open(p, "w", encoding="utf-8") as f:
        json.dump(cur, f, ensure_ascii=False, indent=0)


def rebuild(provider, base=None):
    """The index again from the journal (a missing or broken index never loses the history)."""
    d = _prov_dir(provider, base)
    try:
        os.replace(os.path.join(d, "index.sqlite"), os.path.join(d, f"index.sqlite.old-{dt.datetime.now():%Y%m%d-%H%M%S}"))
    except OSError:
        pass
    db = _db(provider, base)
    n = 0
    with db:
        for jf in sorted(glob.glob(os.path.join(d, "journal", "*", "*", "*.jsonl"))):
            for line in open(jf, encoding="utf-8"):
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                db.execute("INSERT INTO msgs VALUES (?,?,?,?,?,?,?,?,?,?)", (r.get("at"), r.get("chat"), r.get("chat_name"), r.get("who"),
                           r.get("model"), " | ".join(r.get("topics") or []), r.get("text"), r.get("summary"), jf, _norm(r.get("text"))))
                n += 1
    db.close()
    return n


def search(provider, query="", topic="", chat="", since="", until="", limit=20, base=None):
    """Messages of this AI's history: words (FTS), topic, conversation, dates. A missing index is rebuilt from the journal first."""
    d = _prov_dir(provider, base)
    if not os.path.exists(os.path.join(d, "index.sqlite")):
        rebuild(provider, base)
    db = _db(provider, base)
    where, args = [], []
    terms = " ".join(f'"{w}"*' for w in re.findall(r"[\w\u0590-\u05ff']+", query or "")[:8])
    if terms:
        where.append("msgs MATCH ?")
        args.append(terms)
    if topic:
        where.append("topics LIKE ?")
        args.append(f"%{topic}%")
    if chat:
        where.append("(chat = ? OR chat_name LIKE ?)")
        args += [chat, f"%{chat}%"]
    if since:
        where.append("at >= ?")
        args.append(since)
    if until:
        where.append("at <= ?")
        args.append(until)
    sql = "SELECT at, chat_name, who, model, topics, text, summary FROM msgs" + (" WHERE " + " AND ".join(where) if where else "") + \
          " ORDER BY at DESC LIMIT ?"
    try:
        rows = db.execute(sql, args + [int(limit)]).fetchall()
    finally:
        db.close()
    return [{"at": r[0], "chat": r[1], "who": r[2], "model": r[3], "topics": r[4], "text": r[5], "summary": r[6]} for r in rows]


SUMMARY_QUOTA_GB = 50


def daily_summaries(day=None, base=None):
    """Owner 22.11 (5.3, the 50 GB of summaries of summaries): each AI's day by topic, and the table of contents of the whole bridge —
    topic -> which AIs, which days, where the summary is — so one AI continues another's work. Software, no AI. Returns the files."""
    day = day or (dt.date.today() - dt.timedelta(days=1))
    out_root = os.path.join(root(base), "_bridge")
    written = []
    for d in sorted(glob.glob(os.path.join(root(base), "*"))):
        prov = os.path.basename(d)
        jf = os.path.join(d, "journal", f"{day:%Y}", f"{day:%m}", f"{day:%d}.jsonl")
        if prov.startswith((".", "_")) or not os.path.exists(jf):
            continue
        rows = []
        for line in open(jf, encoding="utf-8"):
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
        topics = {}
        for r in rows:
            for t in (r.get("topics") or [])[:6]:
                if not t.startswith("#"):
                    topics.setdefault(t, []).append(r)
        lines = [f"# {prov} — {day:%d.%m.%Y} ({len(rows)} הודעות)", f"יומן מלא: {jf.replace(os.sep, '/')}", ""]
        for t, rs in sorted(topics.items(), key=lambda kv: -len(kv[1])):
            lines.append(f"## {t} ({len(rs)})")
            for r in [x for x in rs if x.get("who") == "יקיר"][:5]:
                lines.append(f"- [{r['at'][11:16]}] {r.get('chat_name') or ''}: {' '.join(r['text'].split())[:160]}")
            sums = sorted({r.get("summary") for r in rs if r.get("summary")})
            if sums:
                lines.append("  תקצירי סשן: " + " · ".join(sums))
        sd = os.path.join(out_root, prov, "summaries")
        os.makedirs(sd, exist_ok=True)
        sf = os.path.join(sd, f"{day:%Y-%m-%d}.md")
        with open(sf, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        written.append(sf)
        # the bridge-wide topic index
        idx_p = os.path.join(out_root, "topics-index.json")
        try:
            idx = json.load(open(idx_p, encoding="utf-8"))
        except (OSError, ValueError):
            idx = {}
        for t, rs in topics.items():
            e = idx.setdefault(t, {})
            e.setdefault(prov, {})[f"{day:%Y-%m-%d}"] = {"count": len(rs), "summary": sf.replace(os.sep, "/")}
        with open(idx_p, "w", encoding="utf-8") as f:
            json.dump(idx, f, ensure_ascii=False, indent=0)
        md = ["# תוכן עניינים נושאי — כל הגשר, כל הבינות", "(נבנה כל יום ע\"י הגשר, בלי בינה)", ""]
        for t in sorted(idx):
            md.append(f"## {t}")
            for p_, days in sorted(idx[t].items()):
                last = sorted(days)[-1]
                md.append(f"- {p_}: {len(days)} ימים, אחרון {last} → {days[last]['summary']}")
        with open(os.path.join(out_root, "topics-index.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(md) + "\n")
    return written


def size_gb(provider, base=None):
    total = 0
    for dp, _, files in os.walk(_prov_dir(provider, base)):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(dp, f))
            except OSError:
                pass
    return total / 1e9


def enforce_quota(provider, quota_gb=QUOTA_GB, base=None):
    """When the AI's folder is over its quota: the oldest days leave the journal (owner 22.11: oldest out, newest in), the index is
    rebuilt. Returns the days removed ([] when under the quota)."""
    removed = []
    days = sorted(glob.glob(os.path.join(_prov_dir(provider, base), "journal", "*", "*", "*.jsonl")))
    while days and size_gb(provider, base) > quota_gb:
        oldest = days.pop(0)
        try:
            os.remove(oldest)
            removed.append(oldest)
        except OSError:
            break
    if removed:
        rebuild(provider, base)
    return removed
