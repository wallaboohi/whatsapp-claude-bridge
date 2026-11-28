"""עץ ההקשרים של הגשר: חדר קבלה ← מסדרוני אב ← מסדרון ← 4 חלקים (יקיר 28.11). כל בינה נכנסת בחדר הקבלה, מקבלת את חוקת הגשר ומקרא של הדלתות,
ונכנסת רק לדלת שהעבודה דורשת; ההקשר מוזרק לפי המיקום. שמוליק מתחזק (תמצות, עדכניות, שיוך כללים) ומונחה ב-agent/home/SHMULIK-CONTEXT.md.

  agent/home/context/nodes.json      העץ: מקרא, תוכן עניינים, תקציב וניתוב שיחות
  agent/home/context/rule_map.json   שיוך כל כלל מ-bridge_rules.md לצומת ולשכבה (0 חוקה · 1 בסיס · 2 תחום · 3 מסדרון), לפי מפתח של הכותרת
  agent/home/bridge_rules.md         מקור האמת של נוסח הכללים (לא משתנה כאן)

    python tools/pyenv.py run tools/context_nodes.py legend                  המקרא של חדר הקבלה וכל הדלתות
    python tools/pyenv.py run tools/context_nodes.py assemble <צומת> [...]   ההקשר המוזרק למי שנכנס לצמתים האלה (חדר הקבלה תמיד)
    python tools/pyenv.py run tools/context_nodes.py route <jid>             ההקשר של שיחה לפי הניתוב ב-nodes.json
    python tools/pyenv.py run tools/context_nodes.py report                  גודל לכל ניתוב מול הקובץ המלא
    python tools/pyenv.py run tools/context_nodes.py lint                    כלל בלי צומת, מפתח יתום, חריגה מתקציב, צומת בלי מקרא
    python tools/pyenv.py run tools/context_nodes.py init-map                כותב rule_map.json ראשוני מהשיוך שבקוד (פעם אחת; אחר כך הקובץ הוא המקור)
סדר בתוך ההזרקה: שכבה 0 ← 1 ← 2 ← 3 (נמוך = עליון; בסתירה הנמוך גובר); צומת עם replaces מסיר את הכלל הקודם שהוא מחליף."""
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
import rules_tidy as rt  # noqa: E402

CTX = ROOT + "/agent/home/context"
NODES = CTX + "/nodes.json"
MAP = CTX + "/rule_map.json"
TIER_NAME = {0: "חוקת הגשר", 1: "כללי מערכת בסיסיים", 2: "כללי תחום", 3: "כללי מסדרון"}

# השיוך הראשוני (לפי מספרי כללים בסידור הנוכחי): "reception" = חדר הקבלה. אחרי init-map הקובץ rule_map.json הוא המקור.
ASSIGN = {
    # חוקה (שכבה 0, חדר קבלה)
    **{r: ("reception", 0) for r in "R002 R004 R007 R009 R012 R016 R018 R023 R030 R034".split()},
    # כללי מערכת בסיסיים (שכבה 1, חדר קבלה)
    **{r: ("reception", 1) for r in "R001 R003 R005 R008 R014 R019 R020 R021 R027 R029 R054 R060 R061 R069 R074 R077".split()},
    # תקשורת
    **{r: ("comms/drafts", 3) for r in "R011 R032 R064 R065 R066 R072 R073".split()},
    "R031": ("comms/identity", 3),
    **{r: ("comms/style", 3) for r in "R006 R062 R063 R067".split()},
    **{r: ("comms/mail-sms", 3) for r in "R035 R050 R068".split()},
    # תשתית ופיתוח
    **{r: ("infra/hosting", 3) for r in "R013 R015 R017 R051 R055 R056".split()},
    **{r: ("infra/build-release", 3) for r in "R010 R049 R053".split()},
    **{r: ("infra/sessions-git", 3) for r in "R022 R028 R052".split()},
    **{r: ("infra/dashboard", 3) for r in "R057 R058 R059".split()},
    **{r: ("infra/tools-qa", 3) for r in "R075 R076 R078".split()},
    # מקטע D
    **{r: ("ops-4md/food", 3) for r in "R038 R040 R044 R047".split()},
    **{r: ("ops-4md/daily-report", 3) for r in "R039 R042 R043".split()},
    "R046": ("ops-4md/rooms", 3),
    **{r: ("ops-4md/general", 3) for r in "R036 R037 R041 R045 R048".split()},
    # אוטומציות, לוג
    **{r: ("automations", 3) for r in "R025 R026 R070 R071".split()},
    **{r: ("log", 3) for r in "R024 R033".split()},
}
ALSO = {"R025": ["log"]}  # כלל שחי גם בצומת נוסף


