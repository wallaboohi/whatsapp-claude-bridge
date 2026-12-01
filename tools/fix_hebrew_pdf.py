# -*- coding: utf-8 -*-
"""המרת markdown של המחקר ל-PDF בעברית קריאה.
אחסון הפיזי של הטקסט הוא בסדר הפוך (מימין לשמאל visually) כך שכל צופה
מציג עברית נכונה ללא תלות בתמיכת ה-RTL של מנוע ה-PDF.
"""
import re
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_RIGHT, TA_CENTER
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

SRC = r"<<YB_HOME_FWD>>/whatsapp-mcp/reports/מסמך מסקנות מחקר - פס פרוק מכני לפגזי טנק.md"
OUT = r"<<YB_HOME_FWD>>/whatsapp-mcp/outbox/מחקר עבור פיני.pdf"

pdfmetrics.registerFont(TTFont("Arial", r"C:\Windows\Fonts\arial.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Bold", r"C:\Windows\Fonts\arialbd.ttf"))

ACCENT = colors.HexColor("#1a5276")
ROW_ALT = colors.HexColor("#eef3f8")


def strip_inline(text):
    """המרת סימוני inline של markdown לטקסט גלוי רגיל (ללא תגיות, כדי שניתן יהיה להפוך בבטחה)."""
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)    # קישור -> רק הטקסט הגלוי
    text = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)          # **bold** -> טקסט
    text = re.sub(r'\*([^*]+)\*', r'\1', text)              # *italic* -> טקסט
    text = text.replace('<', '').replace('>', '')             # הסרת סוגריים זוויתיים (תחליף בכתובת)
    text = text.replace('&', ' and ')                         # סימן '&' למילה באנגלית
    return text


def rev(text):
    """היפוך מחרוזת להצגה פיזית מימין לשמאל בעברית."""
    return text[::-1]


def block_style(size=11, bold=False, space_after=6):
    return ParagraphStyle(
        name="block",
        fontName="Arial-Bold" if bold else "Arial",
        fontSize=size,
        leading=size * 1.55,
        alignment=TA_RIGHT,
        spaceAfter=space_after,
        textColor=colors.HexColor("#1a1a1a"),
    )


def cell_style(size=9, bold=False):
    return ParagraphStyle(
        name="cell",
        fontName="Arial-Bold" if bold else "Arial",
        fontSize=size,
        leading=size * 1.4,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#1a1a1a"),
    )


def build_flowables(text):
    flowables = []
    for raw in text.split("\n"):
        line = raw.rstrip()
        if not line.strip():
            flowables.append(Spacer(1, 5))
            continue
        if re.match(r'^[-—_]{3,}\s*$', line):
            flowables.append(HRFlowable(width="100%", thickness=0.8,
                                        color=ACCENT, spaceBefore=6, spaceAfter=8))
            continue
        m = re.match(r'^#\s(.+)$', line)
        if m:
            flowables.append(Paragraph(rev(strip_inline(m.group(1))), block_style(20, True, space_after=12)))
            continue
        m = re.match(r'^##\s(.+)$', line)
        if m:
            flowables.append(Paragraph(rev(strip_inline(m.group(1))), block_style(15, True, space_after=10)))
            continue
        m = re.match(r'^###\s(.+)$', line)
        if m:
            flowables.append(Paragraph(rev(strip_inline(m.group(1))), block_style(12, True, space_after=8)))
            continue
        if line.strip().startswith("|"):
            continue  # טבלאות מטופלות בנפרד למטה (נאסף בלולאה נפרדת)
        flowables.append(Paragraph(rev(strip_inline(line)), block_style(11)))
    return flowables


def build_tables(text):
    """הוצאת טבלאות מהטקסט והחזרתן כ־flowables נפרדים (כדי לשמור על סדר המסמך,
    נבצע מעבר אחד שמשלב פסקאות וטבלאות במקומן)."""
    flowables = []
    lines = text.split("\n")
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i].rstrip()
        if not line.strip():
            flowables.append(Spacer(1, 5)); i += 1; continue
        if re.match(r'^[-—_]{3,}\s*$', line):
            flowables.append(HRFlowable(width="100%", thickness=0.8, color=ACCENT, spaceBefore=6, spaceAfter=8))
            i += 1; continue
        m = re.match(r'^#\s(.+)$', line)
        if m:
            flowables.append(Paragraph(rev(strip_inline(m.group(1))), block_style(20, True, space_after=12)))
            i += 1; continue
        m = re.match(r'^##\s(.+)$', line)
        if m:
            flowables.append(Paragraph(rev(strip_inline(m.group(1))), block_style(15, True, space_after=10)))
            i += 1; continue
        m = re.match(r'^###\s(.+)$', line)
        if m:
            flowables.append(Paragraph(rev(strip_inline(m.group(1))), block_style(12, True, space_after=8)))
            i += 1; continue
        if line.strip().startswith("|"):
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if all(re.match(r'^[\s:\-]*$', c) for c in cells):
                    i += 1; continue
                rows.append([Paragraph(rev(strip_inline(c)), cell_style()) for c in cells])
                i += 1
            if rows:
                tbl = Table(rows, repeatRows=1)
                tbl.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Arial-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#9fb3c8")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, ROW_ALT]),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]))
                flowables.append(tbl)
                flowables.append(Spacer(1, 8))
            continue
        flowables.append(Paragraph(rev(strip_inline(line)), block_style(11)))
        i += 1
    return flowables


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Arial", 8)
    canvas.setFillColor(colors.HexColor("#666666"))
    canvas.drawCentredString(A4[0] / 2.0, 12 * mm, str(doc.page))
    canvas.restoreState()


def main():
    with open(SRC, "r", encoding="utf-8") as f:
        text = f.read()
    flowables = build_tables(text)
    doc = SimpleDocTemplate(OUT, pagesize=A4,
                            leftMargin=16 * mm, rightMargin=16 * mm,
                            topMargin=16 * mm, bottomMargin=18 * mm,
                            title=u"מסמך מסקנות מחקר — פס פרוק מכני לפגזי טנק",
                            author=u"מערכת הגשר של יקיר")
    doc.build(flowables, onFirstPage=footer, onLaterPages=footer)
    print("נוצר:", OUT)


if __name__ == "__main__":
    main()
