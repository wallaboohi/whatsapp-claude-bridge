"""Extra QA: question-bank integrity, answer-position/length bias, accessibility, external requests, perfect/zero score flows."""
import json, pathlib, re, collections, itertools
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path("<<YB_HOME_FWD>>/whatsapp-mcp/research/eod-course/course")
URL = (ROOT / "index.html").as_uri() + "?test=1"
with sync_playwright() as _p:
    _b = _p.chromium.launch(); _g = _b.new_page(); _g.goto(URL)
    stages = _g.evaluate("STAGES.map(s=>({id:s.id,questions:s.questions.map(q=>({id:q.id,q:q.q,opts:q.opts,a:q.a,src:q.src}))}))"); _b.close()
issues = []
def bad(m): issues.append(m); print("  ✗", m)
print("== 1. שלמות בנק השאלות")
allq = [q for s in stages for q in s["questions"]]
pos = collections.Counter(); longest = 0
for s in stages:
    sp = collections.Counter(q["a"] for q in s["questions"])
    print(s["id"], "תשובה נכונה לפי מיקום:", dict(sorted(sp.items())), "מתוך", len(s["questions"]))
    for q in s["questions"]:
        o = q["opts"]
        if not (2 <= len(o) <= 5): bad(f'{q["id"]}: {len(o)} אפשרויות')
        if not 0 <= q["a"] < len(o): bad(f'{q["id"]}: אינדקס תשובה לא תקף')
        if len(set(o)) != len(o): bad(f'{q["id"]}: אפשרויות כפולות')
        if not q.get("src"): bad(f'{q["id"]}: אין מקור')
        if re.search(r"\?\?\?|�|Ã|×", q["q"] + "".join(o)): bad(f'{q["id"]}: טקסט פגום')
        if len(o[q["a"]]) == max(map(len, o)) and len(o) > 2: longest += 1
        if any(re.search(r"כל התשובות|אף אחת מהתשובות|כולן נכונות", x) for x in o): bad(f'{q["id"]}: "כל התשובות/אף אחת" – מחליש מבחן')
print(f"התשובה הנכונה היא הארוכה ביותר ב-{longest}/{len(allq)} שאלות", "(הטיה — מנוחש)" if longest > 0.5 * len(allq) else "(תקין)")
ids = [q["id"] for q in allq]
if len(set(ids)) != len(ids): bad("מזהי שאלה כפולים")
qs = [q["q"].strip() for q in allq]
if len(set(qs)) != len(qs): bad("ניסוח שאלה כפול")
print("== 2. דפדפן: נגישות, בקשות חיצוניות, ציון מושלם/אפס")
html = (ROOT / "index.html").read_text(encoding="utf8")
if 'lang="he"' not in html or 'dir="rtl"' not in html: bad("חסר lang=he / dir=rtl")
if not re.search(r"<meta[^>]+viewport", html): bad("חסר viewport")
ext = sorted(set(re.findall(r'(?:src|href)="(https?://[^"]+)"', html))); print("קישורים חיצוניים בקובץ:", ext)
ext_req = []
def run(correct):
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 390, "height": 844}); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("request", lambda r: not r.url.startswith(("file:", "data:", "blob:")) and ext_req.append(r.url))
        pg.route("https://ntfy.sh/**", lambda r: r.fulfill(status=200, body="{}"))
        pg.goto(URL); pg.wait_for_timeout(400)
        if run.first:
            run.first = False
            m = pg.evaluate("""()=>({noalt:[...document.images].filter(i=>!i.alt).length, broken:[...document.images].filter(i=>i.complete&&!i.naturalWidth).length,
              unlabeled:[...document.querySelectorAll('input,select,textarea')].filter(e=>!e.labels?.length&&!e.getAttribute('aria-label')&&e.type!=='hidden').length,
              smalltap:[...document.querySelectorAll('button,a')].filter(e=>e.offsetParent&&(e.getBoundingClientRect().height<32)).length,
              title:document.title})""")
            print("תמונות בלי alt / שבורות / שדות בלי תווית / כפתורים <32px:", m); 
            if m["noalt"] or m["broken"]: bad(f"תמונות: {m}")
            if m["unlabeled"]: bad(f'{m["unlabeled"]} שדות בלי תווית')
        pg.click("#toExam"); pg.fill("#f_name", "בודק"); pg.fill("#f_role", "בדיקה")
        pg.click(".stages button:nth-child(1)"); pg.wait_for_timeout(200); n = 0; ans = [q["a"] for q in stages[0]["questions"]]
        order = {q["q"].strip(): q for q in stages[0]["questions"]}
        while pg.locator(".g-opt").count():
            qt = pg.locator(".g-q").inner_text().strip(); q = order.get(qt)
            opts = [o.strip() for o in pg.locator(".g-opt").all_inner_texts()]
            if q is None: n += 1; pg.locator(".g-opt").nth(0).click()
            else:
                ci = [i for i, o in enumerate(opts) if q["opts"][q["a"]].strip() in o]
                idx = ci[0] if (correct and ci) else next(i for i in range(len(opts)) if i not in ci)
                pg.locator(".g-opt").nth(idx).click()
            pg.click("#nxt"); pg.wait_for_timeout(40)
        pg.wait_for_selector("#sendst"); t = pg.locator("body").inner_text()
        sc = pg.locator(".kpi .n").all_inner_texts(); b.close(); return sc, errs
run.first = True
for c in (True, False):
    sc, errs = run(c); print("כל התשובות", "נכונות" if c else "שגויות", "← אחוזים שהוצגו:", sc[:3], "שגיאות JS:", errs)
    if errs: bad(f"שגיאות JS: {errs}")
    if c and (not sc or sc[0] != "100"): bad("ציון מושלם לא הציג 100")
    if not c and (not sc or sc[0] != "0"): bad("כל תשובה שגויה לא הציג 0")
print("בקשות חיצוניות בזמן ריצה:", sorted(set(ext_req)) or "אין")
print("\nסיכום:", "הכל תקין" if not issues else f"{len(issues)} ממצאים")
