import csv, json, re
from pathlib import Path
import pymupdf

pdf_path = Path(r"<<YB_HOME_BS1>>\whatsapp-mcp\research\eod-course\downloads\TEP_09.30.01_2022_Ed2_EOD_Competency_Standards.pdf")
out_csv = Path(r"<<YB_HOME_BS1>>\whatsapp-mcp\research\eod-course\notes\annex-b-matrix.csv")
out_md = Path(r"<<YB_HOME_BS1>>\whatsapp-mcp\research\eod-course\notes\annex-b-matrix.md")
out_json = Path(r"<<YB_HOME_BS1>>\whatsapp-mcp\research\eod-course\notes\annex-b-matrix.json")
out_raw = Path(r"<<YB_HOME_BS1>>\whatsapp-mcp\research\eod-course\notes\annex-b-raw.txt")

COLUMNS = ["competence_number","competency_category","competency_cluster","competency_root","competency_title","competency_description","level","training_hours","test_type","source_page"]

def clean(s):
    if s is None: return ""
    s = str(s).replace("\r"," ").replace("\n"," ")
    s = re.sub(r"\s+", " ", s).strip()
    return s

doc = pymupdf.open(pdf_path)
# extract raw text pages 13-140 (1-based)
raw_pages = []
for pno in range(12, 140):
    t = doc[pno].get_text("text")
    raw_pages.append(f"=== PAGE {pno+1} ===\n{t}")
out_raw.write_text("\n\n".join(raw_pages), encoding="utf-8")

# Parse by competence number pattern. Numbers look like 1.2.138.1 or 13.323.964.4
# We split the full text into blocks starting at a competence number.
full = "\n".join(raw_pages)
# remove page headers/footers common lines
lines = []
for ln in full.splitlines():
    s = ln.strip()
    if not s: 
        lines.append("")
        continue
    if s.startswith("=== PAGE "):
        lines.append(s)
        continue
    if re.match(r"^T&EP 09\.30/01/2022$", s): continue
    if re.match(r"^Second Edition$", s): continue
    if re.match(r"^22 February 2022$", s): continue
    if re.match(r"^\d{1,3}$", s):  # page number alone
        # but could be level or hours; page numbers in this range appear as footer - risky. keep for now
        lines.append(s)
        continue
    lines.append(s)

text = "\n".join(lines)
# Split into records by competence number at start of line
rec_re = re.compile(r"(?m)^(\d+\.\d+\.\d+\.\d+)\s*$")
matches = list(rec_re.finditer(text))
rows = []
for i, m in enumerate(matches):
    num = m.group(1)
    start = m.end()
    end = matches[i+1].start() if i+1 < len(matches) else len(text)
    block = text[start:end].strip()
    # find source page
    page_m = None
    for pm in re.finditer(r"=== PAGE (\d+) ===", text[:m.start()]):
        page_m = pm.group(1)
    # block lines
    bl = [x.strip() for x in block.splitlines() if x.strip() and not x.startswith("=== PAGE ")]
    # Heuristic parse: last tokens often include level, hours / test type
    # Find level (1,2,3,3+) and training/test near end
    level = ""
    hours = ""
    test = ""
    # search from end for pattern like "3+" or "1"/"2"/"3" and "1 / Timed Written Exam"
    joined = " | ".join(bl)
    # find training/test pattern
    tt = re.search(r"(\d+(?:\.\d+)?)\s*/\s*(Timed Written Exam|Visual/Oral|Focused skill test|Assessed live task|Focused Skill Test|Assessed Live Task|Timed written exam)", joined, re.I)
    if tt:
        hours = tt.group(1)
        test = tt.group(2)
    # level: the competence number ends with .1/.2/.3/.4 usually maps to level 1/2/3/3+
    suffix = num.split(".")[-1]
    level_map = {"1":"1","2":"2","3":"3","4":"3+"}
    level = level_map.get(suffix, "")
    # remove the training/test fragment from bl for description parsing
    # crude: build fields by trying to identify known category names
    cats = ["Theory & Knowledge","Equipment Skills","Practical EOD Skills","Management & Leadership","Deployment & Post Task","Reporting & Data","Storage & Transport","Advanced Explosive Theory 3+","Bulk Demolitions 3+","Aerial Bombs 3+","Guided Weapons 3+","Chemical Ordnance (Basic) 3+","AFV Clearance 3+"]
    cat = ""
    cat_idx = None
    for ci, c in enumerate(bl):
        for cn in cats:
            if c == cn or cn.lower() in c.lower():
                cat = cn; cat_idx = ci; break
        if cat_idx is not None: break
    # remaining after cat
    rest = bl[cat_idx+1:] if cat_idx is not None else bl[:]
    # remove training/test and trailing level/page-noise
    cleaned_rest = []
    for x in rest:
        if re.match(r"^\d{1,3}$", x) and x != level:
            # could be page number or hours; skip if looks like isolated page number
            continue
        if tt and x in tt.group(0):
            continue
        cleaned_rest.append(x)
    # remove training/test string if appears as its own pieces
    rest_join = " ".join(cleaned_rest)
    if tt:
        rest_join = rest_join.replace(tt.group(0), " ")
    rest_join = re.sub(r"\s+", " ", rest_join).strip()
    # Heuristic split: cluster, root, title, description - hard from linearized text.
    # We'll store best-effort: put first 1-3 short tokens as cluster/root/title, rest as description.
    parts = [p.strip() for p in re.split(r"\s{2,}", " ".join(cleaned_rest)) if p.strip()]
    cluster = parts[0] if len(parts)>0 else ""
    root = parts[1] if len(parts)>1 else ""
    title = parts[2] if len(parts)>2 else ""
    desc = " ".join(parts[3:]) if len(parts)>3 else rest_join
    # better: if few parts, just put everything in description
    if len(parts) <= 3:
        cluster, root, title, desc = "", "", "", rest_join
    rows.append({
        "competence_number": num,
        "competency_category": cat,
        "competency_cluster": clean(cluster),
        "competency_root": clean(root),
        "competency_title": clean(title),
        "competency_description": clean(desc),
        "level": level,
        "training_hours": hours,
        "test_type": test,
        "source_page": page_m or "",
    })

