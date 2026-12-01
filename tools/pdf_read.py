# /// script
# dependencies = ["pymupdf"]
# ///
"""כלי הגשר לקריאת PDF (יקיר 24.11.2026) — לכל בינה, בלי תלות בבינה מסוימת.

הרצה (נבדק בנייח): python -X utf8 <<YB_HOME_FWD>>/whatsapp-mcp/tools/pdf_read.py <פקודה> <pdf> [אפשרויות]   (נדרש: pip install --user pymupdf; בלי -I כי הספרייה במשתמש)
  info  <pdf>                         : מספר עמודים, גודל, מטא-דאטה, כמה תמונות/טקסט בכל עמוד (עמוד בלי טקסט = סרוק)
  text  <pdf> [--pages 1-3]           : טקסט העמודים (PDF עם שכבת טקסט בלבד; סרוק -> render + ocr)
  render <pdf> --pages 2 --out <dir>  : שומר עמודים כ-PNG (--zoom 1.5) כדי לראות אותם בעין או ב-OCR
  images <pdf> --out <dir>            : מחלץ את התמונות המוטמעות כפי שהן (בלי שינוי איכות)
  ocr   <pdf> --pages 1               : render + tools/ocr.ps1 (בשילוב: עברית בלי Tesseract לא נקראת - ראה AI-KNOWLEDGE)
קובץ מקור לא משתנה. פלט בעברית/אנגלית UTF-8.
"""
import argparse
import sys
from pathlib import Path

try:
    import pymupdf as fitz
except ImportError:
    import fitz


def pages_arg(spec, n):
    if not spec:
        return list(range(n))
    out = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += range(int(a) - 1, int(b or a))
    return [p for p in out if 0 <= p < n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["info", "text", "render", "images", "ocr"])
    ap.add_argument("pdf")
    ap.add_argument("--pages")
    ap.add_argument("--out")
    ap.add_argument("--zoom", type=float, default=1.5)
    a = ap.parse_args()
    doc = fitz.open(a.pdf)
    pgs = pages_arg(a.pages, len(doc))
    if a.cmd == "info":
        print("עמודים:", len(doc), "| מטא:", {k: v for k, v in doc.metadata.items() if v})
        for i in pgs:
            p = doc[i]
            print(f"עמוד {i + 1}: {int(p.rect.width)}x{int(p.rect.height)} | תמונות {len(p.get_images())} | תווים {len(p.get_text().strip())}")
    elif a.cmd == "text":
        for i in pgs:
            print(f"--- עמוד {i + 1} ---")
            print(doc[i].get_text())
    elif a.cmd in ("render", "ocr"):
        out = Path(a.out or "outbox_pdf_render")
        out.mkdir(parents=True, exist_ok=True)
        for i in pgs:
            f = out / f"page_{i + 1:02d}.png"
            doc[i].get_pixmap(matrix=fitz.Matrix(a.zoom, a.zoom)).save(f)
            print(f)
    elif a.cmd == "images":
        out = Path(a.out or "pdf_images")
        out.mkdir(parents=True, exist_ok=True)
        for i in pgs:
            for j, im in enumerate(doc[i].get_images(full=True)):
                d = doc.extract_image(im[0])
                f = out / f"p{i + 1:02d}_{j + 1}.{d['ext']}"
                f.write_bytes(d["image"])
                print(f)


if __name__ == "__main__":
    sys.exit(main())