def key_of(title):
    """מפתח יציב לכלל: תחילת הכותרת בלי ההערה בסוגריים (מספרי R משתנים בכל סידור מחדש)."""
    t = re.sub(r"\s*\(.*$", "", title).strip(" :*")
    return hashlib.sha1(t.encode("utf-8")).hexdigest()[:10] + " " + t[:40]


def load():
    nodes = json.load(open(NODES, encoding="utf-8"))
    rmap = json.load(open(MAP, encoding="utf-8")) if os.path.exists(MAP) else {}
    return nodes, rmap


def rules_by_key():
    return {key_of(r["title"]): r for r in rt.parse()}


def init_map():
    _, rules, _ = rt.build()
    out = {}
    for r in rules:
        a = ASSIGN.get(r["id"])
        if not a:
            continue
        out[key_of(r["title"])] = {"node": a[0], "tier": a[1], "also": ALSO.get(r["id"], []), "id_at_creation": r["id"], "title": r["title"].split("(")[0].strip(" :*")[:70]}
    os.makedirs(CTX, exist_ok=True)
    json.dump(out, open(MAP, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return len(out)


def path_nodes(nodes, name):
    """הצומת ואבותיו עד חדר הקבלה (בלי חדר הקבלה): למשל comms/drafts ← comms."""
    out = []
    while name and name != "reception":
        out.append(name)
        name = nodes["nodes"].get(name, {}).get("parent")
    return list(reversed(out))


def legend(nodes):
    """מקרא חדר הקבלה: כותרות והסברים בלבד, בלי לטעון דבר. הדלתות, ושורה אחת על ארגז הכלים (הרשימה המלאה של הכלים נמצאת בחדר הכלים, לא כאן)."""
    L = [f"## {nodes['reception']['title']}", nodes["reception"]["legend"], "", "הדלתות:"]
    for k, v in nodes["nodes"].items():
        L.append("  " * k.count("/") + f"- {k} · {v['title']}: {v['legend']}")
    L += ["", "ארגז הכלים של הגשר עשיר ופעיל כבר: כלי MCP, סקריפטים, חיבורים למחשבים ולטלפון, פקודות שמורות ואוטומציות, וכל פעולה שהתבצעה נשארת כסקריפט שאפשר להריץ בלי בינה (bridge_run). "
          "אם הבקשה דורשת כלי: נכנסים לחדר הכלים (tools-room), טוענים את המקרא וההסבר הקצר, בוחרים כלי וטוענים אותו, ורק אז משתמשים. כלי שהתברר שאינו מתאים: משחררים אותו ולא מפעילים בכל מחיר."]
    L += ["", "ארבעת חלקי כל מסדרון: " + " · ".join(nodes["four_parts"]) + ". החוקים נטענים בכניסה; הכלים, הקבצים וההקשרים בתוכן העניינים של החדר."]
    return "\n".join(L)


def assemble(names):
    """ההקשר המוזרק: חדר הקבלה (חוקה, כללי בסיס, מקרא) + הכללים של הצמתים שנכנסים אליהם, לפי שכבה."""
    nodes, rmap = load()
    rules = rules_by_key()
    want = ["reception"]
    extra = []
    for n in names:
        if n == "tools-room" or n.startswith("tools-room:"):  # חדר הכלים: הקטגוריות, או שורה לכל כלי בקטגוריה
            import tools_catalog
            extra.append(tools_catalog.room(n.split(":", 1)[1] if ":" in n else None))
            continue
        if n.startswith("tool-doc:"):  # טעינת כלי אחד: התיעוד המלא
            import tools_catalog
            extra.append(tools_catalog.load(n[9:]))
            continue
        if n.startswith("tool:"):  # כרטיס כלי: הכללים של הכלי בלבד, בלי מסדרון
            want.append(n)
            continue
        for p in path_nodes(nodes, n):
            if p not in want:
                want.append(p)
    pick = []
    for k, m in rmap.items():
        if k not in rules:
            continue
        if m["node"] in want or any(a in want for a in m.get("also", [])):
            pick.append((m["tier"], want.index(m["node"]) if m["node"] in want else 99, rules[k], m.get("digest")))
    pick.sort(key=lambda x: (x[0], x[1]))
    out, cur = [legend(nodes), ""], None
    full_base = "base-details" in want  # פירוט כללי הבסיס: בחדר הקבלה רק תקציר, והנוסח המלא נטען כשנכנסים לדלת הזו
    for tier, _, r, dg in pick:
        if tier != cur:
            out.append(f"\n### שכבה {tier}: {TIER_NAME.get(tier, '')}")
            cur = tier
        out.append(dg if (dg and not full_base) else (r["raw"][0] if len(r["raw"]) == 1 else "\n".join(r["raw"])))
    return "\n".join(out + extra)


def size_of(names):
    return len(assemble(names))


def lint():
    nodes, rmap = load()
    rules = rules_by_key()
    out = []
    for k, r in rules.items():
        if k not in rmap:
            out.append(f"כלל בלי צומת: {r['title'][:70]}")
    for k, m in rmap.items():
        if k not in rules:
            out.append(f"מפתח יתום (הכלל נמחק או שונה שמו): {m.get('title')}")
        ok = m["node"] == "reception" or m["node"] in nodes["nodes"] or (m["node"].startswith("tool:") and m["node"][5:] in nodes.get("tools", {}))
        if not ok:
            out.append(f"צומת לא קיים: {m['node']} ({m.get('title')})")
    for n, v in nodes["nodes"].items():
        if not v.get("legend"):
            out.append(f"צומת בלי מקרא: {n}")
        if v.get("parent") != "reception" and v.get("parent") not in nodes["nodes"]:
            out.append(f"הורה לא קיים לצומת {n}")
        used = sum(len(rules[k]["title"]) + len(rules[k]["body"]) for k, m in rmap.items() if k in rules and m["node"] == n)
        if used > v.get("budget_chars", 10 ** 9):
            out.append(f"חריגה מתקציב ב-{n}: {used} מתוך {v['budget_chars']}")
        if v.get("toc") and not os.path.exists(os.path.join(ROOT, v["toc"])):
            out.append(f"תוכן העניינים של {n} לא קיים: {v['toc']}")
    for tid, v in nodes.get("tools", {}).items():
        used = sum(len(rules[k]["title"]) + len(rules[k]["body"]) for k, m in rmap.items() if k in rules and m["node"] == "tool:" + tid)
        if used > v.get("budget_chars", 10 ** 9):
            out.append(f"חריגה מתקציב בכלי {tid}: {used} מתוך {v['budget_chars']}")
        if not os.path.exists(os.path.join(ROOT, v["toc"])):
            out.append(f"תוכן העניינים של הכלי {tid} לא קיים: {v['toc']}")
    rec = sum(len(rules[k]["title"]) + len(rules[k]["body"]) for k, m in rmap.items() if k in rules and m["node"] == "reception")
    if rec > nodes["reception"].get("budget_chars", 10 ** 9):
        out.append(f"חריגה מתקציב בחדר הקבלה: {rec} מתוך {nodes['reception']['budget_chars']}")
    return out


def report():
    nodes, _ = load()
    full = len(open(rt.SRC, encoding="utf-8").read())
    rows = [("הקובץ המלא היום (כל שיחה)", full)]
    rows.append(("חדר קבלה בלבד", size_of([])))
    for jid, r in nodes["routes"].items():
        rows.append((f"{r['name']} ← {', '.join(r['enter'])}", size_of(r["enter"])))
    return rows


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:] or ["report"]
    nodes, _ = load()
    if a[0] == "legend":
        print(legend(nodes))
    elif a[0] == "assemble":
        print(assemble(a[1:]))
    elif a[0] == "route":
        print(assemble(nodes["routes"][a[1]]["enter"]))
    elif a[0] == "report":
        full = None
        for name, n in report():
            full = full or n
            print(f"{n:6} תווים ({round(n / full * 100):3}% מהמלא) | {name}")
    elif a[0] == "lint":
        f = lint()
        print(json.dumps({"findings": len(f)}, ensure_ascii=False))
        print("\n".join(f))
    elif a[0] == "init-map":
        print("נכתבו", init_map(), "שיוכים")
