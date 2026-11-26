"""טופס מסירת חליפת מגן (PPE): PDF חד-עמודי לחתימה, ממולא מפרטי העובד בגיליון הנוכחות של החברה.
משחזר את הטופס שנשלח להלל אריה רוטמן ב-15.11.2026, ומשמש לכל עובד חדש.

    uv run --no-project python -I -X utf8 tools/suit_form.py --match אביטבול --name "יהונתן אביטבול" ^
        --out "agent/home/draft_files/טופס_מסירת_חליפת_מגן_יהונתן_אביטבול.pdf"

קריאת הגיליון היא קריאה בלבד, דרך tools/gsheet.py (דורש google-auth). שדות מידה, מספר סידורי, מצב,
תאריך מסירה ות"ז/טלפון נשארים פתוחים בכוונה: הגיליון לא מכיל אותם והם ממולאים ביד בעת המסירה.
"""
import datetime as dt
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GSHEET = os.path.join(ROOT, "tools", "gsheet.py")
NAVY = "#0f2232"
ACCENT = "#f05a3c"


# ------------------------------------------------------------------ company sheet (read-only)
def gsheet(*args, timeout=180):
    uv = shutil.which("uv") or "uv"
    out = subprocess.run([uv, "run", "-q", "--no-project", "--with", "google-auth", "--with", "requests",
                          "python", "-I", "-X", "utf8", GSHEET, *args],
                         capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    if out.returncode != 0:
        raise RuntimeError((out.stderr or out.stdout)[-400:])
    return out.stdout


def sheet_dump():
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    try:
        gsheet("dump", path)
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    finally:
        os.remove(path)


def norm(s):
    """השוואת שמות: בלי רווחים, גרשיים, מקפים וניקוד."""
    s = str(s or "")
    s = re.sub(r"[\u0591-\u05c7]", "", s)
    return re.sub(r"[\s'\"`\-\u2010-\u2015.,]", "", s)


def find_person(dump, match, display_name=None):
    rows = (dump.get("tabs") or {}).get("משכורות") or []
    if not rows:
        raise RuntimeError("לא נמצאה לשונית 'משכורות' בגיליון")
    key = norm(match)
    hits = [r for r in rows[1:] if len(r) > 1 and key and key in norm(r[1])]
    if not hits:
        raise RuntimeError(f"לא נמצא עובד בשם שמכיל '{match}' בלשונית 'משכורות'")
    if len(hits) > 1:
        names = ", ".join(r[1].strip() for r in hits)
        raise RuntimeError(f"'{match}' מתאים ליותר מעובד אחד: {names}. צמצמו את החיפוש")
    row = hits[0]
    hire = ""
    for cell in row:
        m = re.search(r"(\d{1,2}\.\d{1,2}(?:\.\d{2,4})?|\d{1,2}/\d{1,2}(?:/\d{2,4})?)", str(cell))
        if m and "העסקה" in str(cell):
            hire = m.group(1)
            break
    return {"sheet_name": row[1].strip(), "name": (display_name or row[1]).strip(),
            "role": (row[0] or "").strip(), "hire": hire}


# ------------------------------------------------------------------ HTML -> PDF
def build_html(p, date_str, item="חליפת מגן"):
    e = html.escape
    hire = e(p["hire"]) if p["hire"] else "________"
    note = ("פרטי העובד נלקחו מגיליון הנוכחות (תפקיד, שם ותאריך תחילת העסקה). "
            "מידה, מספר סידורי, מצב ותאריך המסירה נשארו פתוחים כדי לא לקבוע שהציוד נמסר ללא אימות.")
    return f"""<!doctype html>
<html lang="he" dir="rtl"><head><meta charset="utf-8"><title>טופס קבלת {e(item)}</title>
<style>
  @page {{ size: A4; margin: 0; }}
  * {{ box-sizing: border-box; }}
  html, body {{ margin: 0; padding: 0; }}
  body {{ font-family: "Segoe UI", "Arial", "David", sans-serif; color: {NAVY}; direction: rtl;
         font-size: 10pt; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  .page {{ width: 210mm; min-height: 297mm; padding: 17mm 17mm 10mm; display: flex; flex-direction: column; }}
  .band {{ background: {NAVY}; color: #fff; border-radius: 3px; padding: 7mm 8mm 6.5mm; }}
  .band h1 {{ margin: 0; font-size: 20.5pt; font-weight: 700; letter-spacing: .2px; }}
  .band .sub {{ margin-top: 2mm; font-size: 7.8pt; color: #c6d0da; }}
  h2 {{ font-size: 11pt; font-weight: 700; margin: 6.5mm 0 0; padding-bottom: 1.6mm;
        border-bottom: 1.6px solid {NAVY}; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 3mm; margin-top: 3mm; }}
  .field {{ border: 1px solid #ccd6df; border-radius: 3px; padding: 2.2mm 3mm 2.6mm; min-height: 15mm; }}
  .field .lbl {{ font-size: 6.9pt; color: #6c7d8d; }}
  .field .val {{ font-size: 10.5pt; font-weight: 700; margin-top: 1mm; }}
  .field .val.blank {{ border-bottom: 1px solid {NAVY}; min-height: 4mm; }}
  .hint {{ font-size: 8.2pt; color: #4a5a6a; margin: 3mm 0 2mm; }}
  table {{ width: 100%; border-collapse: collapse; }}
  th, td {{ border: 1px solid #ccd6df; padding: 1.8mm 2.5mm; text-align: right; }}
  thead th {{ background: #edf1f5; font-size: 8.2pt; font-weight: 700; }}
  tbody td {{ font-size: 9.2pt; }}
  .items td {{ height: 9mm; }}
  .declare {{ border: 1px solid #ccd6df; border-right: 2.5px solid {ACCENT}; border-radius: 2px;
              padding: 4mm 5mm; font-size: 9.3pt; line-height: 1.75; margin-top: 3mm; }}
  .declare p {{ margin: 0 0 1.6mm; }}
  .declare p:last-child {{ margin-bottom: 0; }}
  .sign th {{ background: #edf1f5; font-size: 8.2pt; }}
  .sign .space {{ height: 17mm; }}
  .sign .who {{ font-size: 8.6pt; line-height: 1.9; }}
  .sign .line {{ display: inline-block; border-bottom: 1px solid #7b8b9a; min-width: 34mm; }}
  .foot {{ background: #edf1f5; border-right: 2.5px solid {ACCENT}; font-size: 7.4pt; color: #4a5a6a;
           padding: 2.4mm 3mm; margin-top: 4mm; line-height: 1.55; }}
  .sig {{ margin-top: auto; padding-top: 5mm; border-top: 1px solid #dbe2e8; text-align: center;
          font-size: 7pt; color: #6c7d8d; }}
</style></head>
<body><div class="page">
  <div class="band">
    <h1>טופס קבלת {e(item)}</h1>
    <div class="sub">{e(date_str)} · טופס למילוי ולחתימה אלקטרונית · גדר מזרחית · מקטע D</div>
  </div>

  <h2>פרטי העובד לפי גיליון הנוכחות</h2>
  <div class="grid">
    <div class="field"><div class="lbl">שם מלא</div><div class="val">{e(p["name"])}</div></div>
    <div class="field"><div class="lbl">תפקיד</div><div class="val">{e(p["role"])}</div></div>
    <div class="field"><div class="lbl">תאריך תחילת העסקה כפי שרשום (ללא שנה בגיליון)</div>
      <div class="val">{hire}</div></div>
    <div class="field"><div class="lbl">תעודת זהות / טלפון (להשלמה)</div><div class="val blank">&nbsp;</div></div>
  </div>

  <h2>פרטי הציוד שנמסר בפועל</h2>
  <div class="hint">יש למלא את הפרטים ולאשר רק לאחר בדיקת הציוד שהתקבל בפועל.</div>
  <table class="items">
    <thead><tr><th>פריט</th><th>מידה</th><th>מספר סידורי</th><th>מצב</th><th>תאריך מסירה</th></tr></thead>
    <tbody><tr><td>{e(item)}</td><td></td><td></td><td></td><td></td></tr></tbody>
  </table>

  <h2>הצהרת העובד</h2>
  <div class="declare">
    <p>אני החתום מטה מאשר כי קיבלתי לידיי את פריט הציוד המפורט לעיל, במצב תקין ולשימושי האישי בלבד.</p>
    <p>ידוע לי כי הציוד הינו רכוש החברה, כי עליי לעשות בו שימוש בהתאם להוראות הבטיחות ולנהלי האתר, וכי חובה עליי לעשות בו שימוש בכל שהות בשטח עבודה.</p>
    <p>עליי להחזיר את הציוד במלואו ובמצב תקין בתום העסקתי או עם דרישת האחראי הלוגיסטי. אבדן, נזק מכוון או רשלנות בשמירה על הציוד – באחריותי, בהתאם לנהלי החברה.</p>
  </div>

  <h2>חתימות</h2>
  <table class="sign">
    <thead><tr><th>חתימת העובד המקבל</th><th>חתימת האחראי הלוגיסטי</th></tr></thead>
    <tbody>
      <tr><td class="space"></td><td class="space"></td></tr>
      <tr class="who">
        <td>שם: {e(p["name"])}<br>תאריך: <span class="line"></span></td>
        <td>שם: <span class="line"></span><br>תאריך: <span class="line"></span></td>
      </tr>
    </tbody>
  </table>

  <div class="foot">המסמך הוא טופס ריק לחתימה. {note}</div>
  <div class="sig">4M Defense Ltd · לשימוש פנימי בלבד · מקטע D</div>
</div></body></html>"""


def render_pdf(html_text, out):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:  # fallback: ephemeral env with playwright
        fd, hp = tempfile.mkstemp(suffix=".html")
        os.close(fd)
        with open(hp, "w", encoding="utf-8") as f:
            f.write(html_text)
        uv = shutil.which("uv") or "uv"
        code = ("import sys;from playwright.sync_api import sync_playwright\n"
                "with sync_playwright() as p:\n"
                " b=p.chromium.launch();pg=b.new_page()\n"
                " pg.goto('file:///'+sys.argv[1]);pg.pdf(path=sys.argv[2],format='A4',print_background=True,margin={'top':'0','bottom':'0','left':'0','right':'0'})\n"
                " b.close()")
        subprocess.run([uv, "run", "-q", "--no-project", "--with", "playwright", "python", "-I", "-X", "utf8",
                        "-c", code, hp, out], check=True)
        os.remove(hp)
        return out
    fd, hp = tempfile.mkstemp(suffix=".html")
    os.close(fd)
    with open(hp, "w", encoding="utf-8") as f:
        f.write(html_text)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            pg = b.new_page()
            pg.goto("file:///" + hp.replace("\\", "/"))
            pg.pdf(path=out, format="A4", print_background=True,
                   margin={"top": "0", "bottom": "0", "left": "0", "right": "0"})
            b.close()
    finally:
        os.remove(hp)
    return out


def main(argv):
    import argparse
    if "--args-file" in argv:  # עברית בטוחה: {"match": "...", "name": "...", "out": "..."}
        with open(argv[argv.index("--args-file") + 1], encoding="utf-8") as f:
            saved = json.load(f)
        argv = [x for i, x in enumerate(argv) if x != "--args-file" and (i == 0 or argv[i - 1] != "--args-file")]
        argv = [arg for k, v in saved.items() for arg in (f"--{k.replace('_', '-')}", str(v))] + argv
    ap = argparse.ArgumentParser(description="טופס מסירת חליפת מגן PDF מפרטי גיליון הנוכחות")
    ap.add_argument("--match", required=True, help="טקסט לחיפוש בשם העובד בלשונית משכורות")
    ap.add_argument("--name", help="השם שיודפס בטופס (ברירת מחדל: כפי שכתוב בגיליון)")
    ap.add_argument("--out", help="נתיב קובץ PDF (ברירת מחדל: draft_files/טופס_מסירת_חליפת_מגן_<שם>.pdf)")
    ap.add_argument("--date", help="תאריך על הטופס (ברירת מחדל: היום, dd.mm.yyyy)")
    ap.add_argument("--item", default="חליפת מגן", help="שם הפריט בטופס, למשל: סט מדים חדש")
    ap.add_argument("--sheet-json", help="קובץ dump שמור של הגיליון, במקום קריאה חיה")
    a = ap.parse_args(argv)

    if a.sheet_json:
        with open(a.sheet_json, encoding="utf-8") as f:
            dump = json.load(f)
    else:
        dump = sheet_dump()
    p = find_person(dump, a.match, a.name)
    date_str = a.date or dt.date.today().strftime("%d.%m.%Y")
    out = a.out or os.path.join(ROOT, "agent", "home", "draft_files",
                                f"טופס_מסירת_חליפת_מגן_{p['name'].replace(' ', '_')}.pdf")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    render_pdf(build_html(p, date_str, a.item), out)
    print(json.dumps({"name": p["name"], "sheet_name": p["sheet_name"], "role": p["role"],
                      "hire": p["hire"], "date": date_str, "pdf": os.path.abspath(out)},
                     ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
