# נתיב ייעודי — קורס EOD 1+2+3 מקטע D

נתיב שורש: `research/eod-course/`

מסמך זה מגדיר את הנתיב הייעודי לכל המסמכים של עניין הקורס. הכל נשמר מקומי במחשב.

## חלוקה

| תיקייה | תפקיד | מה נכנס לשם |
|---|---|---|
| `course/` | שלד הקורס הפעיל (HTML/JSON/TOC) להרצה ולפיתוח | `index.html`, `data/course-data.json`, `TOC.md`, `update_toc.py` |
| `full-courses/` | קורסים מלאים — חבילות מוכנות להפצה | ZIP/חבילה מתויגת לגרסה |
| `format/` | פורמט, תבניות ומפרטים | תבנית דף, סכמת JSON, כללי עיצוב/RTL/נייד, תבנית הערות מפתח |
| `publish/` | פרסום בענן, איסוף תוצאות, סגירת קישור | `publish_exam.py`, `collect_exam.py`, README |
| `sources/` | אינדקס מקורות ראשוניים ומשניים | `sources-index.md`, קישורים, הערות מקור |
| `downloads/` | קבצי מקור שהורדו (PDF וכו') | קבצים מקוריים כפי שהורדו, ללא עריכה |
| `notes/` | הערות מחקר, חילוץ, ניקוי ו-QA | מטריצות, סקריפטים, לוג מחקר |
| `versions/` | גרסאות ושינויים | `CHANGELOG.md`, snapshots מתויגים |
| `results/` | תוצאות נבחנים שנאספו מקומית (לא לפרסם בגיט) | JSON לפי תאריך, `toc-results.json` |

## כללי עבודה
- **מקור אמת לתוכן מחייב:** IMAS 09.30 ו-T&EP 09.30/01/2022 (וגם Annex B) — תוכן מחייב רק אחרי QA ידני מול המקורות.
- **כל טענה:** מציינת מקור (קובץ/מסמך/הודעת יקיר). אין מידע — כותבים "לא נמצא".
- **גרסת beta:** בכל דף בקורס יש אזור "הערות למפתח (Beta)" למשוב הרצה/ניסיון.
- **נתונים אישיים:** לא נשלפים ממסדי עבודה לתוך הקורס; זיהוי/תוצאות מנוהלים לפי הנחיית יקיר. מיפוי uid↔אדם בקובץ מקומי מאושר.
- **שמות קבצים:** `eod-1-2-3-segment-d__<area>__v<semver>__<YYYY-MM-DD>.<ext>`

## סטטוס נוכחי (נבדק בקבצים, 25.11.2026)
- גרסת קורס פעילה: `course/data/course-data.json` — `version: 1.4-beta`, `status: beta-distribution-rich-eod1-eod2-eod3-v1.3`.
- קורס: `course/index.html` — בטא 1.3. כל שלב כולל חומר לימוד עשיר לפני מבחן ומבחן ארוך: EOD1 13 מודולים/25 שאלות, EOD2 12/25, EOD3 12/25. ציון לכל שלב+ממוצע, עובר 70.
- שחזור/עדכון: `course/patch_eod1_rich.py`, `course/patch_eod23_rich.py`.
- פרסום/איסוף: `publish/publish_exam.py`, `publish/collect_exam.py`.
- מקורות: `downloads/IMAS_09.30_Ed2_Am6_EOD.pdf`, `downloads/TEP_09.30.01_2022_Ed2_EOD_Competency_Standards.pdf`.
- חילוץ מקומי לעבודה: `notes/imas-09-30-full.txt`, `notes/tep-eod2-eod3-extract.txt`, `notes/annex-b-matrix-clean.*`.
- נתיב נוכחות חברה (נסרק): `tools/gsheet.py` (read-only SA), `tools/gsheet_write.py` (write only --approved), `secrets/google-sa.json`, `agent/config.json` gsheet_id, `<<YB_HOME_FWD>>/ppe-tracker/segment_d.json`.

## פערים ידועים
- **QA ידני מלא מול PDF המקורות:** IMAS 09.30 חולץ טקסט מלא מקומית (`notes/imas-09-30-full.txt`) ושימש לעיגון התוכן; T&EP 09.30/01 חולץ חלקית (`notes/tep-eod2-eod3-extract.txt`). עדיין נדרש QA ידני שורה-שורה מול שני ה-PDF המלאים, ובעיקר Annex B של T&EP, לפני שימוש כמבחן מחייב.
- **הרצת publish/collect בפועל:** הסקריפטים קיימים; הרצה מקצה לקצה בסביבת יעד (GitHub Pages + endpoint סודי) טרם נבדקה בסשן זה.
- **מיפוי uid↔עובד מקטע D:** נדרש קובץ מקומי מאושר על ידי יקיר (לא נשלף אוטומטית).

## מקור החלטות
- הודעות יקיר 25.11.2026: 07:36, 07:58, 08:09, 08:30, 08:44, 08:50, 09:20, 09:48, 10:05, 10:14, 10:41.
