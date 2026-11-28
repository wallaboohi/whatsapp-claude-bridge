"""קטלוג הכלים של הגשר: חדר הכלים שליד חדר הקבלה (יקיר 28.11: "כל ספק צריך לקבל מקרא הסבר על כל הכלים של הגשר, שתמיד ימצא הכל; הוא לא צריך לטעון את הכלים, רק
לקבל תמצית של מה כל כלי עושה ואיפה הניתוב שלו; ואם צריך להשתמש, נכנס לחדר הכלים וטוען כלי ובאמת רואה אותו").

שלוש רמות, כל אחת טעונה רק כשצריך:
  1. מקרא חדר הקבלה (תמיד, קומפקטי): לכל קטגוריה שורה אחת, והשמות של כל הכלים בה. כך הספק יודע מה קיים בלי לטעון דבר.
  2. חדר הכלים (בכניסה): שורה לכל כלי בקטגוריה שנבחרה: מה הוא עושה, איפה הוא, איך קוראים לו.
  3. טעינת כלי (בשימוש): התיעוד המלא של כלי אחד, כפי שהוא בקוד.
המקורות נסרקים מהקוד (כלי MCP ב-whatsapp-mcp-server/main.py, סקריפטים ב-tools/, כלי box); תיאור שיקיר עורך במפת ההקשרים נשמר ב-context/tool_overrides.json וגובר על הקוד.

    python tools/pyenv.py run tools/tools_catalog.py build            סורק ומרענן את agent/home/context/tools_catalog.json
    python tools/pyenv.py run tools/tools_catalog.py reception        הבלוק הקומפקטי של חדר הקבלה
    python tools/pyenv.py run tools/tools_catalog.py room [קטגוריה]   חדר הכלים: הקטגוריות, או שורה לכל כלי בקטגוריה
    python tools/pyenv.py run tools/tools_catalog.py load <שם כלי>    התיעוד המלא של כלי אחד"""
import ast
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
CAT = ROOT + "/agent/home/context/tools_catalog.json"
OVR = ROOT + "/agent/home/context/tool_overrides.json"
# סדר חשוב: הראשון שמתאים לשם או לתיאור קובע
RUNBOOKS = ROOT + "/agent/home/context/runbooks.json"
CATEGORIES = [
    ("connect", "חיבורים: מחשבים, טלפון ומנהרות", r"^\b$"),  # לפי סוג (connection), לא לפי שם
    ("runbooks", "פקודות וסקריפטים למשימות (שמורים ומתעדכנים)", r"^\b$"),  # לפי סוג (runbook)
    ("send", "שליחה, טיוטות וכרטיסי אישור", r"send|draft|card|poll|react|outbox|remind|wa_send|push"),
    ("phone", "הטלפון: גישה, הקלטה, תמונות, SMS ושיחות", r"phone|adb|sms|scrcpy|photos|shizuku|termux|call_|audio_|nikud|speak"),
    ("web_gov", "אינטרנט, מידע ממשלתי ומשפטי", r"browser|fetch_url|web_view|gov_|govmap|legal|insolvency|net_mishpat|shabbat"),
    ("docs", "מסמכים, חשבוניות והוצאות", r"pdf|doc_render|typst|forms_bundle|sign_form|video_frames|invoice|expenses|fix_hebrew"),
    ("journal", "משימות, יומנים ולמידה", r"asks|important|agenda|topic_branch|ledger|inbox_log|fault_log|wa_learn|wa_design|wa_rich|bridge_read|bridge_recording"),
    ("mail_google", "דואר וגוגל: מייל, יומן, דרייב, גיליונות", r"mail|gmail|google|calendar|drive|sheet|gsheet|docs_|slides|tasks_"),
    ("people", "אנשים, זהויות וקבוצות", r"people|identity|contact|group|participant|who|member|whois|lid"),
    ("whatsapp", "ווצאפ: קריאה, חיפוש והיסטוריה", r"message|chat|history|search|download_media|thread|media|conversation|reply_to|unread"),
    ("files", "קבצים, NAS ואינדקסים", r"nas|file|folder|index|path|recycle|backup|mirror|y_drive|disk|storage"),
    ("automations", "אוטומציות ומקטע D", r"segment|automation|ppe|lunch|attendance|room|kiosk|weather|report|sheet_watch|4m|shmulik"),
    ("infra", "תשתית, בנייה, סנכרון ומחשבים", r"build|release|git|sync|peer|machine|switch|dash|version|restart|docs_check|shmulik|pyenv|task|schedule|tunnel|ssh|office|chain_|watchdog|setup|tools_catalog"),
    ("ai", "בינות וספקים", r"provider|model|ollama|claude|gemini|quota|llm|engine|failover|litellm|openrouter|ai_"),
    ("context", "הקשר, ידע וכלים", r"context|toolbox|legend|memory|knowledge|rules|bridge_call|capabilit|digest"),
]
OTHER = ("other", "שונות")


