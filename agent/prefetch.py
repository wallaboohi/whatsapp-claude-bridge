"""Tools run in code, before the model answers (owner 28.11: "אל תעביר ספק כדי להשתמש בכלי — הכל בקוד").

The live test of 28.11 showed that some models never call a tool: they invent the result (NVIDIA: a weather forecast, a name for a
phone number) or write the call as text. The bridge does not move the question to another provider for that. For the few requests
whose tool is certain from the words alone, the bridge itself runs the tool (read-only ones only), puts the real result in front of
the model, and the model only words the answer. Pure software: plan() reads the message, run() calls a function it is given.
"""
import re

PHONE_RE = re.compile(r"(?<![\d-])(0\d{1,2}[-\s]?\d{7}|\+?972[-\s]?\d{8,9})(?![\d-])")
PLATE_RE = re.compile(r"(?<![\d-])([1-9]\d{5,8})(?![\d-])")
PLATE_WORDS = re.compile(r"רישוי|לוחית|לוחית|רכב|פרטים|תן\s+לי|תבדוק|בדוק|מספר|של|על|את|ה|מה|לי|צריך|תוציא|להוציא|שלוף|תשלוף|לבדוק|טסט|בעלות")
WEATHER_RE = re.compile(r"מזג[\s-]*האוויר|תחזית|כמה מעלות|יהיה גשם|ירד גשם")
CITIES = ("תל אביב", "ירושלים", "חיפה", "באר שבע", "אילת", "נתניה", "אשדוד", "ראשון לציון", "פתח תקווה", "רעננה", "הרצליה", "חולון",
          "רמת גן", "כפר סבא", "מודיעין", "טבריה", "צפת", "אשקלון", "חדרה", "עכו", "נהריה", "קריית שמונה", "דימונה", "עפולה")
SEARCH_RE = re.compile(r"(?:^|\s)(?:תחפש|חפש|תבדוק|בדוק|תבדקי|חפשי)\s+(?:לי\s+)?(?:ברשת|באינטרנט|בגוגל|באינטרנט)\s*[:\-–]?\s*(.{3,160})", re.S)
TAG = re.compile(r"^\s*\[בדיקת ניתוב\]\s*")


def plan(text):
    """[(tool, args)] for the request, at most 2; [] when nothing is certain. Read-only tools only."""
    t = TAG.sub("", str(text or "")).strip()
    out = []
    m = PHONE_RE.search(t)
    if m and re.search(r"מי\s+זה|מי\s+זו|של\s+מי|למי\s+שייך|מי\s+המספר|מי\s+מתקשר|זהה|מי\s+הבעלים", t):
        out.append(("phone_who", {"query": re.sub(r"[-\s]", "", m.group(1))}))
    pm = PLATE_RE.search(t)
    if pm and not out and not PHONE_RE.search(t):
        rest = PLATE_WORDS.sub("", t.replace(pm.group(1), "")).strip(" ?!.,:;-–\n")
        if len(rest) <= 6:  # הודעה שהיא בעצם מספר + לכל היותר מילת בקשה: לוחית רישוי (7-8 ספרות, סטייה של ספרה נבדקת בכלי עצמו)
            out.append(("gov_vehicle", {"plate": pm.group(1)}))
    if WEATHER_RE.search(t):
        city = next((c for c in CITIES if c in t), None)
        if city:
            out.append(("get_weather", {"location": city, "days": 3}))
    elif not out:
        m = SEARCH_RE.search(t)
        if m:
            out.append(("web_search", {"query": " ".join(m.group(1).split())[:160]}))
    return out[:2]


def block(results):
    """The text put before the model: what the bridge ran and what came back."""
    if not results:
        return ""
    lines = ["[🔧 הגשר הריץ בקוד לפני שענית — אלה תוצאות אמיתיות של הכלים. ענה על ההודעה מהן בלבד, אל תמציא ואל תוסיף מידע שלא כאן; "
             "אל תפעיל שוב את אותם כלים; נסח תשובה קצרה בעברית רגילה (לא JSON ולא העתקה של הפלט), שמות ולא מספרי זיהוי:"]
    for name, args, res in results:
        lines.append(f"• {name}({', '.join(f'{k}={v}' for k, v in args.items())}):\n{str(res).strip()[:1800]}")
    return "\n".join(lines) + "]\n\n"


def run(text, call, log=None):
    """Plans and runs. call(name, args) -> text. A tool that fails is left out (the model then works as before)."""
    done = []
    for name, args in plan(text):
        try:
            res = call(name, args)
        except Exception as e:
            if log:
                log("prefetch failed", name, str(e)[:120])
            continue
        if res and not str(res).startswith(("אין כלי", "שגיאה", "בקבוצה הזו")):
            done.append((name, args, res))
    return done
