#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import csv, json, re
from pathlib import Path
from collections import Counter

raw_path = Path(r"<<YB_HOME_BS1>>\whatsapp-mcp\research\eod-course\notes\annex-b-raw.txt")
out_csv = Path(r"<<YB_HOME_BS1>>\whatsapp-mcp\research\eod-course\notes\annex-b-matrix-clean.csv")
out_json = Path(r"<<YB_HOME_BS1>>\whatsapp-mcp\research\eod-course\notes\annex-b-matrix-clean.json")
out_md = Path(r"<<YB_HOME_BS1>>\whatsapp-mcp\research\eod-course\notes\annex-b-matrix-clean.md")

text = raw_path.read_text(encoding="utf-8")
lines_all = []
for ln in text.splitlines():
    s = ln.rstrip()
    if s.startswith("=== PAGE "):
        lines_all.append("__PAGE__" + s)
        continue
    if s.strip() in ("T&EP 09.30/01/2022", "Second Edition", "22 February 2022"):
        continue
    lines_all.append(s)

rec_re = re.compile(r"^(\d+\.\d+\.\d+\.\d+)$")
matches = []
for i, s in enumerate(lines_all):
    if rec_re.match(s.strip()):
        matches.append((i, s.strip()))

CATS = [
    "Theory & Knowledge",
    "Equipment Skills",
    "Practical EOD Skills",
    "Management & Leadership",
    "Deployment & Post Task",
    "Reporting & Data",
    "Storage & Transport",
    "Advanced Explosive Theory 3+",
    "Bulk Demolitions 3+",
    "Aerial Bombs 3+",
    "Guided Weapons 3+",
    "Chemical Ordnance (Basic) 3+",
    "AFV Clearance 3+",
]

def normalize_cat(s):
    return " ".join(s.split())

rows = []
for mi, (idx, num) in enumerate(matches):
    end = matches[mi + 1][0] if mi + 1 < len(matches) else len(lines_all)
    block = lines_all[idx + 1:end]
    block = [b for b in block if not b.startswith("__PAGE__")]
    tail_i = None
    for j in range(len(block) - 1, -1, -1):
        if re.match(r"^\d+(?:\.\d+)?\s*/\s*(Timed Written Exam|Visual/Oral|Focused skill test|Assessed live task|Focused Skill Test|Assessed Live Task|Timed written exam)\s*$", block[j].strip(), re.I):
            tail_i = j
            break
    hours = ""
    test = ""
    level = num.split(".")[-1]
    level = {"1": "1", "2": "2", "3": "3", "4": "3+"}.get(level, level)
    if tail_i is not None:
        mtt = re.match(r"^(\d+(?:\.\d+)?)\s*/\s*(.+)$", block[tail_i].strip(), re.I)
        if mtt:
            hours = mtt.group(1)
            test = mtt.group(2).strip()
        if tail_i - 1 >= 0 and block[tail_i - 1].strip() in ("1", "2", "3"):
            level = block[tail_i - 1].strip()
        main = block[: max(0, tail_i - 1)]
    else:
        main = block[:]
    main_stripped = [x.strip() for x in main if x.strip() != ""]
    cat = ""
    cat_pos = None
    for ci, line in enumerate(main_stripped):
        for c in CATS:
            if normalize_cat(line) == c:
                cat = c
                cat_pos = ci
                break
        if cat:
            break
    after = main_stripped[cat_pos + 1:] if cat_pos is not None else main_stripped[:]
    cluster = root = title = desc = ""
    if len(after) >= 4:
        cluster = after[0]
        root = after[1] if len(after) > 1 else ""
        title = after[2] if len(after) > 2 else ""
        desc = " ".join(after[3:])
    elif len(after) == 3:
        cluster, root, title = after[0], after[1], after[2]
    elif len(after) == 2:
        cluster, root = after[0], after[1]
    elif len(after) == 1:
        cluster = after[0]
    rows.append({
        "competence_number": num,
        "competency_category": cat,
        "competency_cluster": " ".join(cluster.split()),
        "competency_root": " ".join(root.split()),
        "competency_title": " ".join(title.split()),
        "competency_description": " ".join(desc.split()),
        "level": level,
        "training_hours": hours,
        "test_type": test,
        "source_page": "",
    })

with out_csv.open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["competence_number", "competency_category", "competency_cluster", "competency_root", "competency_title", "competency_description", "level", "training_hours", "test_type", "source_page"])
    w.writeheader()
    for r in rows:
        w.writerow(r)

with out_json.open("w", encoding="utf-8") as f:
    json.dump(rows, f, ensure_ascii=False, indent=2)

by_level = Counter(r["level"] for r in rows)
by_cat = Counter(r["competency_category"] for r in rows)
total_hours = 0.0
for r in rows:
    try:
        total_hours += float(r["training_hours"])
    except Exception:
        pass

md = []
md.append("# נספח B - מטריצה נקייה (עבודה) מתוך T&EP 09.30/01/2022 Ed.2")
md.append("")
md.append("- מקור: `research/eod-course/downloads/TEP_09.30.01_2022_Ed2_EOD_Competency_Standards.pdf` (עמודים 13–140)")
md.append("- קובץ גולמי: `notes/annex-b-raw.txt`")
md.append("- קבצים: `notes/annex-b-matrix-clean.csv`, `notes/annex-b-matrix-clean.json`")
md.append(f"- סה\"כ רשומות (נבדק): {len(rows)}")
md.append(f"- סה\"כ שעות מוצעות (סכום שדות): {total_hours:g}")
md.append("")
md.append("## חלוקה לפי רמה")
for k in sorted(by_level.keys()):
    md.append(f"- רמה {k}: {by_level[k]}")
md.append("")
md.append("## חלוקה לפי קטגוריה")
for k, v in by_cat.most_common():
    md.append(f"- {k or '(ריק)'}: {v}")
md.append("")
md.append("## הערת איכות (חשוב)")
md.append("- הפיצול העמודתי cluster/root/title/description הוא best-effort (הנחה: אחרי הקטגוריה 3 שורות ואז תיאור). צריך QA מול ה-PDF לרשומות קריטיות.")
md.append("- השדות האמינים יותר: competence_number, competency_category, level, training_hours, test_type. שדות cluster/root/title/description — לא להשתמש בהם כמסמך מחייב בלי בדיקה.")
out_md.write_text("\n".join(md), encoding="utf-8")
print("rows=", len(rows), "hours=", total_hours)
