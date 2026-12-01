"""איחוד ארגז הכלים (יקיר 27.11.2026): סורק את כל מקומות הכלים של הגשר ורושם אותם ב-tools/toolbox.json (רישום אחד).
מקומות: tools/*.py · tools/box/<ספק>/<כלי>/tool.json (כולל shared). הקבצים נשארים במקומם (הטוען של הגשר, save_tool,
קורא מהם); הרישום מאוחד. הרצה: python -X utf8 tools/toolbox_sync.py [--dry]. אידמפוטנטי: רק רשומות עם auto=true נכתבות מחדש.

כלל אחד רשומה אחת לכל קובץ (יקיר 01.12.2026, "תקן את עניין 2 הרשומות ודאג בקוד שזה יפסיק"):
  - קובץ שכבר רשום (רשומה ידנית או רשומה של שמוליק) לא נסרק שוב — אין יותר script:x לצד x;
  - התיאור בעברית: שורת הכותרת של הקובץ, ואם היא באנגלית — השם והתיאור מ-HE שב-build_file_index.py;
  - קובץ בלי תיאור בעברית מודפס בסוף הריצה כדי שיתווסף ל-HE (לא נכתב תיאור באנגלית ליקיר).
"""
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REG = ROOT / "tools" / "toolbox.json"
SKIP = {"toolbox.py", "toolbox_sync.py"}
SKIP_DIRS = {".pytest_cache", "__pycache__", "node_modules", ".git", "venv", ".venv"}
HEB = re.compile(r"[\u05d0-\u05ea]")


def first_line(text):
    for ln in (text or "").strip().splitlines():
        if ln.strip():
            return ln.strip()[:160]
    return ""


def file_of(t):
    """היכן הקובץ שהרשומה מצביעה עליו, ביחס לשורש (tools/x.py), או '' (למשל מודול פייתון של ספרייה)."""
    use = str(t.get("use") or "")
    m = re.search(r"(tools/[\w\-/]+\.py)(?![.\w-])", use)
    if m:
        return m.group(1)
    for p in (t.get("paths") or []):
        p = str(p).replace("\\", "/")
        i = p.find("tools/")
        if i >= 0 and p.endswith(".py"):
            return p[i:]
    probe = str(t.get("probe") or "")
    if probe and (ROOT / "tools" / (probe + ".py")).is_file():
        return "tools/" + probe + ".py"
    return ""


def registered_files(tools):
    """הקבצים שכבר יש להם רשומה — הסריקה לא מוסיפה להם רשומה שנייה."""
    return {f for f in (file_of(t) for t in tools) if f}


def hebrew_label(rel, text=""):
    """(שם, מה זה) בעברית: שורת הכותרת של הקובץ, ואם היא באנגלית — מתוך HE של תוכן העניינים (מקור אחד לשמות בעברית).
    אין תרגום: מחזיר ('', '') והקורא מדפיס את הקובץ כחסר תיאור."""
    text = first_line(text)
    if HEB.search(text):
        return text, ""
    try:
        sys.path.insert(0, str(ROOT / "tools"))
        from build_file_index import HE  # noqa: E402  (מקור השמות בעברית של כל קובצי הגשר)
    except Exception:
        return "", ""
    pair = HE.get(rel) or HE.get(rel.replace("\\", "/"))
    if pair:
        return pair[0], pair[1]
    return "", ""


def scan(manual):
    """רשומות אוטומטיות לקובצי כלים שעדיין אין להם רשומה. manual = הרשומות הידניות (הן קובעות)."""
    taken = registered_files(manual)
    out, untranslated = [], []
    for p in sorted((ROOT / "tools").glob("*.py")):
        if p.name in SKIP or p.name.startswith("_"):
            continue
        rel = "tools/" + p.name
        if rel in taken:
            continue  # כבר רשום (ידני או של שמוליק): רשומה אחת לכל קובץ
        try:
            doc = ast.get_docstring(ast.parse(p.read_text(encoding="utf-8")))
        except Exception:
            doc = ""
        he, why = hebrew_label(rel, doc)
        if not he:
            untranslated.append(rel)
            he, why = p.stem, ""
        out.append({"id": "script:" + p.stem, "he": he, "kind": "bridge", "probe": p.name, "paths": [str(p).replace("\\", "/")],
                    "status": "installed", "use": rel, "why": why or he, "kw": p.stem.replace("_", " ") + (" " + he if he != p.stem else ""),
                    "auto": True})
    for tj in sorted((ROOT / "tools" / "box").glob("*/*/tool.json")):
        if any(x in SKIP_DIRS for x in tj.parts) or tj.parent.name.startswith("tmp_"):
            continue
        try:
            m = json.loads(tj.read_text(encoding="utf-8"))
        except Exception:
            continue
        prov, name = tj.parent.parent.name, tj.parent.name
        rel = f"tools/box/{prov}/{name}/main.py"
        desc = m.get("description", "") or name
        he, why = hebrew_label(rel, desc)
        if not he:
            untranslated.append(rel)
            he, why = name, ""
        out.append({"id": f"provider:{prov}/{name}", "he": he, "kind": "bridge", "probe": name,
                    "paths": [str(tj.parent / "main.py").replace("\\", "/")], "status": "installed",
                    "use": f"tools/box/{prov}/{name}/main.py", "why": why or he, "kw": f"{prov} {name} {he}", "auto": True})
    return out, untranslated


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    d = json.loads(REG.read_text(encoding="utf-8"))
    # רשומות של שמוליק נשארות: הן רשומות-קובץ תקפות, ומחיקתן הייתה סוגרת מחדש פערי תיעוד ומחזירה את אותו קובץ פעמיים (01.12.2026)
    keep = [t for t in d["tools"] if not t.get("auto") or t.get("auto") == "shmulik"]
    new, untranslated = scan(keep)
    d["tools"] = keep + new
    print(f"ידני: {len(keep)} · נסרקו אוטומטית: {len(new)} (סקריפטים: {sum(1 for t in new if t['id'].startswith('script:'))})")
    if untranslated:
        print("בלי תיאור בעברית (להוסיף ל-HE ב-tools/build_file_index.py): " + ", ".join(untranslated))
    if "--dry" not in sys.argv:
        REG.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        print("נכתב ל-toolbox.json")


if __name__ == "__main__":
    main()
