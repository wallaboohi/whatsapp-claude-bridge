# הערות סכמת קורס (course-data.json)

קובץ פעיל: `../course/data/course-data.json`

## שדות עיקריים
- `course_name`, `course_id`, `version`, `language`, `pass_score`
- `score_policy`: מדיניות ציון (לשלב + ממוצע 1+2+3).
- `sources`: נתיבי מקור מקומיים.
- `stages[]`: `id`, `label`, `description`, `source_categories`, `source_counts_from_clean_matrix`, `draft_modules[]`.
- `draft_modules[]`: `id`, `title`, `objective`, `status`, `source_ref`.
- `notes[]`: הערות/פערים.

## שדות מומלצים להרחבה
- `project_path`: `research/eod-course/PROJECT-INDEX.md`
- `beta.dev_notes_enabled`: true
- `beta.dev_notes_location`: "בכל דף/שלב ב-course/index.html + format/dev-notes-template.md"
- `versions.changelog`: `research/eod-course/versions/CHANGELOG.md`

## כללים
- כל מודול/שאלה מחייבת QA לפני הסרת `DRAFT_SAMPLE`.
- לא מכניסים נתונים אישיים ממסדי עבודה לתוך JSON הציבורי של הקורס.
