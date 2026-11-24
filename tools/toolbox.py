"""ארגז הכלים של הגשר (יקיר 24.11.2026) — רישום, חיפוש ובדיקה של כלים חיצוניים (ספריות ותוכנות).
הרצה: python -X utf8 tools/toolbox.py <פקודה>
  list [--status installed|proposed]   : כל הכלים (עברית + מה הם נותנים)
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


def present(t):
    p = t.get("probe")
    if not p:
        return None
    if t.get("kind") == "py":
        try:
            return importlib.util.find_spec(p) is not None
        except Exception:
            return False
    if shutil.which(p):
        return True
    return any(Path(x).exists() for x in t.get("paths", []))


def line(t):
    s = f"{'✅' if t['status'] == 'installed' else '💡'} {t['id']} — {t['he']} · {t['why']}"
    if t.get("use"):
        s += f" · הפעלה: {t['use']}"
    if t.get("install") and t["status"] != "installed":
        s += f" · התקנה (באישור יקיר): {t['install']}"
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
    a = ap.parse_args()
    d = load()
    T = d["tools"]
    if a.cmd == "list":
        for t in T:
            if not a.status or t["status"] == a.status:
                print(line(t))
    elif a.cmd == "search":
        qs = [w.lower() for w in a.args]
        for t in T:
            blob = " ".join(str(t.get(k, "")) for k in ("id", "he", "why", "kw", "use")).lower()
            if all(q in blob for q in qs):
                print(line(t))
    elif a.cmd == "check":
        for t in T:
            r = present(t)
            if r is None:
                continue
            flag = "" if r == (t["status"] == "installed") else "  ⚠️ הרישום לא תואם"
            print(f"{t['id']}: {'מותקן' if r else 'חסר'} (רשום: {t['status']}){flag}")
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