def _first(doc, n=130):
    for ln in (doc or "").splitlines():
        s = ln.strip().strip('"').strip()
        if s and not s.startswith(("Args", "Returns", "```")):
            return re.sub(r"\s+", " ", s)[:n]
    return ""


def category_of(name, desc, path=""):
    hay = (name + " " + path).lower()
    for cid, title, rx in CATEGORIES:
        if re.search(rx, hay):
            return cid
    for cid, title, rx in CATEGORIES:
        if re.search(rx, (desc or "").lower()):
            return cid
    return OTHER[0]


def scan_mcp():
    p = ROOT + "/whatsapp-mcp-server/main.py"
    tree = ast.parse(open(p, encoding="utf-8").read())
    out = []
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and any("tool" in ast.unparse(d) for d in n.decorator_list):
            doc = ast.get_docstring(n) or ""
            args = [a.arg for a in n.args.args]
            out.append({"id": n.name, "kind": "mcp", "desc": _first(doc), "where": f"whatsapp-mcp-server/main.py:{n.lineno}", "call": f"bridge_call {n.name} ({', '.join(args)})", "doc": doc[:1800]})
    return out


def scan_scripts():
    out = []
    for f in sorted(glob.glob(ROOT + "/tools/*.py")):
        b = os.path.basename(f)
        if b.startswith(("_", "test_")):
            continue
        try:
            doc = ast.get_docstring(ast.parse(open(f, encoding="utf-8").read())) or ""
        except (SyntaxError, OSError):
            doc = ""
        out.append({"id": b[:-3], "kind": "script", "desc": _first(doc), "where": f"tools/{b}", "call": f"python tools/pyenv.py run tools/{b} ...", "doc": doc[:1800]})
    return out


def scan_box():
    out = []
    for f in sorted(glob.glob(ROOT + "/tools/box/*/*/tool.json")):
        try:
            j = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append({"id": "box:" + j.get("name", os.path.basename(os.path.dirname(f))), "kind": "box", "desc": _first(j.get("description", "")), "where": os.path.relpath(f, ROOT).replace("\\", "/"),
                    "call": "tools/toolbox.py run " + j.get("name", ""), "doc": json.dumps(j, ensure_ascii=False)[:1200]})
    return out


