"""One architectural source for every automation of the bridge (owner 28.11: "מפרטי אוטומציות חשוב מאוד לאחד, סדקר ארכיטקטוני = קוד מוצלח";
"תסדר את כל ענייני האוטומציות כמו שהצעת").

Before this, an automation lived in several places at once: a loop thread in agent/agent.py, a plugin job (agent.daily / every / background in
ppe-tracker), a Windows scheduled task, a time in agent/config.json, a group in agent/groups.json. Nothing said, in one place, what runs, when, who
approves and where the code is. Now:

  tools/automations.json   the spec: one row per automation (id, what, kind, when, where the code is, group, approval, sends)
  python tools/automations_spec.py discover   what the code and the machine say exists RIGHT NOW (read-only)
  python tools/automations_spec.py sync       adds rows for automations the spec does not know (never edits or removes a row of the owner's)
  python tools/automations_spec.py check      gaps: an automation without a row, a row whose code is gone, a row without a description or an owner

The readable document is regenerated into agent/home/AUTOMATIONS.md by Shmulik (tools/shmulik_specs.py calls check()). Nothing here changes how an
automation runs: this is the registry and the guard, so the behaviour of every existing automation stays exactly as it was.
"""
import ast
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
SPEC = ROOT + "/tools/automations.json"
DOC = ROOT + "/agent/home/AUTOMATIONS.md"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
TIMED_KEYS = {"morning_summary_time": ("סיכום בוקר", "daily"), "selftest_time": ("בדיקה עצמית", "daily"), "update_check_time": ("בדיקת עדכון", "daily"),
              "signin_check_time": ("בדיקת התחברות", "daily"), "group_check_time": ("בדיקת שמות קבוצות", "daily"), "day_sync_time": ("סנכרון יומי", "daily"),
              "auto_release_time": ("שחרור אוטומטי", "daily"), "backup_time": ("גיבוי יומי", "daily"), "auto_update_time": ("עדכון אוטומטי", "daily")}


def _first_line(doc):
    return (doc or "").strip().splitlines()[0][:160] if (doc or "").strip() else ""


