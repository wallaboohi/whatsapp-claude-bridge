"""כפתור הפעלה לאוטומציה, בלי בינה ובלי טעינת כלי (יקיר 28.11: "אוטומציה היא כלי; אחרי פעולה אחת נוצר סקריפט שיעתיק, יגנרט ויבצע הכל").
הסקריפט מסמן ב-agent.db (kv run_now) איזו משימה מתוזמנת להריץ; המתזמן של הגשר מריץ אותה פעם אחת דרך התור האיטי, כולל שליחת ההודעות וסגירת הפעולה, והסיכום
נכנס ליומן הגשר כמו בריצה רגילה. עובד אחרי שהגשר הופעל מחדש עם הקוד החדש (/ה).

    python tools/pyenv.py run tools/automation_run.py run <שם משימה>      מסמן להרצה מיידית
    python tools/pyenv.py run tools/automation_run.py history [שם]         ריצות אחרונות (agent/home/context/automation_runs.jsonl)"""
import json
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
DB = ROOT + "/agent/agent.db"
RUNS = ROOT + "/agent/home/context/automation_runs.jsonl"


def run(name, force=False):
    """force: גם אם המשימה כבר רצה היום (ברירת מחדל: לא, כדי לא לשלוח פעמיים)."""
    c = sqlite3.connect(DB, timeout=30)
    c.execute("INSERT INTO kv (k, v) VALUES ('run_now', ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v", (name + ("!force" if force else ""),))
    c.commit()
    c.close()
    return f"סומן להרצה: {name}. המתזמן יריץ אותה בדקה הקרובה (רק משימות מתוזמנות: daily או תוסף)."


def history(name=None, n=10):
    rows = [json.loads(x) for x in open(RUNS, encoding="utf-8")] if os.path.exists(RUNS) else []
    return [r for r in rows if not name or r["name"] == name][-n:]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if a[:1] == ["run"] and len(a) > 1:
        print(run(a[1], "--force" in a))
    elif a[:1] == ["history"]:
        for r in history(a[1] if len(a) > 1 else None):
            print(f"{r['at']} {r['name']}: נשלחו {r['sent']} · טיוטות {r['drafts']} · נכשלו {r['failed']}")
    else:
        print(__doc__)