with out_csv.open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=COLUMNS)
    w.writeheader()
    for r in rows: w.writerow(r)
with out_json.open("w", encoding="utf-8") as f:
    json.dump(rows, f, ensure_ascii=False, indent=2)

from collections import Counter
by_level = Counter(r["level"] for r in rows)
by_cat = Counter(r["competency_category"] for r in rows)
by_test = Counter(r["test_type"] for r in rows)
total_hours = 0.0
for r in rows:
    try: total_hours += float(r["training_hours"])
    except: pass

lines = []
lines.append("# נספח B - מטריצת כשירויות (חילוץ טקסטואלי מ-T&EP 09.30/01/2022 Ed.2)")
lines.append("")
lines.append(f"- מקור: `research/eod-course/downloads/TEP_09.30.01_2022_Ed2_EOD_Competency_Standards.pdf`")
lines.append(f"- טווח חילוץ: עמודים 13-140")
lines.append(f"- שורות כשירות שזוהו: {len(rows)}")
lines.append(f"- סה""כ שעות הדרכה מוצעות (סכום שדה, best-effort): {total_hours:g}")
lines.append(f"- קובץ גולמי לבדיקה: `notes/annex-b-raw.txt`")
lines.append("")
lines.append("## התפלגות לפי רמה")
for k,v in sorted(by_level.items()):
    lines.append(f"- רמה {k}: {v}")
lines.append("")
lines.append("## התפלגות לפי קטגוריה")
for k,v in by_cat.most_common():
    lines.append(f"- {k}: {v}")
lines.append("")
lines.append("## התפלגות לפי סוג מבחן מוצע")
for k,v in by_test.most_common():
    lines.append(f"- {k}: {v}")
lines.append("")
lines.append("## מגבלות חילוץ")
lines.append("- החילוץ מבוסס טקסט ליניארי של PDF (לא טבלאות), כי `find_tables()` גרם לקריסה בגרסת PyMuPDF שבסביבה.")
lines.append("- השדות cluster/root/title/description פוצלו היוריסטית ועשויים להיות לא מדויקים; `competence_number`, `level`, `hours`, `test_type`, `source_page` אמינים יותר.")
lines.append("- חובה אימות מול ה-PDF המקורי לפני הפיכת מטריצה זו לבסיס מחייב לקורס/מבחן.")
out_md.write_text("\n".join(lines), encoding="utf-8")
print(f"rows={len(rows)} hours={total_hours}")
