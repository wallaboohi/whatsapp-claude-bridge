"""Shmulik's checks of the owner's SPEC FILES (owner 28.11: "שמוליק צריך לדעת או לפחות להתריע מה לא מסונכרן עם הקובץ הזה ולהציע שינויים").

A spec file is the one place that says how something is meant to work (a JSON next to the code). For each spec this module
  1. regenerates its readable document in agent/home (so the document is never older than the spec),
  2. lists what is NOT in sync (a file named by the spec that does not exist, a tool that is not in the legend, a code file the spec does
     not know, a secret that is missing, a live channel that is down),
  3. proposes a change for each gap — a proposal only, it never edits code or the spec.

Specs so far: tools/phone/access.json (every way to the phone), tools/automations.json (every automation; written by tools/automations_spec.py).
Called by tools/shmulik.py in every run (every 30 minutes in the bridge, after every commit).  Returns (gaps, proposals, written_docs).
"""
import glob
import json
import os
import re
import subprocess
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
HOME = ROOT + "/agent/home"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _read(rel):
    try:
        return open(ROOT + "/" + rel, encoding="utf-8", errors="replace").read()
    except OSError:
        return ""


def _exists(rel):
    return os.path.exists(ROOT + "/" + rel)


def phone_access(live=True):
    spec_rel = "tools/phone/access.json"
    gaps, props, docs = [], [], []
    try:
        spec = json.load(open(ROOT + "/" + spec_rel, encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [f"מפרט הגישה לטלפון חסר או שבור ({spec_rel}): {e}"], ["לשחזר את המפרט מ-git (git show HEAD:tools/phone/access.json)"], docs
    legend = _read("tools/toolbox.json") + _read("agent/context_index.py")
    # 1. files the spec names
    for ch in spec.get("channels", []):
        for c in ch.get("code", []):
            if not _exists(c):
                gaps.append(f"ערוץ {ch['id']}: הקובץ {c} לא קיים")
                props.append(f"ליצור את {c} או להסיר אותו מהערוץ {ch['id']} במפרט")
    for t in spec.get("tools_expected", []):
        if not _exists(t):
            gaps.append(f"כלי צפוי חסר: {t}")
        elif os.path.basename(t).split(".")[0] not in legend:
            gaps.append(f"הכלי {t} לא רשום במקרא")
            props.append(f"לרשום את {t} במקרא (שמוליק עושה זאת לבד לכלי חדש; כאן הוא לא נמצא)")
    # 2. secrets: present, and the unlock line exists (the value is never read into the report)
    for s in spec.get("secrets_files", []):
        if not _exists(s):
            gaps.append(f"קובץ סוד חסר: {s}")
    if _exists("secrets/phone_unlock.md") and not re.search(r"^PATTERN:\s*[1-9]( [1-9])+\s*$", _read("secrets/phone_unlock.md"), re.M):
        gaps.append("בקובץ הפתיחה (secrets/phone_unlock.md) אין שורת PATTERN: תקינה")
        props.append("להוסיף שורה 'PATTERN: ' עם מספרי הצמתים 1-9 לפי הסדר")
    # 3. calibration is recent
    cal = ROOT + "/tools/phone/calibration.json"
    if not os.path.exists(cal):
        gaps.append("אין קובץ כיול למסך הטלפון (tools/phone/calibration.json)")
        props.append("להריץ python tools/phone_access.py calibrate")
    elif time.time() - os.path.getmtime(cal) > 30 * 86400:
        gaps.append("כיול מסך הטלפון ישן מ-30 יום")
        props.append("להריץ python tools/phone_access.py calibrate")
    # 4. phone-related code the spec does not know
    known = set(spec.get("tools_expected", [])) | {c for ch in spec.get("channels", []) for c in ch.get("code", [])}
    for f in sorted(glob.glob(ROOT + "/tools/*.py")):
        rel = os.path.relpath(f, ROOT).replace("\\", "/")
        if re.match(r"tools/(phone|adb|sms_|call_rec)", rel) and rel not in known:
            gaps.append(f"כלי טלפון שהמפרט לא מכיר: {rel}")
            props.append(f"להוסיף את {rel} ל-tools_expected (או לערוץ המתאים) ב-{spec_rel}")
    # 5. does the bridge itself use the door (agent loops / MCP tool)?
    if "phone_access" not in _read("whatsapp-mcp-server/main.py"):
        gaps.append("אין כלי MCP ל-phone_access, ספק לא יכול להפעיל פתיחה והרמת ערוצים")
        props.append("להוסיף כלי phone_access ל-whatsapp-mcp-server/main.py")
    if "phone_access" not in _read("tools/phone_control.py"):
        gaps.append("phone_control לא מפעיל את phone_access.ready() לפני פעולה על המסך")
    # 6. live (cheap): adb answers on the fixed port
    if live:
        try:
            exe = "adb"
            r = subprocess.run([exe, "devices"], capture_output=True, timeout=20, creationflags=NO_WINDOW)
            out = r.stdout.decode("utf-8", "replace")
            dev = spec.get("device", {}).get("tailscale_ip", "")
            if dev and not re.search(re.escape(dev) + r":\d+\s+device", out):
                gaps.append(f"ערוץ adb_tailscale נפל ({dev})")
                props.append("python tools/phone_access.py ensure מרים את הערוצים לבד")
        except Exception as e:
            gaps.append(f"בדיקת adb נכשלה: {str(e)[:80]}")
    # 7. the phone's state (owner 28.11: "תנטר מצבוי ותן לי דיווחים"): one cheap reading per run, its alerts become gaps
    if live:
        try:
            import phone_map
            rd = phone_map.monitor()
            for al in rd.get("alerts", []):
                gaps.append(f"התראת טלפון: {al}")
            if rd.get("alerts"):
                props.append("python tools/phone_access.py ensure מרים ערוצים; python tools/phone_map.py optimize מציע שיפורים")
        except Exception as e:
            gaps.append(f"ניטור הטלפון נכשל: {str(e)[:80]}")
    # the readable document, always regenerated from the spec
    L = ["# הגישה של הגשר לטלפון (נוצר אוטומטית ע\"י שמוליק מ-`tools/phone/access.json`; לא לערוך ידנית — לערוך את המפרט)", "",
         f"מכשיר: {spec['device'].get('model')} · Android {spec['device'].get('android')} · מסך {spec['device'].get('screen')} · Tailscale {spec['device'].get('tailscale_ip')}", "",
         f"**הרשאה קבועה של יקיר (28.11):** {spec.get('owner_permission', '')}", "",
         "**הכלי היחיד לכל הפעולות:** `python -X utf8 tools/phone_access.py status | ensure | wake | unlock | shizuku | calibrate | tap \"<טקסט>\"` (הגשר, סקריפט או כל ספק; בלי בינה). "
         "`phone_control` קורא לו אוטומטית לפני כל פעולה על המסך.", "",
         "## הערוצים"]
    for ch in spec.get("channels", []):
        L += [f"- **{ch['id']}** — {ch['what']}", f"  - בדיקה: `{ch['check']}` · הרמה: {ch['raise']}"]
    L += ["", "## סודות (לא בקובץ הזה, ולא בגיט)", *[f"- `{s}`" for s in spec.get("secrets_files", [])], "",
          "## כיול", "`tools/phone/calibration.json` — גודל מסך, רשת הדפוס, אזור המחוות בתחתית, מיקום כפתורים שאומתו. ההחלקה לפתיחה: למעלה מ-y=2200 (מ-2500 היא נבלעת באזור המחוות).", ""]
    if gaps:
        L += ["## לא מסונכרן כרגע", *[f"- {g}" for g in gaps], "", "## הצעות (שמוליק לא מבצע לבד)", *[f"- {p}" for p in props], ""]
    path = HOME + "/PHONE-ACCESS.md"
    new = "\n".join(L) + "\n"
    if not os.path.exists(path) or open(path, encoding="utf-8").read() != new:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)
        docs.append("agent/home/PHONE-ACCESS.md")
    return gaps, props, docs


def automations():
    """Placeholder until tools/automations_spec.py exists; returns nothing when the spec is not there."""
    try:
        import automations_spec
    except ImportError:
        return [], [], []
    return automations_spec.check()


def python_env():
    """One interpreter for every tool (tools/pyenv.py): every package the tools need imports in agent/.venv; the report is regenerated."""
    import pyenv
    r = pyenv.check(False)
    gaps = [f"חבילות חסרות במפרש של הגשר: {', '.join(r['missing'])}"] if r["missing"] else []
    props = ["python tools/pyenv.py check --fix מתקין אותן"] if r["missing"] else []
    return gaps, props, ["agent/home/PYTHON-ENV.md"]


def rules_file():
    """The rules file's quality (tools/rules_keeper.py lint). Findings are PROPOSALS for the agent / the owner, not gaps: the file is edited only through an approved proposal."""
    import rules_keeper
    r = rules_keeper.lint()
    props = [f"קובץ החוקים: {r['findings']} ממצאי איכות (ארוכים, כפילויות, כללים שגוברים על אחרים). הרצה: python tools/rules_keeper.py lint"] if r["findings"] else []
    return [], props, []


def context_tree():
    """עץ ההקשרים (tools/context_nodes.py): כלל בלי צומת, מפתח יתום, חריגה מתקציב, צומת בלי מקרא או תוכן עניינים. כל ממצא הוא פער אמיתי (כלל שלא יוזרק לאף אחד),
    והתיקון עובר דרך הצעה לשמוליק/ליקיר לפי agent/home/SHMULIK-CONTEXT.md."""
    import context_nodes
    f = context_nodes.lint()
    return [f"עץ ההקשרים: {x}" for x in f], (["הנחיות התחזוקה: agent/home/SHMULIK-CONTEXT.md"] if f else []), ["agent/home/CONTEXT-ARCHITECTURE.md", "agent/home/SHMULIK-CONTEXT.md"]


def context_audit():
    """פיקוח על שמוליק ועל עץ ההקשרים (tools/context_audit.py): אובדן, התיישנות, חריגת גודל, קטלוג לא עדכני. ממצא = הצעה לשמוליק, לא פער בדוח."""
    import context_audit as ca
    f = ca.run()
    return [], [f"[{k}] {v}" for k, v in f], ["agent/home/context/audit.md"]


def run_all(live=True):
    gaps, props, docs = [], [], []
    for name, fn in (("טלפון", lambda: phone_access(live)), ("אוטומציות", automations), ("סביבת Python", python_env), ("חוקים", rules_file), ("הקשרים", context_tree), ("פיקוח הקשרים", context_audit)):
        try:
            g, p, d = fn()
        except Exception as e:
            g, p, d = [f"בדיקת המפרט נכשלה: {type(e).__name__} {str(e)[:100]}"], [], []
        gaps += [f"[{name}] {x}" for x in g]
        props += [f"[{name}] {x}" for x in p]
        docs += d
    return gaps, props, docs


if __name__ == "__main__":
    g, p, d = run_all()
    print(json.dumps({"gaps": g, "proposals": p, "docs": d}, ensure_ascii=False, indent=1))
