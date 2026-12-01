# /// script
# dependencies = ["pymupdf", "openpyxl", "python-docx", "playwright", "axe-playwright-python", "jinja2", "xlsxwriter", "matplotlib", "pillow"]
# ///
"""תצוגה מקדימה ובדיקת נגישות לקבצים שהגשר יוצר (יקיר 01.12.2026) — לכל בינה.

הרצה: PYTHONUTF8=1 uv run -q --script <<YB_HOME_FWD>>/whatsapp-mcp/tools/preview.py <פקודה> <קובץ> [--out <תיקייה>] [--zoom 1.5]
  render <קובץ>  : xlsx/docx/pptx/html/pdf -> PNG לכל עמוד (דרך LibreOffice ל-PDF); מדפיס נתיבי תמונות לצפייה בעין
  check  <קובץ>  : בדיקת נגישות ופריסה: גופן קטן, ניגודיות, כותרת/שורה קפואה, RTL, עמודות צרות (xlsx/docx), עמודים כמעט ריקים/גלישה (PDF)
  all    <קובץ>  : שניהם
  axe    <html>  : בדיקת נגישות מלאה (axe-core) לדף HTML, למשל טפסי חתימה; מדפיס הפרות וחומרה
  html2pdf <html> : PDF מ-HTML/CSS עם Chromium (עברית RTL), בלי GTK; עם jinja2 מרנדרים תבנית ל-HTML קודם
קובץ המקור לא משתנה. פלט ב-%TEMP%/preview_<שם> אם לא צוין --out.
"""
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

import pymupdf

SOFFICE = "<<YB_HOME_FWD>>/tools/libreoffice/program/soffice.exe"
MIN_PT = 10


def to_pdf(src: Path, out: Path) -> Path:
    if src.suffix.lower() == ".pdf":
        return src
    subprocess.run([SOFFICE, "--headless", "--convert-to", "pdf", "--outdir", str(out), str(src)],
                   check=True, capture_output=True)
    return out / (src.stem + ".pdf")


def render(src: Path, out: Path, zoom: float):
    pdf = to_pdf(src, out)
    doc = pymupdf.open(pdf)
    paths = []
    for i, page in enumerate(doc):
        p = out / f"{src.stem}_p{i + 1}.png"
        page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).save(p)
        paths.append(p)
    print(f"PDF: {pdf} ({len(doc)} עמודים)")
    for p in paths:
        print(p)
    return pdf


def lum(rgb: str) -> float:
    r, g, b = (int(rgb[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def rgb_of(color, default):
    v = getattr(color, "rgb", None) if color is not None else None
    return v[-6:] if isinstance(v, str) and len(v) >= 6 else default


def check_xlsx(src: Path):
    import openpyxl
    wb = openpyxl.load_workbook(src)
    issues = []
    for ws in wb:
        if ws.sheet_view.rightToLeft is not True:
            issues.append(f"[{ws.title}] הגיליון לא RTL (rightToLeft)")
        if not ws.freeze_panes:
            issues.append(f"[{ws.title}] אין שורת כותרת קפואה")
        small, low, seen = 0, 0, set()
        for row in ws.iter_rows():
            for c in row:
                if c.value is None:
                    continue
                if (c.font.sz or 11) < MIN_PT:
                    small += 1
                fg = rgb_of(c.font.color, "000000")
                bg = rgb_of(c.fill.fgColor, "FFFFFF") if c.fill and c.fill.fill_type == "solid" else "FFFFFF"
                if (fg, bg) not in seen:
                    seen.add((fg, bg))
                    try:
                        if contrast(fg, bg) < 4.5:
                            low += 1
                            issues.append(f"[{ws.title}] ניגודיות {contrast(fg, bg):.1f}<4.5 בתא {c.coordinate} (טקסט {fg} על {bg})")
                    except ValueError:
                        pass
        if small:
            issues.append(f"[{ws.title}] {small} תאים עם גופן קטן מ-{MIN_PT}pt")
        for col, dim in ws.column_dimensions.items():
            if dim.width and dim.width < 4 and not dim.hidden:
                issues.append(f"[{ws.title}] עמודה {col} צרה מדי ({dim.width})")
        if ws.max_row > 1 and not any(c.font.b for c in ws[1] if c.value is not None):
            issues.append(f"[{ws.title}] שורה 1 לא מובלטת (bold) ככותרת")
    return issues


def check_docx(src: Path):
    import docx
    d = docx.Document(src)
    issues = []
    small = sum(1 for p in d.paragraphs for r in p.runs if r.font.size and r.font.size.pt < MIN_PT)
    if small:
        issues.append(f"{small} קטעים עם גופן קטן מ-{MIN_PT}pt")
    for i, t in enumerate(d.tables, 1):
        tblPr = t._tbl.tblPr
        if tblPr is not None and tblPr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}bidiVisual") is None:
            issues.append(f"טבלה {i} לא מוגדרת RTL (bidiVisual)")
    if not any(p.style.name.startswith("Heading") for p in d.paragraphs):
        issues.append("אין כותרות מובנות (Heading) — מקשה ניווט וקורא מסך")
    return issues


def check_pdf(pdf: Path):
    doc = pymupdf.open(pdf)
    issues = []
    for i, page in enumerate(doc, 1):
        text = page.get_text().strip()
        if len(text) < 20 and not page.get_images():
            issues.append(f"עמוד {i} כמעט ריק")
        r = page.rect
        for b in page.get_text("blocks"):
            if b[2] > r.x1 + 1 or b[0] < r.x0 - 1 or b[3] > r.y1 + 1:
                issues.append(f"עמוד {i}: תוכן חורג מגבולות העמוד")
                break
        for blk in page.get_text("dict")["blocks"]:
            for ln in blk.get("lines", []):
                for sp in ln["spans"]:
                    if sp["text"].strip() and sp["size"] < 7:
                        issues.append(f"עמוד {i}: גופן {sp['size']:.1f}pt קטן מדי")
                        break
    return sorted(set(issues), key=issues.index)


def check(src: Path, out: Path):
    ext = src.suffix.lower()
    issues = []
    if ext in (".xlsx", ".xlsm"):
        issues += check_xlsx(src)
    elif ext == ".docx":
        issues += check_docx(src)
    issues += check_pdf(to_pdf(src, out))
    print("✅ אין ממצאים" if not issues else "⚠️ ממצאים:\n- " + "\n- ".join(issues))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["render", "check", "all", "axe", "html2pdf"])
    ap.add_argument("file")
    ap.add_argument("--out")
    ap.add_argument("--zoom", type=float, default=1.5)
    a = ap.parse_args()
    src = Path(a.file).resolve()
    if a.cmd in ("axe", "html2pdf"):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page()
            pg.set_content(src.read_text(encoding='utf-8'))
            if a.cmd == "axe":
                from axe_playwright_python.sync_playwright import Axe
                r = Axe().run(pg)
                print(f"הפרות: {r.violations_count}")
                for v in r.response["violations"]:
                    print(f"- [{v['impact']}] {v['id']}: {v['help']} ({len(v['nodes'])} אלמנטים)")
            else:
                dst = Path(a.out) if a.out else src.with_suffix(".pdf")
                pg.pdf(path=str(dst), format="A4", print_background=True)
                print(dst)
            b.close()
        return
    out = Path(a.out) if a.out else Path(tempfile.gettempdir()) / f"preview_{src.stem}"
    out.mkdir(parents=True, exist_ok=True)
    if a.cmd in ("render", "all"):
        render(src, out, a.zoom)
    if a.cmd in ("check", "all"):
        check(src, out)


if __name__ == "__main__":
    sys.exit(main())
