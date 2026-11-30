"""לוג תקלות מרכזי של הגשר (יקיר 23.11 10:20-11:19).

add     רישום תקלה (ספק/גשר); תקלה דומה (אותו ספק+טקסט מנורמל) נצמדת כאירוע נוסף
list    הצגת תקלות פתוחות (או --all)
fix     סימון ניסיון תיקון: fix <id> "<מה נעשה>"
verify  הרצת פקודת האימות שנשמרה עם התקלה; עברה -> fixed, אחרת נשארת פתוחה
"""
import argparse, json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "whatsapp-bridge", "store", "faults.jsonl")
HIST = os.path.join(ROOT, "whatsapp-bridge", "store", "faults_history.jsonl")
MAX_ACTIVE = 20


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def load():
    if not os.path.exists(LOG):
        return []
    with open(LOG, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def save(items):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    # הכיווץ: מעל 20 תקלות הישנה ביותר עוברת להיסטוריה הקבועה
    while len(items) > MAX_ACTIVE:
        old = items.pop(0)
        with open(HIST, "a", encoding="utf-8") as f:
            f.write(json.dumps(old, ensure_ascii=False) + "\n")
    with open(LOG, "w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")


def norm(s):
    return " ".join("".join(c if c.isalnum() else " " for c in s.lower()).split())


def _store():
    """The v2 store (tools/fault_store.py) when it is usable here; None under pytest without FAULTS_DB or on any problem."""
    try:
        import fault_store
        fault_store.db_path()
        return fault_store
    except Exception:  # noqa: BLE001
        return None


def cmd_add(a):
    fs = _store()
    if fs:  # owner 01.12: one funnel — the store (fingerprint + state + count); the old JSONL is frozen as an archive
        fid, new, reopened = fs.record(f"{a.error}\n{a.details}".strip(), component=a.provider, machine=a.machine)
        print(f"תקלה #{fid} {'נפתחה' if new else 'נפתחה מחדש' if reopened else 'קיימת, נוסף אירוע'}")
        return
    items = load()
    key = (a.provider.lower(), norm(a.error))
    event = {"at": now(), "provider": a.provider, "session": a.session, "machine": a.machine,
             "network": a.network, "details": a.details}
    for it in items:
        if (it["provider"].lower(), norm(it["error"])) == key and it["status"] != "fixed":
            it["events"].append(event)
            save(items)
            print(f"תקלה #{it['id']} קיימת, נוסף אירוע ({len(it['events'])})")
            return
    nid = max([i["id"] for i in items] + [_hist_max()] + [0]) + 1
    items.append({"id": nid, "opened": now(), "status": "open", "provider": a.provider,
                  "error": a.error, "verify_cmd": a.verify, "events": [event], "fix_attempts": []})
    save(items)
    print(f"תקלה #{nid} נרשמה")


def _hist_max():
    if not os.path.exists(HIST):
        return 0
    with open(HIST, encoding="utf-8") as f:
        return max([json.loads(l)["id"] for l in f if l.strip()] + [0])


def cmd_list(a):
    fs = _store()
    if fs and os.path.exists(fs.db_path()):
        return fs.cmd_list(a.all)
    for it in load():
        if it["status"] == "fixed" and not a.all:
            continue
        print(f"#{it['id']} [{it['status']}] {it['provider']}: {it['error']} "
              f"(נפתחה {it['opened']}, {len(it['events'])} אירועים, {len(it['fix_attempts'])} ניסיונות תיקון)")
        if a.all:
            for e in it["events"]:
                print(f"    {e['at']} · {e['session']} · {e['machine']} · רשת: {e['network']} · {e['details']}")
            for t in it["fix_attempts"]:
                print(f"    תיקון {t['at']}: {t['note']}")


def cmd_fix(a):
    items = load()
    for it in items:
        if it["id"] == a.id:
            it["fix_attempts"].append({"at": now(), "note": a.note})
            it["status"] = "fix_attempted" if it["status"] != "fixed" else "fixed"
            save(items)
            print(f"נרשם ניסיון תיקון לתקלה #{a.id}; הרץ verify")
            return
    sys.exit("תקלה לא נמצאה")


def cmd_verify(a):
    items = load()
    for it in items:
        if it["id"] == a.id:
            if not it["verify_cmd"]:
                sys.exit("אין פקודת אימות לתקלה הזו; נסגרת רק ידנית עם fixed --force")
            r = subprocess.run(it["verify_cmd"], shell=True, capture_output=True, text=True)
            ok = r.returncode == 0
            it["fix_attempts"].append({"at": now(), "note": f"אימות {'עבר' if ok else 'נכשל'}: {(r.stdout + r.stderr)[-300:]}"})
            it["status"] = "fixed" if ok else "open"
            save(items)
            print(f"תקלה #{a.id}: {'FIXED' if ok else 'עדיין נכשלת'}")
            return
    sys.exit("תקלה לא נמצאה")


def record(provider, error, details="", session="", machine=None, network="", verify=""):
    """לשימוש הגשר עצמו (agent.py): רישום תקלה בלי שורת פקודה. provider = "הגשר" לתקלה שהגשר זיהה, אחרת שם הספק."""
    if os.environ.get("PYTEST_CURRENT_TEST"):  # 30.11: tests must never write to the real fault log (nightly runs filled it with fake faults)
        return
    from types import SimpleNamespace
    cmd_add(SimpleNamespace(provider=provider, error=error, details=details, session=session,
                            machine=machine if machine is not None else os.environ.get("COMPUTERNAME", ""),
                            network=network, verify=verify))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="c", required=True)
    x = s.add_parser("add")
    x.add_argument("provider"); x.add_argument("error")
    x.add_argument("--details", default=""); x.add_argument("--session", default="")
    x.add_argument("--machine", default=os.environ.get("COMPUTERNAME", ""))
    x.add_argument("--network", default=""); x.add_argument("--verify", default="")
    x.set_defaults(f=cmd_add)
    x = s.add_parser("list"); x.add_argument("--all", action="store_true"); x.set_defaults(f=cmd_list)
    x = s.add_parser("fix"); x.add_argument("id", type=int); x.add_argument("note"); x.set_defaults(f=cmd_fix)
    x = s.add_parser("verify"); x.add_argument("id", type=int); x.set_defaults(f=cmd_verify)
    a = p.parse_args()
    a.f(a)