def scan_connections():
    """חיבורים: כינויי ssh (בלי מפתחות), ערוצי הטלפון, מנהרות. כל מה ש-ssh config ו-tools/phone/ יודעים כרגע."""
    out = []
    cfg = os.path.expanduser("~/.ssh/config")
    if os.path.exists(cfg):
        cur = None
        for ln in open(cfg, encoding="utf-8", errors="replace").read().splitlines():
            m = re.match(r"^\s*Host\s+(.+)$", ln)
            if m:
                cur = {"hosts": m.group(1).split(), "host": "", "user": ""}
                out.append(cur)
            elif cur is not None:
                m = re.match(r"^\s*(HostName|User|Port)\s+(\S+)", ln)
                if m:
                    cur[{"HostName": "host", "User": "user", "Port": "port"}[m.group(1)]] = m.group(2)
        out = [{"id": "ssh:" + c["hosts"][0], "kind": "connection", "desc": f"חיבור ssh ל-{c['hosts'][0]} ({c.get('host', '')}{', פורט ' + c['port'] if c.get('port') else ''}{', משתמש ' + c['user'] if c.get('user') else ''})",
                "where": "~/.ssh/config", "call": f"ssh {c['hosts'][0]} \"<פקודה>\"", "doc": "כינויים: " + ", ".join(c["hosts"])} for c in out]
    try:
        lan = open(ROOT + "/tools/phone/lan_serial.txt").read().strip()
    except OSError:
        lan = "192.168.0.176:5555"
    out += [
        {"id": "adb:phone-lan", "kind": "connection", "desc": f"הטלפון (POCO X7) ב-adb דרך הרשת הביתית {lan}: מהיר, לשימוש ראשון", "where": "tools/phone_access.py", "call": f"adb -s {lan} shell ...", "doc": "tools/phone_access.py מחליף אוטומטית לכתובת הזו כשטיילסקייל נופל."},
        {"id": "adb:phone-tailscale", "kind": "connection", "desc": "הטלפון ב-adb דרך טיילסקייל 100.115.100.33:5555 (מחוץ לבית)", "where": "tools/phone_access.py", "call": "adb -s 100.115.100.33:5555 shell ...", "doc": "איטי יותר; נופל כשהטלפון מנותק מטיילסקייל."},
        {"id": "ssh:phone-termux", "kind": "connection", "desc": "מעטפת Termux בטלפון (ssh phone, פורט 8022): פקודות, termux-api (הקראה, צילום, מיקום)", "where": "~/.ssh/config (phone, poco)", "call": "ssh phone \"<פקודה>\"", "doc": ""},
        {"id": "tunnel:ollama-laptop", "kind": "connection", "desc": "מנהרת ssh ל-Ollama של הלפטופ (localhost:11436 → 11434 שם)", "where": "tools/local_llm.py", "call": "ssh -N -L 11436:127.0.0.1:11434 4-MINE", "doc": "נפתחת אוטומטית על ידי local_llm.py לפי הצורך."},
        {"id": "tailnet:machines", "kind": "connection", "desc": "מחשבי הרשת: yb-pc-hw (נייח), lap-yakir, salon-pc, perroom, poco-yakir", "where": "tailscale status · agent/home/MACHINES.md", "call": "tailscale status", "doc": "סדר העברת הגשר: נייח, חדר, סלון, לפטופ."},
    ]
    return out


def scan_automations():
    """אוטומציה היא כלי (יקיר 28.11): כל אוטומציה במפרט המאוחד (tools/automations.json) עם מה שהיא עושה, מתי, היעד והקוד. פעולה שמורה בשם automation-<id> מפעילה אותה בלי טעינה."""
    try:
        rows = json.load(open(ROOT + "/tools/automations.json", encoding="utf-8")).get("automations", [])
        have = {r["id"] for r in json.load(open(RUNBOOKS, encoding="utf-8")).get("runbooks", [])}
    except (OSError, ValueError):
        return []
    out = []
    for r in rows:
        rid = re.sub(r"[^a-z0-9]+", "-", r["id"].lower()).strip("-")
        run = f"bridge_run automation-{rid}" if f"automation-{rid}" in have else "אין עדיין סקריפט הפעלה: אחרי ההרצה הראשונה נרשם אחד (runbook.py register)"
        out.append({"id": "auto:" + r["id"], "kind": "automation", "desc": (r.get("what", "") or "")[:110] + f" · מתי: {r.get('when', '')} · יעד: {r.get('group') or '-'}",
                    "where": r.get("code", ""), "call": run, "doc": json.dumps(r, ensure_ascii=False)[:800]})
    return out


def scan_runbooks():
    try:
        rb = json.load(open(RUNBOOKS, encoding="utf-8")).get("runbooks", [])
    except (OSError, ValueError):
        return []
    return [{"id": "runbook:" + r["id"], "kind": "runbook", "desc": r["title"] + " · " + r.get("task", ""), "where": r.get("where", ""), "call": r.get("command", ""), "doc": r.get("notes", ""),
             "disabled": bool(r.get("disabled"))} for r in rb if not r.get("disabled")]