def _agent_loops():
    """The loop threads started by agent.py: the names in the `for target in [...]` list plus the functions registered with background()."""
    src = open(ROOT + "/agent/agent.py", encoding="utf-8", errors="replace").read()
    tree = ast.parse(src)
    docs = {n.name: _first_line(ast.get_docstring(n)) for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    m = re.search(r"for target in \[([^\]]+)\]", src)
    names = re.findall(r"[A-Za-z_]\w*", m.group(1)) if m else []
    out = []
    for n in names:
        if n == "list" or n == "_threads":
            continue
        out.append({"id": f"agent:{n}", "kind": "loop", "what": docs.get(n, ""), "when": "continuous", "code": f"agent/agent.py::{n}"})
    for n in re.findall(r"^background\((\w+)\)", src, re.M):
        out.append({"id": f"agent:{n}", "kind": "loop", "what": docs.get(n, ""), "when": "continuous", "code": f"agent/agent.py::{n}"})
    # loops started elsewhere in agent.py: every function used as a thread target (threading.Thread(target=NAME ...)) and defined here
    have = {o["id"] for o in out}
    top = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    loops = {n for n, node in top.items() if any(isinstance(x, ast.While) for x in ast.walk(node))}  # a real loop, at module level
    for n in sorted(set(re.findall(r"target=(\w+)", src))):
        if n in loops and f"agent:{n}" not in have:
            out.append({"id": f"agent:{n}", "kind": "loop", "what": docs.get(n, ""), "when": "continuous", "code": f"agent/agent.py::{n}"})
            have.add(f"agent:{n}")
    if "mail_watch" in docs:
        out.append({"id": "agent:mail_watch", "kind": "periodic", "what": docs.get("mail_watch", ""), "when": "every 5 minutes (inside mail_cards_loop)", "code": "agent/agent.py::mail_watch"})
    return out


def _plugins():
    try:
        cfg = json.load(open(ROOT + "/agent/config.json", encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for path in cfg.get("plugins", []):
        try:
            src = open(path, encoding="utf-8", errors="replace").read()
        except OSError:
            out.append({"id": f"plugin:{os.path.basename(path)}", "kind": "plugin", "what": "", "when": "?", "code": path, "missing_file": True})
            continue
        tree = ast.parse(src)
        docs = {n.name: _first_line(ast.get_docstring(n)) for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        base = os.path.basename(path)
        for kind, rx in (("daily", r"agent\.daily\(([^,]+),\s*\"([^\"]+)\",\s*(\w+)"), ("periodic", r"agent\.every\(([^,]+),\s*\"([^\"]+)\",\s*(\w+)")):
            for when, key, fn in re.findall(rx, src):
                out.append({"id": f"plugin:{key}", "kind": kind, "what": docs.get(fn, ""), "when": ("every " + when.strip() + " min") if kind == "periodic" else "daily " + when.strip(),
                            "code": f"{path}::{fn}"})
        for fn in re.findall(r"agent\.background\((\w+)\)", src):
            out.append({"id": f"plugin:{base}:{fn}", "kind": "loop", "what": docs.get(fn, ""), "when": "continuous", "code": f"{path}::{fn}"})
    return out


def _config_times():
    try:
        cfg = json.load(open(ROOT + "/agent/config.json", encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = [{"id": f"config:{k}", "kind": "daily", "what": he, "when": f"daily {cfg[k]}", "code": f"agent/config.json:{k}"} for k, (he, _) in TIMED_KEYS.items() if cfg.get(k)]
    out += [{"id": f"monthly:{j.get('name')}", "kind": "monthly", "what": j.get("name", ""), "when": f"day {j.get('day')} of the month", "code": "agent/config.json:monthly_jobs"}
            for j in cfg.get("monthly_jobs", []) if isinstance(j, dict)]
    return out


def _scheduled_tasks():
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "Get-ScheduledTask | Where-Object { $_.TaskName -match '^(YB |WhatsApp)' } | ForEach-Object { $i = $_ | Get-ScheduledTaskInfo; "
                            "[pscustomobject]@{n=$_.TaskName;s=[string]$_.State;t=($_.Triggers | ForEach-Object { $_.CimClass.CimClassName + ' ' + $_.StartBoundary }) -join ';'} } | ConvertTo-Json -Compress"],
                           capture_output=True, timeout=60, creationflags=NO_WINDOW)
        data = json.loads(r.stdout.decode("utf-8", "replace") or "[]")
    except Exception:
        return []
    data = data if isinstance(data, list) else [data]
    return [{"id": f"task:{d['n']}", "kind": "windows_task", "what": d["n"], "when": (d.get("t") or "").replace("MSFT_Task", "")[:80], "code": "Windows Task Scheduler", "state": d.get("s")}
            for d in data]


def _groups():
    try:
        g = json.load(open(ROOT + "/agent/groups.json", encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {a: (v.get("name") or k) for k, v in g.items() if isinstance(v, dict) for a in (v.get("automations") or [])}


def _scheduler_jobs():
    """The daily jobs of agent.scheduler(): (CFG[...] or CFG.get(name, default), key, function) -> one row each, with the time the config really has."""
    src = open(ROOT + "/agent/agent.py", encoding="utf-8", errors="replace").read()
    i = src.index("def scheduler(")
    seg = src[i:i + 6000]
    try:
        cfg = json.load(open(ROOT + "/agent/config.json", encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    tree = ast.parse(src)
    docs = {n.name: _first_line(ast.get_docstring(n)) for n in tree.body if isinstance(n, ast.FunctionDef)}
    rx = re.compile(r'CFG(?:\["(\w+)"\]|\.get\("(\w+)"(?:, "(\d\d:\d\d)")?\)), "(\w+)", (\w+)\)')
    out = []
    for m in rx.finditer(seg):
        k1, k2, default, key, fn = m.groups()
        at = cfg.get(k1 or k2) or default or "?"
        out.append({"id": f"scheduler:{key}", "kind": "daily", "what": docs.get(fn, "") or key, "when": f"daily {at}", "code": f"agent/agent.py::{fn}"})
    for fn, when in (("reminders_check", "every minute"), ("scheduled_check", "every minute"), ("expire_stale_drafts", "every minute"),
                     ("sync_all_group_names", "every minute"), ("queue_keeper", "every 5 minutes"), ("transcribe_backfill_check", "every minute"),
                     ("phone_sync", "hourly until a full sync succeeded today"), ("home_sync", "hourly (config home_sync_minutes), or at once when the dictionary changed")):
        out.append({"id": f"scheduler:{fn}", "kind": "periodic", "what": docs.get(fn, "") or fn, "when": when, "code": f"agent/agent.py::{fn}"})
    return out


SEND_CALLS = {"send", "reply", "wa_send", "send_message", "send_voice", "_adb_tell", "push_send_due", "notify_interrupted", "post"}


def static_sends(rel_fn):
    """'yes' when the function BODY itself calls send()/reply()...; else 'no (direct)': a call made through a helper is not seen, so the basis is written next to it."""
    path, _, fn = rel_fn.partition("::")
    if not path.endswith("agent/agent.py"):
        return None
    src = open(ROOT + "/" + path, encoding="utf-8", errors="replace").read()
    for n in ast.parse(src).body:
        if isinstance(n, ast.FunctionDef) and n.name == fn:
            names = {c.func.id if isinstance(c.func, ast.Name) else getattr(c.func, "attr", "") for c in ast.walk(n) if isinstance(c, ast.Call)}
            return "yes" if names & SEND_CALLS else "no (direct)"
    return None


def discover():
    sched = _scheduler_jobs()
    src = open(ROOT + "/agent/agent.py", encoding="utf-8", errors="replace").read()
    seg = src[src.index("def scheduler("):][:6000]
    rows = _agent_loops() + _plugins() + [c for c in _config_times() if not (c["code"].split(":")[-1] in seg and c["id"].startswith("config:"))] + _scheduled_tasks() + sched
    groups = _groups()
    for r in rows:
        r["group"] = next((gname for a, gname in groups.items() if a in r["id"] or a in r.get("code", "")), "")
    return rows


def load():
    try:
        return json.load(open(SPEC, encoding="utf-8"))
    except (OSError, ValueError):
        return {"_about": "One row per automation. Fields the owner sets by hand (approval, sends, note) are never overwritten by sync.", "automations": []}


def sync():
    spec = load()
    have = {a["id"]: a for a in spec["automations"]}
    found = discover()  # once: it also asks Windows for its scheduled tasks
    ids = {r["id"] for r in found}
    added = []
    for r in found:
        if r["id"] in have:
            # refresh only what the code says; never the owner's fields (approval, sends, note)
            for k in ("what", "when", "code", "kind", "group", "state"):
                if r.get(k) and not have[r["id"]].get(k + "_pinned"):
                    have[r["id"]][k] = r[k]
            have[r["id"]]["seen"] = True
            continue
        r.setdefault("approval", "?")
        r.setdefault("sends", "?")
        s = static_sends(r.get("code", ""))
        if s and r["sends"] == "?":
            r["sends"], r["sends_basis"] = s, "static scan of the function body (agent.py)"
        r["seen"] = True
        spec["automations"].append(r)
        added.append(r["id"])
    for a in spec["automations"]:
        if a.get("sends") == "?" and not a.get("sends_basis"):
            s = static_sends(a.get("code", ""))
            if s:
                a["sends"], a["sends_basis"] = s, "static scan of the function body (agent.py)"
        if a["id"] not in ids:
            a["seen"] = False
            if a["id"].startswith("config:"):
                key = a["id"][7:]
                a["alias_of"] = next((r["id"] for r in found if r["id"].startswith("scheduler:") and key.replace("_time", "") in r["id"]), "scheduler")
    with open(SPEC, "w", encoding="utf-8", newline="\n") as f:
        json.dump(spec, f, ensure_ascii=False, indent=1)
    return added


def check():
    """(gaps, proposals, docs) for Shmulik: spec vs. what exists now; regenerates agent/home/AUTOMATIONS.md."""
    spec = load()
    rows = {r["id"]: r for r in discover()}
    have = {a["id"]: a for a in spec["automations"]}
    gaps, props = [], []
    for i in rows:
        if i not in have:
            gaps.append(f"אוטומציה שאין לה שורה במפרט: {i}")
            props.append(f"python tools/automations_spec.py sync ({i})")
    for i, a in have.items():
        if a.get("alias_of") or a.get("manual"):  # a row the owner/Claude wrote by hand for code the scan cannot see (a plugin function)
            continue
        if i not in rows:
            gaps.append(f"שורה במפרט בלי קוד שרץ: {i}")
            props.append(f"לבדוק אם {i} הוסרה בכוונה ולסמן במפרט, או להחזיר את הקוד")
        elif not (a.get("what") or "").strip():
            gaps.append(f"אוטומציה בלי תיאור: {i}")
            props.append(f"להוסיף docstring לפונקציה של {i} ({a.get('code')})")
        if a.get("kind") in ("loop", "daily", "periodic", "monthly") and a.get("sends") == "?" and i in rows and a.get("group"):
            gaps.append(f"לא הוגדר אם {i} שולחת הודעות לאחרים")
    L = ["# כל האוטומציות של הגשר (נוצר אוטומטית ע\"י שמוליק מ-`tools/automations.json`; לא לערוך ידנית)", "",
         "מקור אחד: `tools/automations.json`. הוספה אוטומטית: `python tools/automations_spec.py sync`. שדות שיקיר קובע (approval, sends, note) לא נדרסים.", ""]
    by = {}
    for a in spec["automations"]:
        by.setdefault(a.get("kind", "?"), []).append(a)
    names = {"loop": "לולאות רציפות", "daily": "יומיות", "periodic": "מחזוריות", "monthly": "חודשיות", "windows_task": "משימות מתוזמנות של Windows", "plugin": "תוספים"}
    for k, items in by.items():
        L.append(f"## {names.get(k, k)} ({len(items)})")
        for a in items:
            flag = "" if a.get("seen", True) else " ⚠️ לא נמצא בקוד"
            L.append(f"- **{a['id']}** — {a.get('what') or 'ללא תיאור'} · {a.get('when', '')}"
                     + (f" · קבוצה: {a['group']}" if a.get("group") else "") + f" · קוד: `{a.get('code', '')}`{flag}")
        L.append("")
    if gaps:
        L += ["## לא מסונכרן", *[f"- {g}" for g in gaps], ""]
    new = "\n".join(L) + "\n"
    docs = []
    if not os.path.exists(DOC) or open(DOC, encoding="utf-8").read() != new:
        with open(DOC, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)
        docs.append("agent/home/AUTOMATIONS.md")
    return gaps, props, docs


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "discover":
        for r in discover():
            print(json.dumps(r, ensure_ascii=False))
    elif cmd == "sync":
        print(json.dumps({"added": sync()}, ensure_ascii=False))
    else:
        g, p, d = check()
        print(json.dumps({"gaps": g, "proposals": p, "docs": d}, ensure_ascii=False, indent=1))
