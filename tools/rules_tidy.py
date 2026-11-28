"""Puts the bridge's rule file in order WITHOUT changing a word of any rule (owner 28.11: "יש בלאגן ותוהו ובוהו; יש יכולת שיודעת לסדר?").

Pure code, no AI: it only moves and breaks lines, so nothing can be lost or reworded — `--check` proves it (every rule's words, in order, are the same as in the source).
  1. every rule gets an id (R001...), its title and date on one line, and its sentences on separate lines (a long run-on paragraph becomes a short list);
  2. rules are grouped by topic (the keyword table below, the same one as in RULES-PROPOSAL) and sorted by date inside a group, oldest first;
  3. at the top: a table of contents (topic -> rule titles) and a list of SUSPECTED DUPLICATES / OVERLAPS (rules whose titles share most of their words) so the owner decides what to merge;
  4. a rule that a later one names as overriding it (the words "גובר על", "מחליף את", "מבטל את") is flagged next to both.

    python tools/pyenv.py run tools/rules_tidy.py [out.txt]      default: the Desktop file "חוקי-הגשר-מסודר.txt"
    python tools/pyenv.py run tools/rules_tidy.py --check          verifies the output against bridge_rules.md word by word
"""
import datetime as dt
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
SRC = ROOT + "/agent/home/bridge_rules.md"
DESK = os.path.join(os.path.expanduser("~"), "Desktop", "חוקי-הגשר-מסודר.txt")
CATS = [("מקטע D (האוכל, הדוח היומי, דולב, 4M)", r"מקטע D|הזמנת האוכל|דולב|4M|בר נוי|מקטע"),
        ("אירוח, מחשבים, הפעלה מחדש וגרסאות", r"הפעלה מחדש|מחשב|לפטופ|נייח|סוויצ|hub|GitHub|בניית|בנייה|מיזוג|סשנים מקבילים|העתקה בין|גרסה|ADB|טלפון"),
        ("לוח הבקרה והממשק", r"לוח|ממשק|רכיב חדש|חלון"),
        ("הודעות: טיוטות, אישורים, שמות, מראה", r"טיוטה|אישור|SMS|מראה|שמות|הודעה|נוסח|סקר|פוש|אייקונ|תמלול|קבוצ|היסטוריה|דוח"),
        ("כלים, חיפוש, קוד ובדיקות", r"כלי|ארגז|נתיב|קריאה|חיפוש|בדיקה|מתקנים|באג|מכסה|ספק|אוטומציה")]
CORE = "ליבה — חלים תמיד על כל בינה"
ORDER = [CORE] + [c[0] for c in CATS]
DATE = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})")
OVERRIDE = re.compile(r"גובר על|מחליף את|מבטל את|מחליף כלל|במקום הכלל")


def parse():
    rules, cur = [], None
    for line in open(SRC, encoding="utf-8").read().split("\n"):
        if line.startswith("- *"):
            cur = [line.rstrip()]
            rules.append(cur)
        elif cur is not None and line.strip():
            cur.append(line.rstrip())
    out = []
    for r in rules:
        m = re.match(r"- \*(.+?)\*:?\s*(.*)", r[0], re.S)
        title, rest = (m.group(1), m.group(2)) if m else (r[0][2:60], "")
        body = " ".join([rest] + [x.strip() for x in r[1:]]).strip()
        d = DATE.search(title)
        date = dt.date(int(d.group(3)), int(d.group(2)), int(d.group(1))) if d else dt.date(2026, 1, 1)
        out.append({"title": title, "body": body, "date": date, "raw": r})
    return out


def topic(r):
    for name, rx in CATS:
        if re.search(rx, r["title"]) and not (name != CATS[0][0] and re.search(r"כלל בסיס לכל הגשר", r["title"])):
            return name
    return CORE


def sentences(body):
    """Line breaks only: after a full stop / colon / semicolon followed by a space, and before numbered items. Joining the lines with a space gives the body back."""
    s = re.sub(r"(?<=[.!?:;])\s+", "\n", body)
    s = re.sub(r"\s+(?=\(\d+\)\s)", "\n", s)
    return [x.strip() for x in s.split("\n") if x.strip()]