def overrides():
    try:
        return json.load(open(OVR, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def build():
    ov = overrides()
    tools = scan_mcp() + scan_scripts() + scan_box() + scan_connections() + scan_runbooks() + scan_automations()
    for t in tools:
        t["category"] = {"connection": "connect", "runbook": "runbooks", "automation": "automations"}.get(t["kind"]) or category_of(t["id"], t["desc"], t["where"])
        if t["id"] in ov and ov[t["id"]].get("desc"):
            t["desc"] = ov[t["id"]]["desc"]
            t["edited"] = True
    cats = {c: {"title": ti, "count": 0} for c, ti, _ in CATEGORIES}
    cats[OTHER[0]] = {"title": OTHER[1], "count": 0}
    for t in tools:
        cats[t["category"]]["count"] += 1
    os.makedirs(os.path.dirname(CAT), exist_ok=True)
    json.dump({"categories": cats, "tools": tools}, open(CAT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return {"tools": len(tools), "by_category": {c: v["count"] for c, v in cats.items()}}


def load_cat():
    if not os.path.exists(CAT):
        build()
    return json.load(open(CAT, encoding="utf-8"))


def reception_block():
    """הבלוק הקבוע של חדר הקבלה: לכל קטגוריה שורה, ושמות כל הכלים (הספק רואה שהכל קיים ולאיזו קטגוריה לפנות). בלי תיאורים; הם בחדר הכלים."""
    d = load_cat()
    L = ["מקרא הכלים של הגשר (כל מה שקיים, לפי קטגוריה; לא נטענים. חדר הכלים (tools-room) שליד חדר הקבלה: כניסה פותחת שורה לכל כלי בקטגוריה, וטעינת כלי מראה את התיעוד המלא):"]
    for cid, v in d["categories"].items():
        names = [t["id"] for t in d["tools"] if t["category"] == cid]
        if names:
            L.append(f"- {cid} · {v['title']} ({len(names)}): " + ", ".join(names))
    return "\n".join(L)


def room(cat=None):
    d = load_cat()
    if not cat:
        runs = [t for t in d["tools"] if t["kind"] == "runbook"]
        head = ["חדר הכלים. קודם פעולות מוכנות: אם הפעולה ברורה ויש לה סקריפט, מריצים אותו (bridge_run <id>) בלי לטעון כלי. רק אם אין, בוחרים כלי בקטגוריה למטה (tools-room:<קטגוריה>).", "", "פעולות מוכנות:"]
        head += [f"- {t['id'].replace('runbook:', '')}: {t['desc']} | {t['call'][:110]}" for t in runs]
        return "\n".join(head + ["", "קטגוריות הכלים:"] + [f"- {c} · {v['title']}: {v['count']} פריטים" for c, v in d["categories"].items() if v["count"]])
    L = [f"חדר הכלים · {d['categories'][cat]['title']}: מה כל כלי עושה, איפה הוא ואיך קוראים לו (לתיעוד מלא: tool-doc:<שם>)"]
    for t in d["tools"]:
        if t["category"] == cat:
            L.append(f"- {t['id']} [{t['kind']}]: {t['desc']} | {t['where']} | {t['call']}")
    return "\n".join(L)


def load(name):
    d = load_cat()
    t = next((x for x in d["tools"] if x["id"] == name or x["id"] == "box:" + name), None)
    if not t:
        return f"כלי לא נמצא: {name}"
    return f"## {t['id']} [{t['kind']}] · {t['category']}\nמיקום: {t['where']}\nקריאה: {t['call']}\n\n{t['desc']}\n\n{t['doc']}"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:] or ["build"]
    if a[0] == "build":
        print(json.dumps(build(), ensure_ascii=False, indent=1))
    elif a[0] == "reception":
        b = reception_block()
        print(b)
        print("\n(אורך:", len(b), "תווים)")
    elif a[0] == "room":
        print(room(a[1] if len(a) > 1 else None))
    elif a[0] == "load":
        print(load(a[1]))
