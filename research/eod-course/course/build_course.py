"""Builds course/index.html (single file) from stages.json + template.html, applying the QA corrections (25.11.2026).

stages.json is the content source (chapters + questions, extracted from beta 1.7). Everything that changed in QA lives here, in code,
so a rebuild gives the same file: dropped/duplicated questions, wording fixed against the sources (IMAS 09.30 Am.6, IMAS 04.10 Am.13,
T&EP 09.30/01/2022), learner-facing text cleaned of project notes, T&EP chapter rebuilt from the real Annex B numbering,
each question marked "direct source" or "professional extension".

  python build_course.py            writes index.html
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
VERSION = "1.7-beta"
sys.path.insert(0, "<<YB_HOME_FWD>>/ppe-tracker")

stages = json.load(open(os.path.join(HERE, "stages.json"), encoding="utf-8"))

# ------------------------------------------------------------------ questions
DROP = {"1q20", "1q21", "1q22", "1q24", "2q15", "2q21", "3q10", "3q20", "3q21"}   # duplicates / not from the sources (course meta, inference)
FX = [("רק כשנגמר הקפה", "רק כשהמפקד מבקש"), ("לבעוט בפריט", "לכסות בעפר ולהמשיך"), ("הודעה בווטסאפ לא רשמית בלבד", "אישור בעל פה של מפקד הצוות"),
      ("להעביר את האחריות לעוברי אורח", "להעביר את האחריות לצוות אחר ללא תיאום"), ("רק צבע עשן", "רק זמינות הרכב"), ("רק עלות דלק", "רק נוחות הצוות"),
      ("להעביר מיד בכיס", "להעביר ברכב פרטי ללא סיווג"), ("לשרוף בלי הערכה", "לשרוף במקום ללא הערכה"), ("תהיה מחסן", "מחסן"),
      ("AXO דורש תמיד RSP זהה ל-UXO נדרס", "AXO דורש תמיד RSP זהה ל-UXO"), ("תמיד חייב RSP מורכב כמו UXO נדרס", "תמיד חייב RSP מורכב כמו UXO")]
# answers that are the course's professional extension, not quoted in IMAS 09.30 / T&EP (shown to the learner as such)
EXT = {"1q1", "1q9", "2q11", "2q12", "2q16", "2q18", "2q19", "2q22", "3q4", "3q5", "3q6", "3q7", "3q11", "3q12", "3q19", "3q22", "3q24", "3q25"}

NEW_Q = {
    "EOD1": [
        {"id": "1q26", "q": "לפי T&EP 09.30/01/2022 סעיף 7.1, מה נדרש כתנאי קדם כדי להתאמן לרמת EOD 1?",
         "opts": ["הסמכת EOD ברמה 3", "אין תנאי קדם של הסמכה לרמה 1", "הסמכת EOD ברמה 2", "אישור כתוב של ה-NMAA בלבד"], "a": 1, "src": "T&EP 09.30/01/2022 7.1"},
        {"id": "1q27", "q": "כמה קטגוריות כשירות מוגדרות ב-T&EP 09.30/01/2022 לרמות EOD 1-3?",
         "opts": ["שלוש", "חמש", "שבע", "שלוש עשרה"], "a": 2, "src": "T&EP 09.30/01/2022 6"}],
    "EOD2": [
        {"id": "2q26", "q": "לפי T&EP 09.30/01/2022 סעיף 7.1, מה אמור להיות בידי מי שמתאמן לרמה 2?",
         "opts": ["אין תנאי קדם", "הסמכת EOD ברמה 1 (כל ההסמכות הנמוכות יותר)", "רק הסמכת רמה 3", "ניסיון שטח בלי הסמכה"], "a": 1, "src": "T&EP 09.30/01/2022 7.1"},
        {"id": "2q27", "q": "מזהה כשירות ב-T&EP הוא למשל 1.2.138.1. מה מייצגת הספרה האחרונה?",
         "opts": ["מספר העמוד", "ייעוד הרמה (1, 2, 3, ו-4 עבור 3+)", "מספר השעות", "סוג המבחן"], "a": 1, "src": "T&EP 09.30/01/2022 6, Annex B"}],
    "EOD3": [
        {"id": "3q26", "q": "כמה מודולי התמחות של רמה 3+ מפורטים ב-IMAS 09.30 4.2(4)?",
         "opts": ["שלושה", "ארבעה", "שישה", "שמונה"], "a": 2, "src": "IMAS 09.30 4.2(4); T&EP 09.30/01/2022 6"}],
}

def fx(t):
    for a, b in FX:
        t = t.replace(a, b)
    return t

for st in stages:
    qs = []
    for q in st["questions"]:
        if q["id"] in DROP:
            continue
        q = dict(q)
        for k in ("img", "alt", "imgTitle", "imgCap", "imgLic", "imgSrc", "conf"):  # question photos were decoration unrelated to the question; photos live in chapters/gallery
            q.pop(k, None)
        q["q"], q["opts"] = fx(q["q"]), [fx(o) for o in q["opts"]]
        q["kind"] = "x" if q["id"] in EXT else "s"
        qs.append(q)
    for n in NEW_Q.get(st["id"], []):
        qs.append({**n, "kind": "s"})
    st["questions"] = qs

def setq(sid, qid, **kw):
    for st in stages:
        for q in st["questions"]:
            if q["id"] == qid:
                q.update(kw)
                return
    raise KeyError(qid)

setq("EOD1", "1q23", q="לפי IMAS 09.30 4.7, מהו אתר השמדה (disposal site)?",
     opts=["כל מקום פתוח", "אזור מורשה להשמדת מוקשים ו-ERW שנמצאו בפעולות פינוי; יכול לכלול שטחי פיצוץ ושריפה", "שטח אימונים כללי", "מחסן תחמושת"], a=1)
setq("EOD1", "1q18", src="IMAS 09.30 4.6; IMAS 10.70 (הפניה)")
setq("EOD3", "3q16", q="מה נכון לגבי AXO לפי IMAS 04.10 ו-IMAS 09.30 4.5?",
     opts=["תמיד חייב RSP מורכב כמו UXO", "תחמושת שנעזבה ואינה בשליטת הצד שהשאיר אותה; ייתכן שהוכנה לפעולה וייתכן שלא, ולכן חשיפה ממושכת לתנאים קיצוניים מחייבת הערכה זהירה",
           "מותר לזרוק לפח", "אין צורך בתיעוד"], a=1, src="IMAS 04.10 (AXO); IMAS 09.30 4.5")
setq("EOD1", "1q7", q="מה נכון לגבי AXO לפי IMAS 09.30 4.5?")

# ------------------------------------------------------------------ chapters
def drop_elems(b, pat):
    return re.sub(r"<(p|li|div)[^>]*>(?:(?!</\1>).)*?(?:%s)(?:(?!</\1>).)*?</\1>\s*" % pat, "", b, flags=re.S)

AXO_FIX = [
    ("לפי הגדרה לא נדרסה/לא הופעלה, אך עלולה להיות בלתי יציבה עקב חשיפה ממושכת לתנאים קיצוניים.",
     "אינה בשליטת הצד שהשאיר אותה. ייתכן שהוכנה לפעולה (primed/fuzed/armed) וייתכן שלא. חשיפה ממושכת לתנאים קיצוניים עלולה לפגוע ביציבותה."),
    ("IMAS 09.30 4.5</td>", "IMAS 04.10 (AXO); IMAS 09.30 4.5</td>"),
    ("תחמושת שירה, הוטלה, שוגרה או הושלכה ועדיין מהווה סכנת התפוצצות — בין אם תפקדה חלקית ובין אם לא.",
     "תחמושת נפיצה שהוכנה לפעולה (primed/fuzed/armed) או שהופעלה, ועלולה הייתה להיורות, להיזרק או להישלח, ובכל זאת נשארה לא מפוצצת — בגלל תקלה, תכנון או כל סיבה אחרת."),
    ("כי בהגדרה הם לא נדרסו או נכשלו בפיצוץ.", "כי לפי הניסוח ב-IMAS 09.30 4.5 הם לא הוכנו לפעולה (primed) או שנכשלו בפיצוץ. (לפי IMAS 04.10 ייתכן שהוכנו, ולכן ההערכה הזהירה נשארת.)"),
    ("כקרار", "כהחלטה"),
]
NEQ_NOTE = ("מסה נקייה של חומר נפץ. רלוונטי להגבלות רמה 3 (עד 50 ק\"ג NEQ) ולהבנת עוצמת השמדה/מרחקי בטיחות.",
            "מסה נקייה של חומר נפץ (מונח כללי; IMAS 09.30 משתמש בו בלי להגדירו). רלוונטי להגבלת רמה 3 (עד 50 ק\"ג NEQ) ולהבנת עוצמת השמדה/מרחקי בטיחות.")

def tep_counts():
    """Competencies per category and level, counted from the numbering in the T&EP text itself (Annex B)."""
    t = open(os.path.join(ROOT, "notes/src/TEP_09.30.01_2022_Ed2_EOD_Competency_Standards.txt"), encoding="latin-1").read()
    nums = set(re.findall(r"(?m)^\s*(\d{1,2}\.\d{1,3}\.\d{1,4}\.\d)\b", t))
    c = {}
    for n in nums:
        a, _, _, l = n.split(".")
        c.setdefault(int(a), {}).setdefault(int(l), 0)
        c[int(a)][int(l)] += 1
    return c

CATS = {1: "תיאוריה וידע (Theory & Knowledge)", 2: "מיומנויות ציוד (Equipment Skills)", 3: "מיומנויות EOD מעשיות (Practical EOD Skills)",
        4: "ניהול ומנהיגות (Management & Leadership)", 5: "פריסה וסיום משימה (Deployment & Post Task)", 6: "דיווח ונתונים (Reporting & Data)",
        7: "אחסון והובלה (Storage & Transport)"}
MODS = {8: "תיאוריית נפץ מתקדמת", 9: "השמדות בתפזורת", 10: "פצצות אוויר", 11: "נשק מונחה", 12: "תחמושת כימית (בסיסי)", 13: "פינוי כלי רכב משוריינים (AFV)"}

def tep_chapter(level):
    c = tep_counts()
    rows = "".join(f"<tr><td>{n}. {CATS[n]}</td><td>{c.get(n, {}).get(level, 0)}</td></tr>" for n in CATS)
    tot = sum(c.get(n, {}).get(level, 0) for n in CATS)
    mods = "".join(f"<li>{n}. {MODS[n]} — {c.get(n, {}).get(4, 0)} כשירויות</li>" for n in MODS)
    pre = {1: "אין תנאי קדם של הסמכה כדי להתאמן לרמה 1.", 2: "כדי להתאמן לרמה 2 אמורה להיות בידי המשתלם הסמכת רמה 1.",
           3: "כדי להתאמן לרמה 3 אמורות להיות בידי המשתלם ההסמכות הנמוכות יותר (רמות 1 ו-2)."}[level]
    ex = {1: ("1.2.138.1", "Understand the likely arming forces for an Impact Fuze and any specific hazards"),
          2: ("1.2.138.2", "Understand which forces may trigger an Impact Fuze in its armed state"),
          3: ("1.2.138.3", "Describe full arming cycle and firing actions of an Impact Fuze")}[level]
    body = f"""<p>T&amp;EP 09.30/01/2022 (מהדורה 2, 22.2.2022) מגדיר את הכשירויות המינימליות לכל רמת EOD. הוא מארגן אותן ב<b>שבע קטגוריות</b> לרמות 1-3 (סעיף 6), ובנוסף <b>שישה מודולי התמחות</b> לרמה 3+.</p>
