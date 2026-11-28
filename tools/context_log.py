"""יומני עבודה וחדר הסשנים של עץ ההקשרים (יקיר 28.11).

  * יומן העבודה של ספק: כשספק משחרר הקשר הוא כותב בשפתו המקוצרת ראשי פרקים (באילו חדרים היה, מה ניסה, מה הצליח ומה לא). ההקשר משתחרר, ההיסטוריה נשארת
    ונטענת מחדש בכל כניסה לצומת, ולכן הספק זוכר מה עשה.
  * חדר הקשרי הסשנים: סשנים ששמוליק נתן להם שמות (sessions_index.json), לחיפוש נושא או לשליפת מידע מסשן אחר.
  * יומן האירועים (context_log.jsonl): כל כניסה, יציאה, טעינת כלי ושחרורו, הערות ותקלות; לאבחון ולפיקוח על שמוליק.

    python tools/pyenv.py run tools/context_log.py enter <סשן> <צומת>
    python tools/pyenv.py run tools/context_log.py leave <סשן> <צומת> "<ראשי פרקים>" [ok|failed|wrong-tool]
    python tools/pyenv.py run tools/context_log.py history <סשן>
    python tools/pyenv.py run tools/context_log.py sessions
    python tools/pyenv.py run tools/context_log.py note "<הערה או תקלה>" [kind]"""
import datetime as dt
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
CTX = ROOT + "/agent/home/context"
SESS = CTX + "/sessions"
SESS_INDEX = CTX + "/sessions_index.json"
CTX_LOG = CTX + "/context_log.jsonl"
NL = chr(10)


def log(kind, **kw):
    os.makedirs(CTX, exist_ok=True)
    with open(CTX_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": dt.datetime.now().isoformat(timespec="seconds"), "kind": kind, **kw}, ensure_ascii=False) + NL)


def work_log(session, line=None, node=None, outcome=None):
    os.makedirs(SESS, exist_ok=True)
    p = f"{SESS}/{session}.jsonl"
    if line is not None:
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": dt.datetime.now().strftime("%H:%M"), "node": node, "outcome": outcome, "note": line[:300]}, ensure_ascii=False) + NL)
    return [json.loads(x) for x in open(p, encoding="utf-8")] if os.path.exists(p) else []


def fmt(h):
    return f"[{h['at']}] {h.get('node') or ''}: {h['note']} ({h.get('outcome') or ''})"


def enter(session, name):
    """הקשר הצומת ויומן העבודה של הספק עד כה (הוא זוכר גם אחרי שחרור הקשר קודם)."""
    import context_nodes as cn
    txt = cn.assemble([name])
    hist = work_log(session)
    log("enter", session=session, node=name, chars=len(txt))
    head = NL.join(fmt(h) for h in hist[-12:]) if hist else "(אין עדיין יומן עבודה)"
    return "### יומן העבודה שלך עד עכשיו" + NL + head + NL + NL + txt


def leave(session, name, summary, outcome="ok"):
    """outcome: ok | failed | wrong-tool (כלי שהתברר שאינו מתאים: משחררים ולא מפעילים בכל מחיר)."""
    work_log(session, summary, name, outcome)
    log("leave", session=session, node=name, outcome=outcome)
    return f"שוחרר {name}; נרשם ביומן העבודה."


def sessions():
    idx = json.load(open(SESS_INDEX, encoding="utf-8")) if os.path.exists(SESS_INDEX) else {}
    names = {os.path.basename(f)[:-6] for f in (os.listdir(SESS) if os.path.isdir(SESS) else []) if f.endswith(".jsonl")}
    out = []
    for sid in sorted(set(idx) | names):
        last = work_log(sid)[-1:]
        out.append(f"- {sid} · {idx.get(sid, {}).get('name', '(בלי שם, שמוליק ייתן)')} · {idx.get(sid, {}).get('topic', '')}" + (f" · אחרון: {last[0]['note']}" if last else ""))
    return NL.join(out) or "(אין סשנים רשומים)"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == "enter":
        print(enter(a[1], a[2]))
    elif a[0] == "leave":
        print(leave(a[1], a[2], a[3], a[4] if len(a) > 4 else "ok"))
    elif a[0] == "history":
        print(NL.join(fmt(h) for h in work_log(a[1])) or "(ריק)")
    elif a[0] == "sessions":
        print(sessions())
    elif a[0] == "note":
        log(a[2] if len(a) > 2 else "note", text=a[1])
        print("נרשם ביומן האירועים")
