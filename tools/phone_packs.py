"""אריזות הקשר מהקלטות הטלפון (יקיר 28.11: "תבנה את אריזות ההקשר, שורה תחתונה והתראות; אין טעם להקליט אם זה לא עובד"). מקליט הרקע ומקליט השיחות מתמללים
ל-Y: ישירות; כאן התמלול נארז, מאונדקס ומסוכם כדי להתריע ולשלוף מידע בעת הצורך:

  * אינדקס טקסט מלא (SQLite FTS5 בתוך phone_audio.db): חיפוש בכל התמלולים, לכל המקליטים, לצמיתות (התמלול נשאר גם אחרי שהאודיו נמחק).
  * אריזה = שיחה אחת (call_id) או רצף קטעי רקע באותה שעה: מה נאמר, סיכום קצר ושורה תחתונה (מודל מקומי דרך local_llm; בלעדיו, חילוץ בקוד).
  * התראה = אריזה עם עניין שדורש טיפול (מילות מפתח + שיחה אמיתית). נשלחת פעם אחת ללוג הגשר.
  * סיכום רזה ליומן הגשר: "הוקלטו X שיחות ווצאפ, X שיחות רגילות, X קטעי רקע עם מלל ענייני, X דורשים התייחסות".

    python tools/pyenv.py run tools/phone_packs.py search "<טקסט>"      חיפוש בכל התמלולים
    python tools/pyenv.py run tools/phone_packs.py build [YYYY-MM-DD]    בונה אריזות ליום (ברירת מחדל היום)
    python tools/pyenv.py run tools/phone_packs.py summary [YYYY-MM-DD]  סיכום רזה
    python tools/pyenv.py run tools/phone_packs.py post-log [YYYY-MM-DD] שולח את הסיכום הרזה ללוג הגשר
    python tools/pyenv.py run tools/phone_packs.py reindex               בונה מחדש את האינדקס מכל התמלולים"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
import phone_audio as pa  # noqa: E402

CALL_KINDS = ("IN_CALL", "IN_COMMUNICATION")
KEYWORDS = ("דחוף", "מחר", "תזכורת", "לא לשכוח", "אל תשכח", "תשלום", "חשבונית", "פגישה", "הסכם", "חוזה", "תאריך", "שעה", "טיפול", "תקלה", "הזמנה", "משלוח")
NL = chr(10)


def con():
    c = pa.db()
    c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS rec_fts USING fts5(transcript, kind UNINDEXED, day UNINDEXED, tokenize='unicode61')")
    c.execute("""CREATE TABLE IF NOT EXISTS fact (id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT, pack_id INTEGER, subject TEXT, claim TEXT, value TEXT, who TEXT, created TEXT,
                 UNIQUE(pack_id, subject, claim))""")
    c.execute("""CREATE TABLE IF NOT EXISTS pack (id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT, kind TEXT, start TEXT, end TEXT, rec_ids TEXT UNIQUE,
                 words INTEGER, summary TEXT, bottom TEXT, alert INTEGER DEFAULT 0, alerted INTEGER DEFAULT 0, created TEXT)""")
    return c


def index(rid):
    c = con()
    r = c.execute("SELECT transcript, kind, day FROM rec WHERE id = ? AND status = 'transcribed'", (rid,)).fetchone()
    if r:
        c.execute("DELETE FROM rec_fts WHERE rowid = ?", (rid,))
        c.execute("INSERT INTO rec_fts (rowid, transcript, kind, day) VALUES (?,?,?,?)", (rid, r[0], r[1], r[2]))
        c.commit()


def reindex():
    c = con()
    c.execute("DELETE FROM rec_fts")
    n = 0
    for rid, tr, kind, day in c.execute("SELECT id, transcript, kind, day FROM rec WHERE status = 'transcribed' AND transcript IS NOT NULL").fetchall():
        c.execute("INSERT INTO rec_fts (rowid, transcript, kind, day) VALUES (?,?,?,?)", (rid, tr, kind, day))
        n += 1
    c.commit()
    return n


def search(q, limit=15):
    c = con()
    terms = " ".join('"' + w.replace('"', "") + '"' for w in q.split() if w)
    rows = c.execute("SELECT r.id, r.started, r.kind, r.source, r.seconds, snippet(rec_fts, 0, '[', ']', ' … ', 14) FROM rec_fts JOIN rec r ON r.id = rec_fts.rowid WHERE rec_fts MATCH ? ORDER BY r.started DESC LIMIT ?",
                     (terms, limit)).fetchall()
    return [{"id": r[0], "at": r[1], "kind": r[2], "source": r[3], "seconds": r[4], "snippet": r[5]} for r in rows]


def _words(t):
    return [w for w in re.findall(r"[א-ת]+", t or "")]


def substantive(t):
    """מלל ענייני: לפחות 12 מילים ולא חזרה על אותן מילים (רעש כמו "שאלה נפי" שלוש פעמים)."""
    w = _words(t)
    return len(w) >= 12 and len(set(w)) / len(w) >= 0.5


def clusters(day):
    c = con()
    rows = c.execute("SELECT id, started, kind, source, call_id, transcript FROM rec WHERE day = ? AND status = 'transcribed' ORDER BY started", (day,)).fetchall()
    out, cur = [], None
    for rid, st, kind, src, cid, tr in rows:
        t = dt.datetime.fromisoformat(st)
        if cid:
            if cur and cur.get("cid") == cid:
                cur["ids"].append(rid); cur["text"] += NL + (tr or ""); cur["end"] = st
                continue
            cur = {"kind": kind, "cid": cid, "start": st, "end": st, "ids": [rid], "text": tr or ""}
            out.append(cur)
        else:
            if cur and not cur.get("cid") and (t - dt.datetime.fromisoformat(cur["end"])).total_seconds() <= 600:
                cur["ids"].append(rid); cur["text"] += NL + (tr or ""); cur["end"] = st
                continue
            cur = {"kind": "LISTEN", "cid": None, "start": st, "end": st, "ids": [rid], "text": tr or ""}
            out.append(cur)
    return out


def summarize(text):
    """(סיכום, שורה תחתונה) ממודל מקומי דרך local_llm (ללא ספק ענן); בלעדיו חילוץ בקוד."""
    short = (text or "").strip()
    try:
        import local_llm
        prompt = ("להלן תמלול של שיחה או דיבור שהוקלטו בטלפון של יקיר. כתוב בעברית שתי שורות בלבד: " + NL + "סיכום: משפט אחד על מה דובר." + NL +
                  "שורה תחתונה: מה נדרש מיקיר או מה חשוב לזכור (אם אין, כתוב: אין דבר שדורש טיפול)." + NL + NL + "תמלול:" + NL + short[:3500])
        out, who = local_llm.generate("fast", prompt, num_predict=160, timeout=120)
        s = re.search(r"סיכום:\s*(.+)", out)
        b = re.search(r"שורה תחתונה:\s*(.+)", out)
        if s and b:
            return s.group(1).strip()[:300], b.group(1).strip()[:300]
    except Exception:  # noqa: BLE001
        pass
    sents = [x.strip() for x in re.split(r"(?<=[.!?])\s+", short) if x.strip()]
    return (" ".join(sents[:2])[:300] or short[:200]), "(סיכום בקוד, בלי מודל: " + ("יש מילות עניין" if any(k in short for k in KEYWORDS) else "אין דבר שדורש טיפול") + ")"


def needs_attention(kind, text):
    hits = [k for k in KEYWORDS if k in (text or "")]
    return bool(hits) and (kind in CALL_KINDS and len(_words(text)) >= 8 or len(hits) >= 2 and substantive(text))


def build(day=None):
    day = day or dt.date.today().isoformat()
    c = con()
    made = 0
    for cl in clusters(day):
        key = ",".join(map(str, cl["ids"]))
        if c.execute("SELECT 1 FROM pack WHERE rec_ids = ?", (key,)).fetchone():
            continue
        if cl["kind"] == "LISTEN" and not substantive(cl["text"]):
            continue  # רעש רקע לא נארז
        summ, bottom = summarize(cl["text"])
        c.execute("INSERT INTO pack (day, kind, start, end, rec_ids, words, summary, bottom, alert, created) VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (day, cl["kind"], cl["start"], cl["end"], key, len(_words(cl["text"])), summ, bottom, int(needs_attention(cl["kind"], cl["text"])), dt.datetime.now().isoformat(timespec="seconds")))
        made += 1
    c.commit()
    return {"day": day, "new_packs": made}


def _norm(s):
    return " ".join(re.sub(r"[^\u05d0-\u05eaA-Za-z0-9 ]", " ", s or "").split())


def facts(day=None):
    """פענוח האריזות לעובדות (יקיר 28.11): לכל אריזה עד 5 עובדות מובנות: נושא, מה נטען, ערך (מספר, תאריך, שעה, סכום), ומי אמר. מודל מקומי (local_llm), בלי ספק ענן.
    רק אריזות עם מלל ענייני. שמות אנשים לא מומצאים: מה שנאמר כלשונו."""
    import local_llm
    day = day or dt.date.today().isoformat()
    c = con()
    made = 0
    for pid, text_ids, summ in c.execute("SELECT id, rec_ids, summary FROM pack WHERE day = ? AND id NOT IN (SELECT DISTINCT pack_id FROM fact)", (day,)).fetchall():
        ids = [int(x) for x in text_ids.split(",") if x]
        text = " ".join((c.execute("SELECT transcript FROM rec WHERE id = ?", (i,)).fetchone() or [""])[0] or "" for i in ids)
        if len(_words(text)) < 12:
            continue
        prompt = ("מהתמלול הבא חלץ עד 5 עובדות ברורות בלבד. החזר רשימת JSON של אובייקטים עם המפתחות: subject (על מה מדובר, 1-3 מילים), claim (מה נטען, משפט קצר), "
                  "value (מספר, תאריך, שעה או סכום אם יש, אחרת ריק), who (מי אמר, אם נאמר). אל תמציא; אם אין עובדות ברורות החזר [].")
        try:
            out, _w = local_llm.generate("fast", prompt + NL + NL + "תמלול:" + NL + text[:3500], num_predict=400, timeout=120)
            m = re.search(r"\[.*\]", out, re.S)
            rows = json.loads(m.group(0)) if m else []
        except Exception:  # noqa: BLE001
            continue
        for r in rows[:5]:
            if not isinstance(r, dict) or not r.get("subject") or not r.get("claim"):
                continue
            c.execute("INSERT OR IGNORE INTO fact (day, pack_id, subject, claim, value, who, created) VALUES (?,?,?,?,?,?,?)",
                      (day, pid, _norm(str(r["subject"]))[:60], str(r["claim"])[:200], str(r.get("value") or "")[:60], str(r.get("who") or "")[:40], dt.datetime.now().isoformat(timespec="seconds")))
            made += 1
    c.commit()
    return {"day": day, "new_facts": made}


def contradictions(days=14):
    """סתירות: אותו נושא עם ערך שונה בעובדות שונות (מספר, שעה, סכום, תאריך) בטווח ימים. כל סתירה עם שני המקורות, לבדיקה אנושית. לא קובעים מי צודק."""
    c = con()
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    rows = c.execute("SELECT id, day, subject, claim, value, pack_id FROM fact WHERE day >= ? AND value != '' ORDER BY subject, day", (since,)).fetchall()
    by = {}
    for r in rows:
        by.setdefault(r[2], []).append(r)
    out = []
    for subj, items in by.items():
        vals = {}
        for r in items:
            vals.setdefault(_norm(r[4]), r)
        if len(vals) >= 2:
            a, b = list(vals.values())[:2]
            out.append({"subject": subj, "a": {"day": a[1], "claim": a[3], "value": a[4], "pack": a[5]}, "b": {"day": b[1], "claim": b[3], "value": b[4], "pack": b[5]}})
    return out


def summary(day=None):
    day = day or dt.date.today().isoformat()
    c = con()
    wa = c.execute("SELECT COUNT(DISTINCT call_id) FROM rec WHERE day = ? AND kind = 'IN_COMMUNICATION' AND call_id != ''", (day,)).fetchone()[0]
    reg = c.execute("SELECT COUNT(DISTINCT call_id) FROM rec WHERE day = ? AND kind = 'IN_CALL' AND call_id != ''", (day,)).fetchone()[0]
    bg = sum(1 for cl in clusters(day) if cl["kind"] == "LISTEN" and substantive(cl["text"]))
    att = c.execute("SELECT COUNT(*) FROM pack WHERE day = ? AND alert = 1", (day,)).fetchone()[0]
    return {"day": day, "whatsapp_calls": wa, "regular_calls": reg, "background_substantive": bg, "needs_attention": att, "contradictions": len(contradictions())}


def lean_text(day=None):
    s = summary(day)
    return (f"🎙️ הקלטות {s['day'][8:]}.{s['day'][5:7]}: {s['whatsapp_calls']} שיחות ווצאפ · {s['regular_calls']} שיחות רגילות · "
            f"{s['background_substantive']} קטעי רקע עם מלל ענייני · {s['needs_attention']} דורשים התייחסות" + (f" · {s['contradictions']} סתירות לבדיקה" if s["contradictions"] else ""))


def _log_group():
    try:
        g = json.load(open(ROOT + "/agent/groups.json", encoding="utf-8"))
        return next((jid for jid, v in g.items() if isinstance(v, dict) and v.get("purpose") == "log"), "")
    except (OSError, ValueError):
        return ""


def post(text):
    """שולח ללוג הגשר (קבוצת הבקרה של הגשר, בלי טיוטה) דרך tools/wa_send.py."""
    jid = _log_group()
    if not jid:
        return False
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write(text)
        tmp = f.name
    venv = ROOT + "/agent/.venv/Scripts/python.exe"
    r = subprocess.run([venv if os.path.exists(venv) else sys.executable, "-X", "utf8", ROOT + "/tools/wa_send.py", jid, tmp], capture_output=True, timeout=120, creationflags=0x08000000)
    os.remove(tmp)
    return r.returncode == 0


def on_transcribed(rid):
    """נקרא מ-phone_audio.judge אחרי תמלול: אינדוקס, ואם יש עניין דחוף: התראה אחת ללוג (גם בלי המתנה לאריזה המסוכמת)."""
    index(rid)
    c = con()
    r = c.execute("SELECT kind, transcript, started FROM rec WHERE id = ?", (rid,)).fetchone()
    if r and needs_attention(r[0], r[1]):
        kind = {"IN_CALL": "שיחה רגילה", "IN_COMMUNICATION": "שיחת ווצאפ"}.get(r[0], "קטע רקע")
        post(f"🔔 {kind} {r[2][11:16]}: {(r[1] or '')[:240]}" + NL + "(התראה מהקלטות: מילות עניין. החיפוש המלא: phone_audio search)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == "search":
        for x in search(" ".join(a[1:])):
            print(f"#{x['id']} {x['at'][5:16]} {x['kind']} {x['seconds']}s | {x['snippet']}")
    elif a[0] == "build":
        print(json.dumps(build(a[1] if len(a) > 1 else None), ensure_ascii=False))
    elif a[0] == "facts":
        print(json.dumps(facts(a[1] if len(a) > 1 else None), ensure_ascii=False))
    elif a[0] == "contradictions":
        for x in contradictions():
            print(f"סתירה בנושא {x['subject']}: {x['a']['day']} {x['a']['value']} ({x['a']['claim']}) מול {x['b']['day']} {x['b']['value']} ({x['b']['claim']})")
    elif a[0] == "summary":
        print(lean_text(a[1] if len(a) > 1 else None))
    elif a[0] == "post-log":
        t = lean_text(a[1] if len(a) > 1 else None)
        print(t, "| נשלח:", post(t))
    elif a[0] == "reindex":
        print("אונדקסו", reindex(), "תמלולים")
