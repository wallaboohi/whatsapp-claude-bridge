"""ארגז הכלים של הגשר (יקיר 24.11.2026) — רישום, חיפוש ובדיקה של כלים חיצוניים (ספריות ותוכנות).
הרצה: python -X utf8 tools/toolbox.py <פקודה>
  list [--status installed|proposed] [--all]  : הכלים הידניים (עברית + מה הם נותנים); --all מוסיף את כל מה שנסרק מהקוד
  search <מילים>                       : חיפוש בעברית או באנגלית (שם, תיאור, תועלת, מילות מפתח)
  check                                : בודק בפועל במחשב הזה מה מותקן (לא מסתמך על הרשום)
  add <id> <he> <why> [--kind py|exe|data] [--probe <module|exe>] [--install <cmd>] [--kw <words>]
                                       : מוסיף כלי חדש לרישום (status=proposed; הורדה רק באישור יקיר)
איך מוסיפים כלי: (1) add, (2) באישור יקיר מתקינים לפי install, (3) check, (4) מעדכנים status=installed ב-toolbox.json,
(5) אם יש סקריפט עטיפה ב-tools/ — שורת הפעלה ב-agent/context_index.py (CAPS). הרישום נכנס אוטומטית לתוכן העניינים (tools.md).
"""
import argparse
import importlib.util
import json
import shutil
import sys
from pathlib import Path

REG = Path(__file__).with_name("toolbox.json")


def load():
    return json.loads(REG.read_text(encoding="utf-8"))


def _pythons():
    """כל מפרשי הפייתון של המשתמש במחשב (הכלי רץ לפעמים בסביבת uv בלי חבילות המשתמש; יקיר 25.11)."""
    import glob
    import os
    pats = ["C:/Program Files/Python*/python.exe"]
    for v in ("LOCALAPPDATA",):
        b = os.environ.get(v, "").replace("\\", "/")
        if b:
            pats += [b + "/Programs/Python/*/python.exe", b + "/Python/*/python.exe"]
    out = []
    for pt in pats:
        out += sorted(glob.glob(pt))
    return out


def _py_present(mod):
    try:
        if importlib.util.find_spec(mod) is not None:
            return True
    except Exception:
        pass
    import glob
    import os
    b = os.environ.get("LOCALAPPDATA", "").replace("\\", "/")
    if b and glob.glob(b + "/Packages/PythonSoftwareFoundation.Python.*/LocalCache/local-packages/Python*/site-packages/" + mod):
        return True  # פייתון מחנות מיקרוסופט (pip --user)
    import subprocess
    code = "import importlib.util,sys;sys.exit(0 if importlib.util.find_spec(%r) else 1)" % mod
    for exe in _pythons():
        try:
            if subprocess.run([exe, "-X", "utf8", "-c", code], capture_output=True, timeout=60).returncode == 0:
                return True
        except Exception:
            continue
    return False


def present(t):
    p = t.get("probe")
    if not p:
        return None
    if t.get("kind") == "py":
        if (REG.parent / (p + ".py")).is_file():  # סקריפט עטיפה מקומי ב-tools/ (יקיר 26.11)
            return True
        return _py_present(p)
    if shutil.which(p) or Path(p).exists():  # probe can be a full path (node tools, 27.11)
        return True
    return any(Path(x).exists() for x in t.get("paths", []))


def status_he(t):
    return "מותקן" if t["status"] == "installed" else "מוצע - לא מותקן"


def line(t):
    st = status_he(t)
    icon = "✅" if t["status"] == "installed" else "💡"
    s = f"{icon} [{st}] {t['id']} — {t['he']}"
    if t.get("why") and t["why"] != t["he"]:
        s += f" · {t['why']}"
    if t.get("use"):
        s += f" · הפעלה: {t['use']}"
    if t["status"] != "installed":
        s += " · מצב: לא מותקן במחשב; לא מציגים כיכולת קיימת"
        if t.get("install"):
            s += f" · התקנה אפשרית רק באישור יקיר: {t['install']}"
    return s


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["list", "search", "check", "add"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--status")
    ap.add_argument("--kind", default="py")
    ap.add_argument("--probe")
    ap.add_argument("--install")
    ap.add_argument("--kw", default="")
    ap.add_argument("--all", action="store_true", help="list: גם הרשומות שנסרקו אוטומטית מהקוד")
    a = ap.parse_args()
    d = load()
    T = d["tools"]
    if a.cmd == "list":
        # יקיר 01.12.2026: 129 רשומות שנסרקו מהקוד לא מוצפות כברירת מחדל; הן נשארות ניתנות לחיפוש ולהצגה (--all).
        scanned = [t for t in T if t.get("auto")]
        base = [t for t in T if not t.get("auto")] + (scanned if (a.all or a.status) else [])
        shown = [t for t in base if not a.status or t["status"] == a.status]
        for t in shown:
            print(line(t))
        if not shown:
            print("לא נמצאו כלים.")
        inst = sum(1 for t in shown if t["status"] == "installed")
        prop = len(shown) - inst
        print(f"--- סה\"כ: {len(shown)} (מותקנים: {inst}, מוצעים/לא מותקנים: {prop})")
        if scanned and not a.all and not a.status:
            print(f"--- נסרקו אוטומטית מהקוד: {len(scanned)} כלים (לפירוט: list --all; לחיפוש: search <מילים>)")
    elif a.cmd == "search":
        qs = [w.lower() for w in a.args]
        hits = []
        for t in T:
            blob = " ".join(str(t.get(k, "")) for k in ("id", "he", "why", "kw", "use")).lower()
            if all(q in blob for q in qs):
                hits.append(t)
                print(line(t))
        if not hits:
            print("לא נמצא כלי תואם בארגז הכלים. אם הכלי חסר — אפשר להציע ליקיר להוסיף/להוריד (רק באישורו).")
        elif any(t["status"] != "installed" for t in hits):
            print("הערה: כלי 💡 [מוצע - לא מותקן] אינו יכולת קיימת; אפשר להציע ליקיר התקנה, ורק באישורו.")
    elif a.cmd == "check":
        for t in T:
            r = present(t)
            if r is None:
                continue
            actual = "מותקן בפועל" if r else "חסר בפועל"
            rec = status_he(t)
            flag = "" if r == (t["status"] == "installed") else "  ⚠️ הרישום לא תואם את המצב בפועל"
            print(f"{t['id']}: {actual} (רשום: {rec}){flag}")
    elif a.cmd == "add":
        i, he, why = (a.args + ["", "", ""])[:3]
        if not (i and he and why) or any(t["id"] == i for t in T):
            sys.exit("שימוש: add <id חדש> <עברית> <תועלת>")
        T.append({"id": i, "he": he, "kind": a.kind, "probe": a.probe or i, "status": "proposed",
                  "install": a.install or "", "why": why, "kw": a.kw})
        REG.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        print("נוסף (proposed). הורדה רק באישור יקיר.")


if __name__ == "__main__":
    main()
