# פרסום ואיסוף — EOD 1+2+3 מקטע D (בטא 1.0)

## הזרימה שביקש יקיר
1. מפרסמים קובץ מבחן לענן (כמו טופס החתימה של חליפות במקטע D) — הקישור פתוח וממתין לנבחן.
2. הנבחן ממלא ומגיש.
3. התוצאה נשמרת/מועתקת למאגר המקומי במחשב של יקיר.
4. הקישור נסגר באינטרנט.

## רכיבים
- `publish_exam.py` — מזריק `SUBMIT_ENDPOINT` ו-`EXAM_META`, כותב קובץ HTML לתיקיית repo שמפורסמת ל-GitHub Pages, עושה commit+push.
- `collect_exam.py` — שומר תוצאות JSON ל-`research/eod-course/results/YYYY-MM-DD/`, מעדכן `course/data/toc-results.json`, ועם `--close` מסיר את הקובץ המפורסם ועושה commit+push (סגירת קישור).

## דרישות
- Git מוגדר על repo היעד (למשל `<<YB_HOME_FWD>>/ppe-tracker/site` שמפורסם ל-GitHub Pages).
- לסגירת קישור יש הרשאות push ל-repo.
- ל-endpoint אוטומטי: נדרש endpoint שמקבל POST JSON (למשל ntfy/private endpoint). **סודות לא נשמרים בגיט** — מעבירים ב-env/ארגומנט.

## דוגמה
```powershell
# פרסום
uv run -q --no-project python -I -X utf8 research/eod-course/publish/publish_exam.py `
  --site-repo <<YB_HOME_FWD>>/ppe-tracker/site `
  --site-url https://wallaboohi.github.io/ppe-form `
  --exam-id eod-20261125-u123 `
  --uid U123 --name "שם נבחן" `
  --submit-endpoint "https://ntfy.sh/<secret-topic>"

# איסוף וסגירת קישור
set EOD_NTFY_TOPIC=<secret-topic>
uv run -q --no-project python -I -X utf8 research/eod-course/publish/collect_exam.py `
  --poll-ntfy --exam-id U123 --since 1d `
  --close --site-repo <<YB_HOME_FWD>>/ppe-tracker/site `
  --published <<YB_HOME_FWD>>/ppe-tracker/site/eod/eod-20261125-u123.html
```

## הערות אבטחה/הרשאות
- קישור מבחן הוא ציבורי כל עוד הקובץ מפורסם; לכן יש להשתמש ב-uid אקראי/חד-פעמי ולסגור קישור לאחר הגשה.
- endpoint חייב להיות סודי; לא לשמור ב-git.
- תוצאות נשמרות מקומית ב-`research/eod-course/results/` (gitignored לפי מדיניות מקומית מומלצת).
- אין שליפה אוטומטית ממאגר עובדי מקטע D. זיהוי uid↔אדם מנוהל מקומית על ידי יקיר.