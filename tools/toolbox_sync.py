"""איחוד ארגז הכלים (יקיר 27.11.2026): סורק את כל מקומות הכלים של הגשר ורושם אותם ב-tools/toolbox.json (רישום אחד).
מקומות: tools/*.py · agent/providers/<ספק>/tools/<כלי>/tool.json (כולל shared). הקבצים נשארים במקומם (הטוען של הגשר, save_tool,
קורא מהם); הרישום מאוחד. הרצה: python -X utf8 tools/toolbox_sync.py [--dry]. אידמפוטנטי: רק רשומות עם auto=true נכתבות מחדש.
"""
import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REG = ROOT / "tools" / "toolbox.json"
SKIP = {"toolbox.py", "toolbox_sync.py"}


def first_line(text):
    for ln in (text or "").strip().splitlines():
        if ln.strip():
            return ln.strip()[:160]
    return ""


def scan():
    out = []
    for p in sorted((ROOT / "tools").glob("*.py")):
        if p.name in SKIP or p.name.startswith("_"):
            continue
        try:
            doc = ast.get_docstring(ast.parse(p.read_text(encoding="utf-8")))
        except Exception:
            doc = ""
        he = first_line(doc) or p.stem
        out.append({"id": "script:" + p.stem, "he": he, "kind": "bridge", "probe": p.name, "paths": [str(p).replace("\\", "/")],
                    "status": "installed", "use": "tools/" + p.name, "why": he, "kw": p.stem.replace("_", " "), "auto": True})
    for tj in sorted((ROOT / "agent" / "providers").glob("*/tools/*/tool.json")):
        try:
            m = json.loads(tj.read_text(encoding="utf-8"))
        except Exception:
            continue
        prov, name = tj.parent.parent.parent.name, tj.parent.name
        desc = m.get("description", "") or name
        out.append({"id": f"provider:{prov}/{name}", "he": desc, "kind": "bridge", "probe": name,
                    "paths": [str(tj.parent / "main.py").replace("\\", "/")], "status": "installed",
                    "use": f"agent/providers/{prov}/tools/{name}/main.py", "why": desc, "kw": f"{prov} {name}", "auto": True})
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    d = json.loads(REG.read_text(encoding="utf-8"))
    keep = [t for t in d["tools"] if not t.get("auto")]
    new = scan()
    d["tools"] = keep + new
    print(f"ידני: {len(keep)} · נסרקו אוטומטית: {len(new)} (סקריפטים: {sum(1 for t in new if t['id'].startswith('script:'))})")
    if "--dry" not in sys.argv:
        REG.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        print("נכתב ל-toolbox.json")


if __name__ == "__main__":
    main()
