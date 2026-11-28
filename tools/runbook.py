"""ארגז הסקריפטים של הגשר: פעולות קבועות שרצות בקוד, בלי בינה (יקיר 28.11: "במקום שאסביר חמש פעמים ביום ואתן הרשאות כל פעם מחדש, ארגז סקריפטים לשימושים קבועים ופעולות הגשר ללא בינה").
כל פעולה היא שורה ב-agent/home/context/runbooks.json עם שדה exec (מה מורץ בדיוק) ורמה:
  read  קריאה בלבד: מורצת מיד
  act   משנה מצב (למשל לפתוח את הטלפון): מורצת רק עם --approved, שאומר שיקיר אישר את הפעולה הזו בשיחה
נקודת כניסה אחת (כך אפשר לאשר הרשאה פעם אחת לכל הארגז): python tools/pyenv.py run tools/runbook.py <list | show <id> | run <id> [--approved] [-- ארגומנטים נוספים]>
כל הרצה נרשמת ב-agent/home/context/runbook_runs.jsonl (מתי, מה, קוד יציאה, סוף הפלט). פעולה חדשה: מוסיפים בעורף הכלים (מפת ההקשרים, חדר הכלים) או ישירות בקובץ."""
import datetime as dt
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
FILE = ROOT + "/agent/home/context/runbooks.json"
LOG = ROOT + "/agent/home/context/runbook_runs.jsonl"
PY = ROOT + "/agent/.venv/Scripts/python.exe"
NO_WINDOW = 0x08000000


def rows():
    return json.load(open(FILE, encoding="utf-8"))["runbooks"]


def find(rid):
    rid = rid.replace("runbook:", "")
    return next((r for r in rows() if r["id"] == rid), None)


def expand(argv, extra):
    out = []
    for a in argv:
        if a == "{python}":
            out.append(PY if os.path.exists(PY) else sys.executable)
        elif a == "{root}":
            out.append(ROOT)
        elif a == "{args}":
            out += extra
        else:
            out.append(a.replace("{root}", ROOT))
    return out


def run(rid, approved=False, extra=None, timeout=600):
    r = find(rid)
    if not r:
        return {"ok": False, "error": f"אין פעולה כזו: {rid}"}
    if r.get("disabled"):
        return {"ok": False, "error": "הפעולה מוסתרת (disabled)"}
    ex = r.get("exec")
    if not ex:
        return {"ok": False, "error": "לפעולה הזו אין exec (היא תיעוד בלבד). הפקודה: " + r.get("command", "")}
    if r.get("level", "read") == "act" and not approved:
        return {"ok": False, "error": "פעולה שמשנה מצב: הרצה רק עם --approved, אחרי שיקיר אישר אותה בשיחה", "level": "act"}
    argv = expand(ex["argv"], extra or [])
    t0 = time.time()
    try:
        p = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=ex.get("timeout", timeout), cwd=ex.get("cwd", ROOT), creationflags=NO_WINDOW)
        rc, out = p.returncode, (p.stdout or "") + (("\n[stderr] " + p.stderr[-600:]) if p.returncode and p.stderr else "")
    except subprocess.TimeoutExpired:
        rc, out = 124, "נחתך אחרי חריגה מהזמן"
    res = {"ok": rc == 0, "rc": rc, "seconds": round(time.time() - t0, 1), "output": out[-6000:]}
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": dt.datetime.now().isoformat(timespec="seconds"), "id": rid, "args": extra or [], "approved": approved, "rc": rc, "seconds": res["seconds"], "tail": out[-300:]}, ensure_ascii=False) + "\n")
    return res


def register(rid, title, task, argv, where="", level="read", notes=""):
    """רישום פעולה כניתוב קבוע (יקיר 28.11: "כל פעולה מייצרת סקריפט לדרך פעולה, ללא התערבות בינה או ספק"). אחרי כל פעולה חדשה: argv = הפקודה המדויקת
    (בלי פקודות מעטפת; {python} ו-{root} מוחלפים). כך הגשר מריץ אותה בקוד ובינה אחרת קוראת לה ב-bridge_run במקום לגלות מחדש."""
    import re
    rid = re.sub(r"[^a-z0-9-]+", "-", rid.lower()).strip("-")
    j = json.load(open(FILE, encoding="utf-8"))
    row = next((r for r in j["runbooks"] if r["id"] == rid), None)
    if row is None:
        row = {"id": rid}
        j["runbooks"].append(row)
    row.update({"title": title, "task": task, "command": " ".join(argv), "where": where, "notes": notes, "level": level, "exec": {"argv": argv, "timeout": 600},
                "updated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "disabled": False})
    tmp = FILE + ".tmp"
    json.dump(j, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    os.replace(tmp, FILE)
    try:
        import tools_catalog
        tools_catalog.build()
    except Exception:  # noqa: BLE001
        pass
    return rid


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:] or ["list"]
    if a[0] == "list":
        for r in rows():
            if r.get("disabled"):
                continue
            tag = ("▶ " + r.get("level", "read")) if r.get("exec") else "  תיעוד"
            print(f"{tag:10} {r['id']:20} {r['title']}")
    elif a[0] == "show":
        r = find(a[1])
        print(json.dumps(r, ensure_ascii=False, indent=1) if r else "לא נמצא")
    elif a[0] == "register":
        # register <id> "<כותרת>" "<משימה>" [--level act] [--where "<איפה>"] -- <argv...>
        sep = a.index("--") if "--" in a else len(a)
        opt = a[4:sep]
        lv = opt[opt.index("--level") + 1] if "--level" in opt else "read"
        wh = opt[opt.index("--where") + 1] if "--where" in opt else ""
        print("נרשם:", register(a[1], a[2], a[3], a[sep + 1:], wh, lv))
    elif a[0] == "run":
        approved = "--approved" in a
        extra = a[a.index("--") + 1:] if "--" in a else []
        res = run(a[1], approved, extra)
        print(res.get("output") or res.get("error", ""))
        sys.exit(0 if res.get("ok") else 1)