def words(t):
    return [w for w in re.findall(r"[\w֐-׿]+", t)]


def similar(a, b):
    A, B = set(words(a["title"].split("(")[0])), set(words(b["title"].split("(")[0]))  # the rule's own name, not the "(who, date, applies to...)" part
    return len(A & B) / max(1, min(len(A), len(B))) if min(len(A), len(B)) >= 3 else 0


def build():
    rules = parse()
    groups = {k: [] for k in ORDER}
    for r in rules:
        groups[topic(r)].append(r)
    n = 0
    for k in ORDER:
        groups[k].sort(key=lambda r: r["date"])
        for r in groups[k]:
            n += 1
            r["id"] = f"R{n:03d}"
    L = ["חוקי הגשר — מסודר (נוצר אוטומטית ע\"י tools/rules_tidy.py ב-" + dt.date.today().strftime("%d.%m.%Y") + ")", "=" * 72,
         "לא שונתה אף מילה בשום כלל: רק סדר, חלוקה לשורות וכותרות (הוכחה: `rules_tidy.py --check`).", "",
         "איך לערוך: זה קובץ טקסט. אפשר לשנות ניסוח, למחוק, להעביר בין נושאים או להוסיף כלל חדש (שורת [R...] ואחריה הטקסט). שורה שמתחילה ב-## היא הערה.", ""]
    L += ["## תוכן עניינים", ""]
    for k in ORDER:
        L.append(f"### {k} ({len(groups[k])})")
        L += [f"  {r['id']} · {r['title'][:90]}" for r in groups[k]]
        L.append("")
    dup = []
    for i, a in enumerate(rules):
        for b in rules[i + 1:]:
            if similar(a, b) >= 0.6:
                dup.append((a, b))
    L += ["## חשד לכפילות או חפיפה (להחליט: לאחד / להשאיר / לבטל אחד)", ""]
    L += [f"  {a['id']} ↔ {b['id']}: «{a['title'][:55]}» / «{b['title'][:55]}»" for a, b in dup] or ["  לא נמצאו"]
    ov = [r for r in rules if OVERRIDE.search(r["body"]) or OVERRIDE.search(r["title"])]
    L += ["", "## כללים שמצהירים שהם גוברים על כלל אחר או מחליפים אותו (לבדוק מי תקף)", ""]
    L += [f"  {r['id']}: {r['title'][:90]}" for r in ov] or ["  לא נמצאו"]
    for k in ORDER:
        L += ["", "#" * 72, f"## {k}", "#" * 72]
        for r in groups[k]:
            L += ["", f"[{r['id']}] {r['title']}"] + [f"    {s}" for s in sentences(r["body"])]
    return "\n".join(L) + "\n", rules, groups


def check(out):
    txt = open(out, encoding="utf-8-sig").read()
    rules = parse()
    lost = []
    for r in rules:
        want = words(r["title"] + " " + r["body"])
        m = re.search(r"\[R\d+\] " + re.escape(r["title"][:30]) + r"(.*?)(?=\n\[R\d+\]|\n#{20,}|\Z)", txt, re.S)
        got = words(r["title"] + " " + (m.group(0).split("\n", 1)[1] if m and "\n" in m.group(0) else "")) if m else []
        if want != got:
            lost.append(r["title"][:50])
    return lost


if __name__ == "__main__":
    a = sys.argv[1:]
    out = next((x for x in a if not x.startswith("--")), DESK)
    if "--check" in a:
        bad = check(out)
        print("OK: every rule has exactly the same words" if not bad else f"DIFFERENT in {len(bad)}: {bad[:5]}")
    else:
        text, rules, groups = build()
        open(out, "w", encoding="utf-8-sig", newline="\r\n").write(text)
        print(f"{len(rules)} rules -> {out}; per topic: " + ", ".join(f"{k[:12]}={len(v)}" for k, v in groups.items()))
