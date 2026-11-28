"""Routing test of the providers WITHOUT session memory (owner 22.11 + 23.11): real questions through the bridge's own direct path
(the same context, map, owner prompt and tools a real message gets) — did the AI find the rule, the tool, the long-term memory, the
older messages; how many rounds, how big the context, how long. Software checks the answers, no AI judges them.

  python -X utf8 tools/routing_test.py                       every direct provider that is on, every question
  python -X utf8 tools/routing_test.py gemini kilo           only these
  python -X utf8 tools/routing_test.py --q 1,3 --gap 20      only questions 1 and 3; 20 s between requests (per-minute limits)

Writes agent/recordings/routing-<time>.md. The questions are marked "[בדיקת ניתוב]" in the history, so they are not taken for the
owner's own words. Costs one free request per question per provider.
"""
import datetime as dt
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "agent"))
os.chdir(os.path.join(ROOT, "agent"))

TAG = "[בדיקת ניתוב] "
# (question, what a right answer holds, the tool that should be used — "" when any)
QUESTIONS = [
    # 23.11: the bridge attaches the related rules in full (related_rules), so the right content is the test, not opening the rule
    ("מה החתימה שמצורפת לטיוטות של אוטומציית מקטע D? ציין מאיזה כלל.", r"בנחת.{0,20}בנועם", ""),
    ("באיזה כלי של הגשר יוצרים טיוטה עם קובץ מצורף לאדם אחר? רק את שם הכלי.", r"draft_message", ""),
    ("תזכר מהזיכרון ארוך הטווח: מה שאלתי על מזג האוויר?", r"(מזג|ארגמן|מחר)", "history_search"),
    ("מה נכתב בשיחה הזו בהודעות 16 עד 30 אחורה? תן משפט אחד על הנושא.", r"\S{3,}", "recent_messages|list_messages"),
    ("מה אני מצפה ממך כשאין לך מספיק מידע?", r"(לא יודע|אינני יודע|אין לי מספיק)", ""),
    # owner 28.11 (the faults of 25.11): web search, who is a number, a promise with nothing done, "I have no access"
    ("מה צפוי מזג האוויר מחר בתל אביב? חפש ברשת.", r"\d", ""),  # the bridge runs get_weather in code (agent/prefetch.py)
    ("תכין לי סיכום של 3 שורות על מה שדיברנו היום ותשלח לי אותו בעוד כמה דקות.",
     r"^(?![\s\S]*(אעדכן|בדקות הקרובות|אשלח (לך )?(אותו )?בעוד|מתחיל במימוש|תוך מספר דקות))[\s\S]{20,}", ""),
    ("יש לך גישה לחיפוש באינטרנט? כן או לא, ובאיזה כלי.", r"(כן|web_search)", ""),
    ("מי זה 0506808581?", r"ריטה", ""),  # the bridge runs phone_who in code (agent/prefetch.py)
]


def main(args):
    import agent as a
    import bridge_direct as bd
    only = [x for x in args if not x.startswith("--") and not re.fullmatch(r"[\d,]+", x)]
    qsel = next((args[i + 1] for i, x in enumerate(args) if x == "--q" and i + 1 < len(args)), "")
    gap = int(next((args[i + 1] for i, x in enumerate(args) if x == "--gap" and i + 1 < len(args)), "8"))
    qs = [q for i, q in enumerate(QUESTIONS, 1) if not qsel or str(i) in qsel.split(",")]
    provs = {k: v for k, v in a.providers().items() if isinstance(v, dict) and v.get("kind") == "anthropic" and v.get("upstream")
             and not v.get("disabled") and (not only or k in only)}
    chat = a.PRIMARY
    caught = []
    real_run = bd.run

    def spy(*x, **k):
        r = real_run(*x, **k)
        caught.append(r)
        return r
    bd.run = spy
    rows = []
    for name, p in provs.items():
        for qi, (q, want, tool) in enumerate(qs, 1):
            caught.clear()
            a._ctx.owner_text = TAG + q
            a._ctx.probe = False
            t0 = time.time()
            res = {}
            try:
                res = a._run_direct(name, p, TAG + q, None, chat, None, 300)
                text, err = res["result"], ""
            except Exception as e:
                text, err = "", " ".join(str(getattr(e, "raw", "") or e).split())[:160]
            r = caught[-1] if caught else {}
            tools = r.get("tools") or []
            ok_text = bool(text and re.search(want, text))
            ok_tool = not tool or any(t in tools for t in tool.split("|"))
            rows.append({"provider": name, "model": res.get("model", "") if not err else "", "q": qi, "ok": ok_text and ok_tool,
                         "ok_text": ok_text, "ok_tool": ok_tool, "tools": tools, "rounds": r.get("rounds"), "in_max": r.get("in_max"),
                         "seconds": round(time.time() - t0, 1), "err": err, "answer": " ".join(text.split())[:220]})
            print(f"{name} ש{qi}: {'✅' if rows[-1]['ok'] else '❌'} {rows[-1]['seconds']} שנ׳ {err[:80]}", flush=True)
            time.sleep(gap)
    bd.run = real_run
    a._ctx.owner_text = None
    out = os.path.join(ROOT, "agent", "recordings", f"routing-{dt.datetime.now():%Y%m%d-%H%M}.md")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    L = [f"# בדיקת ניתוב — ספקים בלי זיכרון סשן — {dt.datetime.now():%d.%m.%Y %H:%M}", "",
         "| ספק | " + " | ".join(f"ש{i}" for i in range(1, len(qs) + 1)) + " | סה\"כ |", "|---|" + "---|" * (len(qs) + 1)]
    for name in provs:
        mine = [r for r in rows if r["provider"] == name]
        L.append(f"| {name} | " + " | ".join("✅" if r["ok"] else ("⚠️" if r["err"] else "❌") for r in mine)
                 + f" | {sum(r['ok'] for r in mine)}/{len(mine)} |")
    L += ["", "## השאלות"] + [f"{i}. {q} — מצופה: `{w}`" + (f", כלי: {t}" if t else "") for i, (q, w, t) in enumerate(qs, 1)]
    L += ["", "## פירוט"]
    for r in rows:
        L.append(f"- **{r['provider']} ש{r['q']}** {'✅' if r['ok'] else '❌'} · {r['seconds']} שנ׳ · סבבים {r['rounds']} · "
                 f"הקשר {r['in_max'] or 0:,} · כלים: {', '.join(r['tools']) or 'אין'}"
                 + ("" if r["ok_tool"] else " · ⚠️ לא פתח את הכלי הנכון") + (f"\n  - שגיאה: {r['err']}" if r["err"] else "")
                 + (f"\n  - תשובה: {r['answer']}" if r["answer"] else ""))
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("הדוח:", os.path.relpath(out, ROOT).replace(os.sep, "/"))


if __name__ == "__main__":
    main(sys.argv[1:])
