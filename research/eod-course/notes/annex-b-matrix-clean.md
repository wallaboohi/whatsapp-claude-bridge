# נספח B - מטריצה נקייה (מומלצת לעבודה) מתוך T&EP 09.30/01/2022 Ed.2

- מקור: `research/eod-course/downloads/TEP_09.30.01_2022_Ed2_EOD_Competency_Standards.pdf` (עמודים 13–140)
- קובץ גולמי: `notes/annex-b-raw.txt`
- קבצים מומלצים: `notes/annex-b-matrix-clean.csv`, `notes/annex-b-matrix-clean.json`
- סה"כ רשומות: 712
- רשומות בלי קטגוריה מזוהה: 187
- סה"כ שעות מוצעות (סכום training_hours): 227

## חלוקה לפי רמה
- רמה 1: 87
- רמה 2: 89
- רמה 25: 1
- רמה 3: 155
- רמה 3+: 380

## חלוקה לפי קטגוריה
- (ריק): 187
- Theory & Knowledge: 112
- Aerial Bombs 3+: 82
- Practical EOD Skills: 80
- Management & Leadership: 62
- AFV Clearance 3+: 58
- Guided Weapons 3+: 53
- Storage & Transport: 29
- Equipment Skills: 18
- Deployment & Post Task: 17
- Reporting & Data: 14

## מה אמין ומה לא
- אמין יחסית: `competence_number`, `competency_category` (זוהתה לפי רשימת הקטגוריות), `level`, `training_hours`, `test_type`.
- `raw_after_category` מכיל את שאר השדות (אשכול/שורש/כותרת/תיאור) כטקסט רציף — לשימוש כטיוטה; לפיצול מלא מדויק צריך QA ידני מול ה-PDF או פענוח עמודתי מתקדם.
- הקבצים הישנים `annex-b-matrix.csv/json/md` נוצרו על ידי parser קודם ושגויים יותר; השתמש בגרסה `*-clean.*`.