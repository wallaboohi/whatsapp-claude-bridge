"""סקיל העיצוב של הגשר לווצאפ (יקיר 28.11: "סקיל העיצוב צריך להיבנות בקפידה, להשתפר מלמידת שינויי העיצוב שלי בעורך האוטומציות, להבין וללמוד
טרמינולוגיה עיצובית ולהמליץ גם על התוספות שלו"). הקוד עושה את הבדיקה והלמידה; הסוכן המקומי רק מקבל את ההמלצות ומציע (בלי לשנות הודעות בעצמו).

התיקייה של הסקיל: agent/home/skills/עיצוב-ווצאפ/  (SKILL.md · מילון-עיצוב.md · calibration.json · learned.jsonl · העדפות-שנלמדו.md)

    python tools/pyenv.py run tools/wa_design.py lint "<טקסט>" [--width N]      בדיקת עיצוב: שורות ארוכות, בולד שבור, מפריד לא ברוחב, כיווניות, אורך ההודעה ועוד
    python tools/pyenv.py run tools/wa_design.py lint -f <קובץ>
    python tools/pyenv.py run tools/wa_design.py summary                         מרענן את העדפות-שנלמדו.md מכל השינויים שנשמרו בעורך
    python tools/pyenv.py run tools/wa_design.py recommend                       המלצות לתוספות, לפי מה שנלמד ומה שחסר בהודעות הנוכחיות
    python tools/pyenv.py run tools/wa_design.py calibrate <מקסימום תווים בשורה בטלפון>   קובע את רוחב השורה (הקו המפריד ורוחב המראה בעורך)
העורך קורא ל-record() בכל שמירה ול-lint() מהתפריט (לחצן ימני)."""
import datetime as dt
import json
import os
import re
import sys
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
HOME = ROOT + "/agent/home/skills/עיצוב-ווצאפ"
CAL = HOME + "/calibration.json"
LEARNED = HOME + "/learned.jsonl"
PREFS = HOME + "/העדפות-שנלמדו.md"
MAX_TEXT = 4096          # מגבלת ווצאפ להודעת טקסט
LONG_TEXT = 1200         # מעל זה ההודעה ארוכה לקריאה בטלפון
SEP_CHARS = "━─═▬▰▱—-_"
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿⬀-⯿←-⇿⌀-⏿■-◿✅❌✨⚠️]")
VAR = re.compile(r"\{[\w.]+\}")
NIQQUD = re.compile("[֑-ׇ]")


def calibration():
    try:
        return json.load(open(CAL, encoding="utf-8"))
    except (OSError, ValueError):
        return {"line_width": 32, "source": "ברירת מחדל, עוד לא נמדד בטלפון", "emoji_width": 2}


def width(s, emoji_w=None):
    """הרוחב המוצג של שורה בתווים: סימני ניקוד וכיווניות 0, אימוג'י 2, השאר 1."""
    ew = emoji_w or calibration().get("emoji_width", 2)
    w = 0
    for i, ch in enumerate(s):
        if NIQQUD.match(ch) or unicodedata.category(ch) in ("Mn", "Cf", "Me") or ch in "‏‎️":
            continue
        nxt = s[i + 1] if i + 1 < len(s) else ""
        wide = ord(ch) >= 0x1F000 or nxt == "️" or unicodedata.east_asian_width(ch) in ("W", "F")  # סמל בסיסי כמו ✦ נשאר ברוחב אחד, אימוג'י ממשי ברוחב שניים
        w += ew if wide else 1
    return w


def _f(rule, sev, msg, fix="", line=None):
    return {"rule": rule, "sev": sev, "line": line, "msg": msg, "fix": fix}


