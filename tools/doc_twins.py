"""מחולל מסמכים ודוחות מתקדם — שילוב שני מנועים משלימים (Document Twin Engines):
1. מנוע Typst: טיפוגרפיה מושלמת, עימוד מדויק, מסמכים רשמיים, חוזים, מכתבים משפטיים ודוחות ב-PDF מהיר וקל.
2. מנוע Web Card & Infographics: עיצוב מודרני מבוסס HTML+CSS דרך Playwright להפקת כרטיסי מידע, גרפים ודשבורדים כתמונת PNG חדה לווצאפ.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Dict, List, Optional

TYPST = r"<<YB_HOME_BS1>>\tools\bin\typst.exe"
if not os.path.exists(TYPST):
    TYPST = shutil.which("typst") or "typst"

def typst_render(content_or_file: str, out_pdf: Optional[str] = None, title: str = "", author: str = "יקיר בוחבוט") -> Dict[str, Any]:
    """הפקת מסמך PDF מעוצב ברמה גבוהה באמצעות מנוע Typst.
    
    Args:
        content_or_file: תוכן Typst בטקסט חופשי או נתיב לקובץ .typ
        out_pdf: נתיב לקובץ PDF (אם ריק ייווצר בתיקייה זמנית)
        title: כותרת המסמך
        author: שם מחבר
    """
    if os.path.exists(content_or_file) and content_or_file.endswith(".typ"):
        src_path = content_or_file
    else:
        fd, src_path = tempfile.mkstemp(suffix=".typ")
        os.close(fd)
        
        # תבנית עברית מובנית ב-Typst
        header = f"""
#set page(
  paper: "a4",
  margin: (x: 2.2cm, top: 2.5cm, bottom: 2.5cm),
  header: align(left)[#text(size: 9pt, fill: luma(120))[מסמך רשמי · {title or 'דוח'}]],
  footer: locate(loc => align(center)[#text(size: 9pt, fill: luma(120))[עמוד #loc.page()]])
)
#set text(font: ("Noto Sans Hebrew", "Arial", "David"), lang: "he", dir: rtl, size: 11pt)
#set par(justify: true, leading: 0.75em)

"""
        if title:
            header += f"#align(center)[#text(size: 20pt, weight: \"bold\", fill: rgb(\"#0f2232\"))[{title}]]\n#v(1em)\n"
            
        full_typ = header + content_or_file
        with open(src_path, "w", encoding="utf-8") as f:
            f.write(full_typ)
            
    if not out_pdf:
        fd, out_pdf = tempfile.mkstemp(suffix=".pdf")
        os.close(fd)
        
    cmd = [TYPST, "compile", src_path, out_pdf]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        return {"error": f"שגיאה בהידור Typst: {r.stderr[-300:]}"}
        
    return {
        "success": True,
        "engine": "Typst",
        "pdf_path": out_pdf,
        "size": os.path.getsize(out_pdf)
    }

def render_html_card(html_body: str, out_image: Optional[str] = None, width: int = 800) -> Dict[str, Any]:
    """הפקת כרטיס מידע ויזואלי (Infographic Card) כתמונת PNG לשיתוף בווצאפ באמצעות Playwright."""
    full_html = f"""<!DOCTYPE html>
<html dir="rtl" lang="he">
<head>
<meta charset="utf-8">
<style>
  body {{
    font-family: 'Noto Sans Hebrew', system-ui, -apple-system, sans-serif;
    margin: 0;
    padding: 24px;
    background: #0f172a;
    color: #f8fafc;
    width: {width}px;
    box-sizing: border-box;
  }}
  .card {{
    background: #1e293b;
    border-radius: 16px;
    padding: 24px;
    box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.3);
    border: 1px solid #334155;
  }}
  .header {{
    border-bottom: 2px solid #3b82f6;
    padding-bottom: 12px;
    margin-bottom: 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .title {{
    font-size: 24px;
    font-weight: 700;
    color: #60a5fa;
    margin: 0;
  }}
  .metric-grid {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 16px;
    margin-bottom: 20px;
  }}
  .metric {{
    background: #0f172a;
    padding: 16px;
    border-radius: 12px;
    text-align: center;
    border: 1px solid #334155;
  }}
  .metric-val {{
    font-size: 28px;
    font-weight: 800;
    color: #38bdf8;
  }}
  .metric-label {{
    font-size: 14px;
    color: #94a3b8;
    margin-top: 4px;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin-top: 16px;
  }}
  th, td {{
    padding: 12px;
    text-align: right;
    border-bottom: 1px solid #334155;
  }}
  th {{
    color: #94a3b8;
    font-weight: 600;
  }}
</style>
</head>
<body>
  <div class="card">
    {html_body}
  </div>
</body>
</html>"""

    fd, html_path = tempfile.mkstemp(suffix=".html")
    os.close(fd)
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(full_html)
        
    if not out_image:
        fd, out_image = tempfile.mkstemp(suffix=".png")
        os.close(fd)

    # הרצה דרך Playwright
    script = f"""
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={{"width": {width} + 50, "height": 1200}})
    page.goto("file:///{html_path.replace(os.sep, '/')}")
    card = page.locator(".card")
    card.screenshot(path="{out_image.replace(os.sep, '/')}")
    browser.close()
"""
    fd, py_path = tempfile.mkstemp(suffix=".py")
    os.close(fd)
    with open(py_path, "w", encoding="utf-8") as pf:
        pf.write(script)
        
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", py_path], capture_output=True, text=True, encoding="utf-8")
    if os.path.exists(html_path):
        os.remove(html_path)
    if os.path.exists(py_path):
        os.remove(py_path)
        
    if r.returncode != 0:
        return {"error": f"שגיאה בהפקת תמונה: {r.stderr[-300:]}"}
        
    return {
        "success": True,
        "engine": "WebCard_Playwright",
        "image_path": out_image,
        "size": os.path.getsize(out_image)
    }

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("שימוש: python tools/doc_twins.py typst <text_or_file> [title] | card <html>")
        sys.exit(1)
    cmd = sys.argv[1].lower()
    if cmd == "typst" and len(sys.argv) > 2:
        t = sys.argv[3] if len(sys.argv) > 3 else ""
        print(json.dumps(typst_render(sys.argv[2], title=t), ensure_ascii=False, indent=2))
    elif cmd == "card" and len(sys.argv) > 2:
        print(json.dumps(render_html_card(sys.argv[2]), ensure_ascii=False, indent=2))
