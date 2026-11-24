"""הקשרי אייקונים (יקיר 24.11.2026) — כלי אחד לכל מי שעובד על הגשר: איזה אייקון מתאים להקשר, מה ההקשרים של אייקון, והוספת הקשר.
המקור: agent/emoji_legend.json (בסיס) + agent/emoji_contexts_extra.json (תוספות; כאן מוסיפים) — אותם קבצים שהגשר טוען ב-emoji_icons.py.
הרצה: python -X utf8 tools/emoji_contexts.py <פקודה>
  for <תיאור> [-n 5]    : אילו אייקונים מתאימים לתיאור (כמו שהודעת המצב בוחרת: state_he.icon_for)
  show <אייקון>          : כל ההקשרים המוכרים לאייקון
  word <מילה>            : אילו אייקונים מכילים את המילה
  add <אייקון> <מילים..> : מוסיף הקשרים ל-emoji_contexts_extra.json (נטען בהפעלה הבאה של הסוכן)
  stats                  : כמה אייקונים והקשרים
הוספה לא נוגעת ב-emoji_legend.json; הקשר חדש נכנס לפעולה אחרי הפעלה מחדש של הסוכן (רק יקיר מפעיל).
"""
import json
import sys
from pathlib import Path

AGENT = Path(__file__).resolve().parent.parent / "agent"
sys.path.insert(0, str(AGENT))
EXTRA = AGENT / "emoji_contexts_extra.json"


def main(argv):
    import emoji_icons as E
    if not argv:
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "for" and rest:
        n = 5
        if "-n" in rest:
            i = rest.index("-n")
            n = int(rest[i + 1])
            rest = rest[:i] + rest[i + 2:]
        for emo in E.by_description(" ".join(rest), n=n):
            print(emo, "·", ", ".join(E.LEGEND.get(emo, [])[:12]))
    elif cmd == "show" and rest:
        ws = E.LEGEND.get(rest[0])
        print(rest[0], "·", ", ".join(ws) if ws else "לא נמצא")
    elif cmd == "word" and rest:
        w = set(E.candidates(rest[0]))
        hits = [e for e, ws in E.LEGEND.items() if w & set(ws)]
        print(" ".join(hits[:60]) or "לא נמצא", f"({len(hits)})")
    elif cmd == "add" and len(rest) >= 2:
        emo, words = rest[0], rest[1:]
        if not E.is_emoji(emo):
            print("הפרמטר הראשון חייב להיות אייקון")
            return 1
        d = json.loads(EXTRA.read_text(encoding="utf-8"))
        cur = d.setdefault(emo, [])
        added = [w for w in words if w not in cur]
        cur.extend(added)
        EXTRA.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"נוספו ל-{emo}: {', '.join(added) or 'כבר היו'} (בתוקף אחרי הפעלה מחדש של הסוכן)")
    elif cmd == "stats":
        print(f"{len(E.LEGEND)} אייקונים, {sum(len(v) for v in E.LEGEND.values())} הקשרים; תוספות ידניות: "
              f"{len(json.loads(EXTRA.read_text(encoding='utf-8')))} אייקונים")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