def lint(text, line_width=None, sample=None):
    """רשימת ממצאים [{rule, sev (שגיאה/אזהרה/המלצה), line, msg, fix}]. sample = {משתנה: ערך} למדידה אמיתית של שורות עם משתנים."""
    W = int(line_width or calibration().get("line_width", 32))
    out, text = [], text or ""
    lines = text.split("\n")
    if len(text) > MAX_TEXT:
        out.append(_f("אורך-הודעה", "שגיאה", f"ההודעה {len(text)} תווים; ווצאפ חותך מעל {MAX_TEXT}.", "לפצל לשתי הודעות או לקצר."))
    elif len(text) > LONG_TEXT:
        out.append(_f("אורך-הודעה", "המלצה", f"ההודעה ארוכה ({len(text)} תווים); בטלפון זה כמה מסכים.", "להשאיר רק מה שמשנה החלטה, והשאר בקובץ."))
    blanks = 0
    for n, raw in enumerate(lines, 1):
        ln = raw.rstrip()
        filled = VAR.sub(lambda m: str((sample or {}).get(m.group(0)[1:-1], "0000")), ln)
        # מפריד: שורה שכולה תווי קו, ברוחב שונה מרוחב השורה פחות 2
        core = filled.replace("✦", "").replace("‏", "").strip()
        if core and len(core) >= 6 and all(c in SEP_CHARS for c in core) and "{bar}" not in ln:
            want = W - 2
            if width(filled.replace("‏", "").strip()) != want:
                out.append(_f("מפריד-לא-ברוחב", "המלצה", f"קו מפריד ברוחב {width(filled.strip())}; רוחב השורה בטלפון {W}, והקו אמור להיות {want}.", f"להשתמש ב-{{sep}} או באורך {want}.", n))
            continue
        if width(filled.lstrip("‏")) > W and not raw.startswith("```"):
            out.append(_f("שורה-ארוכה", "אזהרה", f"שורה {width(filled)} תווים; בטלפון נכנסים כ-{W}. היא תישבר באמצע.", "לקצר, או לשבור לשתי שורות בכוונה (שורה חדשה לפני החלק האחרון).", n))
        if not ln.strip():
            blanks += 1
            if blanks > 1:
                out.append(_f("שורות-ריקות", "המלצה", "יותר משורה ריקה אחת ברצף.", "להשאיר שורה ריקה אחת בלבד.", n))
            continue
        blanks = 0
        stars = ln.replace("```", "").count("*")
        if stars % 2:
            out.append(_f("בולד-לא-נסגר", "שגיאה", "מספר אי-זוגי של כוכביות; הבולד לא ייסגר (ווצאפ לא חוצה שורות).", "לסגור את הכוכבית באותה שורה.", n))
        if re.search(r"(^|\s)\*\s", ln) or re.search(r"\s\*($|\s)", ln):
            out.append(_f("רווח-ליד-כוכבית", "שגיאה", "רווח אחרי כוכבית פותחת או לפני סוגרת; ווצאפ לא יעשה בולד.", "להצמיד את הכוכבית לטקסט: *כך*.", n))
        if "**" in ln.replace("```", ""):
            out.append(_f("כוכבית-כפולה", "אזהרה", "כוכביות כפולות (Markdown); בווצאפ זה בולד בודד *כך*.", "להשאיר כוכבית אחת מכל צד.", n))
        if re.match(r"^\s*#{1,6}\s", ln):
            out.append(_f("כותרת-markdown", "אזהרה", "כותרת בסימן # אינה נתמכת בווצאפ.", "לכתוב כותרת מודגשת: *כותרת*.", n))
        if re.search(r"\[[^\]]+\]\(https?://", ln):
            out.append(_f("קישור-markdown", "אזהרה", "קישור בצורת [טקסט](כתובת) מוצג גולמי בווצאפ.", "לכתוב את הכתובת כמו שהיא.", n))
        if re.search(r"\d\s?[–-]\s?\d", ln) and re.search(r"[֐-׿]", ln):
            out.append(_f("טווח-במקף", "המלצה", "מקף בין מספרים בתוך עברית מתהפך בכיווניות (19–27 מוצג 27–19).", "לכתוב \"19 עד 27\".", n))
        first = ln.lstrip("‏").lstrip()
        if first and re.match(r"[A-Za-z0-9]", first) and re.search(r"[֐-׿]", text):
            out.append(_f("שורה-לא-מיושרת", "המלצה", "שורה שמתחילה באות לטינית או בספרה בהודעה עברית עלולה להתיישר שמאלה.", "להתחיל את השורה בסימן כיווניות (RLM) או באימוג'י; הגשר מוסיף RLM לבד לכל שורה.", n))
        # עדיפות שנלמדה: בולד על הנתון ולא על השם (יקיר 24.11)
        if n > 1 and re.match(r"^\W*\*[^*{}]+\*\W*$", ln) and len(lines) > 3 and not re.match(r"^\W*📅", ln):
            out.append(_f("בולד-על-שם", "המלצה", "כל השורה מודגשת והיא שם של פרמטר; יקיר מעדיף בולד על הנתון שמוצג.", "להסיר את הכוכביות מהשם ולהדגיש את הערך.", n))
        if len(EMOJI.findall(ln)) > 4 and not re.search("[\U0001F300-\U0001FAFF\u2B1B\u2B1C\u25AB\ufe0f]{4,}", ln):  # פס אימוג'י (🟦🟦🟦) אינו צפיפות
            out.append(_f("צפיפות-אימוג'י", "המלצה", "יותר מארבעה אימוג'י בשורה; קשה לקריאה.", "להשאיר אחד בתחילת השורה.", n))
    return out


