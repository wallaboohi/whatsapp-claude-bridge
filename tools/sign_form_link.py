"""קישור לטופס החתמת ציוד עם כל פרטי העובד שידועים לנו (יקיר 24.11.2026, לכל טופס שיוצא מהגשר).

שימוש (מהנייח בלבד; שינוי באתר הוא קומיט ודחיפה ל-GitHub Pages):
  uv run -q --no-project python -I -X utf8 <<YB_HOME_FWD>>/whatsapp-mcp/tools/sign_form_link.py \
      --phone 0584444452 --name "יהונתן אביטבול" --role "מפנה" [--team ..] [--tz ..] [--suit ..] [--publish]

- כותב/ממזג את `ppe-tracker/site/p/ph_<טלפון בינלאומי>.json` (n, r, team, phone, tz, suit). הטופס טוען אותו לפי `#to=<טלפון>`.
- כל פרט שידוע חייב להיכנס; מה שלא ידוע ימולא על ידי העובד. הקובץ ממוזג, לא נדרס.
- בלי --publish: רק כותב מקומית. עם --publish: קומיט + push ל-origin (GitHub Pages, עד כמה דקות).
- תיקון בקובץ שכבר פורסם: עורכים ישירות את הקובץ הזה (או מריצים שוב עם הפרטים המתוקנים) ופורסמים; אין צורך בטיוטה נוספת.
- מדפיס את הקישור המלא.
"""
import argparse
import json
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path

SITE = Path("<<YB_HOME_FWD>>/ppe-tracker/site")
BASE = "https://wallaboohi.github.io/ppe-form/"


def intl(phone: str) -> str:
    d = re.sub(r"\D", "", phone)
    if d.startswith("972"):
        return d
    if d.startswith("0"):
        return "972" + d[1:]
    return d


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phone", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--role")
    ap.add_argument("--team")
    ap.add_argument("--tz")
    ap.add_argument("--suit")
    ap.add_argument("--publish", action="store_true")
    a = ap.parse_args()
    num = intl(a.phone)
    f = SITE / "p" / f"ph_{num}.json"
    cur = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    cur["n"] = a.name
    cur["phone"] = "0" + num[3:] if num.startswith("972") else a.phone
    for k, v in (("r", a.role), ("team", a.team), ("tz", a.tz), ("suit", a.suit)):
        if v:
            cur[k] = v
    f.write_text(json.dumps(cur, ensure_ascii=False), encoding="utf-8")
    print("נכתב:", f, json.dumps(cur, ensure_ascii=False))
    if a.publish:
        def git(*x):
            return subprocess.run(["git", "-C", str(SITE), *x], capture_output=True, text=True, encoding="utf-8")
        git("add", str(f))
        r = git("commit", "-m", f"Details for #to={num} form: {a.name}")
        print(r.stdout.strip() or r.stderr.strip())
        r = git("push", "origin", "HEAD:main")
        print("push:", "ok" if r.returncode == 0 else r.stderr.strip())
    print("קישור:", f"{BASE}#to={num}&tn={urllib.parse.quote(a.name)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