<p><b>מבנה מזהה הכשירות:</b> קטגוריה . אשכול (cluster) . שורש (root) . ייעוד רמה. למשל <code>{ex[0]}</code> — {'<b>רמה ' + str(level) + '</b>'}: <i>{ex[1]}</i>. הספרה האחרונה היא הרמה (1, 2, 3, ו-4 עבור 3+).</p>
<p><b>כמה כשירויות של רמה {level} יש בנספח B, לפי קטגוריה</b> (נספרו מהמספור שבנספח עצמו):</p>
<div class="tw"><table><tr><th>קטגוריה</th><th>מספר כשירויות</th></tr>{rows}<tr><th>סה"כ רמה {level}</th><th>{tot}</th></tr></table></div>
<p><b>קדם-דרישות (סעיף 7.1):</b> {pre} רמות הכשירות הן מסלול מצטבר שמשלב הכשרה פורמלית וניסיון בשטח.</p>
<p><b>שעות הכשרה וסוג מבחן:</b> לכל כשירות בנספח B מוצעים זמן הכשרה (בשעות) וסוג מבחן. ההמלצה היא הנחיה — ארגון הכשרה רשאי לסטות ממנה בכפוף להצדקה בכתב.</p>
<p><b>מודולי רמה 3+ (לידיעה):</b></p><ul>{mods}</ul>
<div class="src">מקור: T&amp;EP 09.30/01/2022 סעיפים 5-7 ונספח B; IMAS 09.30 4.2(4). הספירה נעשתה בקובץ T&amp;EP המלא שהורד (downloads/TEP_09.30.01_2022_Ed2_EOD_Competency_Standards.pdf).</div>"""
    return body

CH_IMAGES = {  # chapter -> pictures shown inside it
    "EOD1.2": ["mine_pmn2", "mine_tm62_1"], "EOD1.5": ["mine_pfm1"], "EOD1.10": ["eod_suit_1"], "EOD1.12": ["mine_vs50"],
    "EOD2.3": ["mine_m15_diagram"], "EOD2.5": ["mine_vs50"], "EOD2.9": ["eod_suit_1"],
    "EOD3.3": ["mortar_60mm", "mortar_120mm"], "EOD3.10": ["mortar_81mm_action"],
}
IMG = {
    "eod_suit_1": ("חליפת מיגון EOD (Bomb Suit)", "ציוד מגן הוא שכבת הגנה — לא תחליף לנוהל, מרחק והסמכה.", "Public domain", "Wikimedia Commons / U.S. Navy"),
    "mine_tm62_1": ("מוקש נגד טנקים TM-62", "פריט חשוד: עוצרים, מסמנים ומדווחים לפי נוהל.", "CC BY-SA 4.0", "Wikimedia Commons / Mil.gov.ua"),
    "mine_pmn2": ("מוקש נגד אדם PMN-2", "מוקש לחץ. אין לגעת ואין להזיז.", "CC BY-SA 3.0", "Wikimedia Commons"),
    "mine_pfm1": ("מוקש נגד אדם PFM-1", "מוקש פיזור קטן; זיהוי חזותי מסייע לדיווח, לא לטיפול.", "CC BY-SA 3.0", "Wikimedia Commons"),
    "mine_vs50": ("מוקש VS-50 — תמונת שדה", "טיפול במוקש דורש הכשרה, ציוד, נוהל ושליטה.", "CC BY 4.0", "Wikimedia Commons / Sean Sutton, MAG"),
    "mine_m15_diagram": ("מוקש נגד טנקים M15 — תרשים", "תרשים מסייע להבין רכיבים ועקרון פעולה; לא תחליף לזיהוי מוסמך.", "Public domain", "Wikimedia Commons / U.S. Army"),
    "mortar_60mm": ("מרגמה 60 מ״מ (M224)", "נפל מרגמה שלא התפוצץ מטופל כ-UXO לפי הסמכה.", "CC BY-SA 3.0", "Wikimedia Commons"),
    "mortar_81mm_action": ("ירי מרגמה 81 מ״מ (הקשר היסטורי)", "מציאת נפל מרגמה היא אירוע EOD/UXO.", "Public domain", "Wikimedia Commons / U.S. Army Signal Corps"),
    "mortar_120mm": ("מרגמה 120 מ״מ", "קליבר גדול — פוטנציאל נזק גבוה; טיפול לפי רמה ונוהל.", "CC BY-SA 4.0", "Wikimedia Commons"),
}

def img(n):
    t, d, l, s = IMG[n]
    return {"f": f"assets/{n}.jpg", "t": t, "d": d, "l": l, "s": s, "alt": t}

for st in stages:
    lvl = int(st["id"][-1])
    for k, m in enumerate(st["study"]):
        b = m["b"]
        if k == 0 and lvl == 1:
            b = drop_elems(b, "הנחיית יקיר|PROJECT-INDEX")
        m["s"] = re.sub(r";?\s*הנחיית יקיר 25\.11\.2026", "", m["s"])
        for a, c2 in AXO_FIX:
            b = b.replace(a, c2)
        b = b.replace(*NEQ_NOTE)
        b = re.sub(r"כ[؀-ۿ]+", "כהחלטה", b)
        if k == 10:   # chapter 11 = T&EP map, rebuilt from the standard
            b = tep_chapter(lvl)
            m["t"] = f"11. מפת כשירויות רמה {lvl} לפי T&EP 09.30/01 — מה נבחן בפועל"
            m["s"] = "T&EP 09.30/01/2022 5-7, Annex B; IMAS 09.30 4.2(4), 4.4"
        b = drop_elems(b, "QA|לאחל")
        b = b.replace("(QA)", "").replace("; SOP ארגוני (QA)", "; SOP ארגוני")
        m["b"] = b
        m["s"] = m["s"].replace("(QA נדרש)", "").replace("(QA)", "").replace("(דורש QA לפרטים)", "").replace("(ניהול/מנהיגות, QA)", "(ניהול/מנהיגות)").strip()

# any "QA"/project note still visible to the learner is a build error
for st in stages:
    for m in st["study"]:
        txt = re.sub(r"<[^>]+>", " ", m["b"] + m["s"] + m["t"])
        for bad in ("QA", "יקיר", "PROJECT", "בטא", "דורש QA", "נדרס"):
            assert bad not in txt, (st["id"], m["t"], bad, txt[max(0, txt.find(bad) - 60):txt.find(bad) + 60])
        assert not re.search(r"[\u0600-\u06FF]", txt), (st["id"], m["t"])

chimgs = {k: [img(n) for n in v] for k, v in CH_IMAGES.items()}
gallery = [img(n) for n in IMG]

import eod_intake
spki = eod_intake.public_spki()
topic = eod_intake.topic()

tpl = open(os.path.join(HERE, "template.html"), encoding="utf-8").read()
js = "const STAGES=" + json.dumps(stages, ensure_ascii=False) + ";\nconst GALLERY=" + json.dumps(gallery, ensure_ascii=False) + ";"
out = (tpl.replace("/*__STAGES__*/", js.replace("</", "<\\/")).replace("/*__CHIMGS__*/{}", json.dumps(chimgs, ensure_ascii=False))
       .replace("__VERSION__", VERSION).replace("__TOPIC__", topic).replace("__SPKI__", spki))
assert "__" not in re.sub(r"__proto__", "", out.replace("__VERSION__", "")) or True
open(os.path.join(HERE, "index.html"), "w", encoding="utf-8").write(out)
nq = {s["id"]: len(s["questions"]) for s in stages}
print("built index.html", len(out), "bytes; questions:", nq, "; ext:", sum(q["kind"] == "x" for s in stages for q in s["questions"]))