def record(adapter, old, new):
    """נקרא מהעורך בכל שמירה: old / new = {מזהה: טקסט}. כותב רשומה לכל טקסט ששונה, עם סוגי השינוי שזוהו."""
    os.makedirs(HOME, exist_ok=True)
    n = 0
    with open(LEARNED, "a", encoding="utf-8") as f:
        for k, after in (new or {}).items():
            before = (old or {}).get(k)
            if before is None or before == after:
                continue
            f.write(json.dumps({"at": dt.datetime.now().isoformat(timespec="seconds"), "adapter": adapter, "id": k, "before": before, "after": after,
                                "kinds": kinds(before, after)}, ensure_ascii=False) + "\n")
            n += 1
    return n


def kinds(a, b):
    """סוגי שינוי עיצוביים בין שני נוסחים (למידת טרמינולוגיה: מה יקיר מוסיף, מסיר ומזיז)."""
    k = []
    cnt = lambda s, c: s.count(c)
    d = lambda x, y: y - x
    if d(cnt(a, "*"), cnt(b, "*")) > 0:
        k.append("הוסיף-בולד")
    if d(cnt(a, "*"), cnt(b, "*")) < 0:
        k.append("הסיר-בולד")
    if d(cnt(a, "\n"), cnt(b, "\n")) > 0:
        k.append("הוסיף-שבירת-שורה")
    if d(cnt(a, "\n"), cnt(b, "\n")) < 0:
        k.append("איחד-שורות")
    if d(len(EMOJI.findall(a)), len(EMOJI.findall(b))) > 0:
        k.append("הוסיף-אימוג'י")
    if d(len(EMOJI.findall(a)), len(EMOJI.findall(b))) < 0:
        k.append("הסיר-אימוג'י")
    if d(cnt(a, "━") + cnt(a, "✦"), cnt(b, "━") + cnt(b, "✦")) > 0:
        k.append("הוסיף-מפריד")
    if d(cnt(a, "━") + cnt(a, "✦"), cnt(b, "━") + cnt(b, "✦")) < 0:
        k.append("הסיר-מפריד")
    if d(len(NIQQUD.findall(a)), len(NIQQUD.findall(b))) > 0:
        k.append("הוסיף-ניקוד")
    if len(VAR.findall(a)) != len(VAR.findall(b)):
        k.append("שינה-משתנים")
    if "_" in b and b.count("_") > a.count("_"):
        k.append("הוסיף-נטוי")
    if "~" in b and b.count("~") > a.count("~"):
        k.append("הוסיף-קו-חוצה")
    if "```" in b and "```" not in a:
        k.append("הוסיף-גופן-מכונה")
    la = max((width(x) for x in a.split("\n")), default=0)
    lb = max((width(x) for x in b.split("\n")), default=0)
    if lb < la - 3:
        k.append("קיצר-שורה-ארוכה")
    if lb > la + 3:
        k.append("האריך-שורה")
    # בולד עבר מהשם לנתון: בכותרת היו כוכביות ונעלמו, ובשורת הנתון נוספו
    ha = a.split("\n")[0] if a else ""
    hb = b.split("\n")[0] if b else ""
    if "*" in ha and "*" not in hb and cnt(b, "*") >= cnt(a, "*"):
        k.append("בולד-עבר-מהשם-לנתון")
    return k or ["שינוי-ניסוח"]


def summary():
    rows = []
    if os.path.exists(LEARNED):
        for line in open(LEARNED, encoding="utf-8"):
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    from collections import Counter
    c = Counter(x for r in rows for x in r["kinds"])
    L = ["# העדפות עיצוב שנלמדו מהעורך", "", f"נוצר אוטומטית ב-{dt.datetime.now():%d.%m.%Y %H:%M} מ-{len(rows)} שינויים שנשמרו בעורך האוטומציות. הסוכן מציע לפיהם; הוא לא משנה הודעות בעצמו.", ""]
    L += ["## מה יקיר עושה הכי הרבה"] + [f"- {k}: {v} פעמים" for k, v in c.most_common(12)] or ["(עוד אין שינויים)"]
    L += ["", "## 20 השינויים האחרונים (לפני ← אחרי)"]
    for r in rows[-20:]:
        L += [f"- {r['at'][:16]} · {r['adapter']} · {r['id']} · {', '.join(r['kinds'])}", f"  לפני: {r['before'][:110]!r}", f"  אחרי: {r['after'][:110]!r}"]
    open(PREFS, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    return {"changes": len(rows), "top": c.most_common(5)}


def recommend():
    """המלצות לתוספות: מה שיקיר עושה לעיתים קרובות ועוד לא הופעל בכל ההודעות, ומה שחסר בהודעות הנוכחיות."""
    out = []
    rows = []
    if os.path.exists(LEARNED):
        rows = [json.loads(x) for x in open(LEARNED, encoding="utf-8") if x.strip()]
    from collections import Counter
    c = Counter(x for r in rows for x in r["kinds"])
    if c["הוסיף-שבירת-שורה"] >= 3:
        out.append("יקיר מוסיף שוב ושוב שבירות שורה: להציע בכל הודעה חדשה שורה נפרדת לכל נתון (כמו בכותרת היום).")
    if c["הוסיף-מפריד"] >= 2 or c["הסיר-מפריד"] >= 2:
        out.append("יש משחק במפרידים: להציע מפריד ברוחב השורה לפני כל יום או נושא, ולכוון את הרוחב מהמדידה בטלפון (calibrate).")
    if c["בולד-עבר-מהשם-לנתון"] >= 1 or c["הוסיף-בולד"] >= 3:
        out.append("יקיר מעדיף בולד על הנתון ולא על השם: להחיל זאת על כל ההודעות החדשות (טמפרטורה, כמות, שעה).")
    if c["הוסיף-ניקוד"] >= 1:
        out.append("יקיר מוסיף ניקוד: להציע ניקוד לכותרות קצרות בלבד (לא לטקסט ארוך, הוא פוגע בקריאות).")
    cal = calibration()
    if "לא נמדד" in str(cal.get("source", "")):
        out.append("רוחב השורה עוד לא נמדד בטלפון: להריץ calibrate אחרי מדידה בווצאפ (הקו המפריד והמראה בעורך תלויים בו).")
    out += ["להציע תמיד: לבדוק כל הודעה חדשה עם lint לפני שליחה.", "אפשר להוסיף שורת סיכום מודגשת בראש הודעות ארוכות (מה השתנה, מה דורש תשומת לב)."]
    return out


def calibrate(n):
    os.makedirs(HOME, exist_ok=True)
    json.dump({"line_width": int(n), "emoji_width": 2, "source": f"נמדד בטלפון של יקיר ב-{dt.datetime.now():%d.%m.%Y}"}, open(CAL, "w", encoding="utf-8"), ensure_ascii=False)
    return calibration()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == "lint":
        t = open(a[a.index("-f") + 1], encoding="utf-8").read() if "-f" in a else a[1]
        w = int(a[a.index("--width") + 1]) if "--width" in a else None
        for x in lint(t, w):
            print(f"[{x['sev']}] {('שורה ' + str(x['line']) + ': ') if x['line'] else ''}{x['msg']} {x['fix']}")
    elif a[0] == "summary":
        print(json.dumps(summary(), ensure_ascii=False))
    elif a[0] == "recommend":
        print("\n".join("• " + x for x in recommend()))
    elif a[0] == "calibrate":
        print(json.dumps(calibrate(a[1]), ensure_ascii=False))
