# מקורות - קורס EOD רמות 1-3

עודכן: 2026-11-25 (הוספו מקורות נוספים לפי בקשת יקיר)

## מקורות בינלאומיים רשמיים (נבדקו/הורדו)
| מקור | סוג | תאריך/מהדורה | קישור | סטטוס מקומי | רלוונטיות למחקר |
|---|---|---|---|---|---|
| IMAS 09.30 Explosive Ordnance Disposal | IMAS | Ed.2 Am.6, 23 Sep 2022 | https://www.mineactionstandards.org/standards/09-30/ | `downloads/IMAS_09.30_Ed2_Am6_EOD.pdf` | הגדרת רמות EOD 1/2/3/3+, עקרונות, אחריות NMAA/ארגון/מפעיל |
| T&EP 09.30/01/2022 Conventional EOD competency standards | T&EP | Ed.2, 22 Feb 2022 | https://www.mineactionstandards.org/standards/09-30-01-2022/ | `downloads/TEP_09.30.01_2022_Ed2_EOD_Competency_Standards.pdf` | כשירויות, קטגוריות, מודולי 3+, סוגי מבחן/הערכה, נספח B |
| IMAS 06.10 Management of training | IMAS | Ed.2, 17 Jan 2023 | https://www.mineactionstandards.org/standards/06-10/ | `downloads/IMAS_06.10_Ed2_Management_of_Training.pdf` | **איך מלמדים**: מחזור הדרכה, TNA, יעדי למידה, עיצוב קורס, הערכת למידה, תיעוד, ניהול סיכונים ואיכות בהדרכה |
| IMAS 10.50 Storage, transportation and handling of explosives in mine action | IMAS | Ed.4, 3 Jul 2024 | https://www.mineactionstandards.org/standards/10-50/ | `downloads/IMAS_10.50_Ed4_Storage_Transport_Handling_Explosives.pdf` | **דרישות/חובות**: אחסון, הובלה, טיפול בחנ"פ/EO, מרחקי בטיחות, ניהול סיכונים, כשירות, חשבונאות חנ"פ |
| IMAS 10.10 Occupational health and safety – general requirements | IMAS | Ed.2, 16 May 2025 | https://www.mineactionstandards.org/standards/10-10/ | `downloads/IMAS_10.10_Ed2_OHS_General_Requirements.pdf` | **חובות בטיחות**: אחריות NMAA/מעסיק/עובד, מערכת ניהול OHS, הקשר ל-ISO 45001 |
| GICHD Training Catalogue 2025-2026 | קטלוג הכשרה GICHD | 2025-2026 | https://www.gichd.org/fileadmin/uploads/Training/Catalogue/GICHD_Training_Catalogue_2025_2026_WEB__1_.pdf | `downloads/GICHD_Training_Catalogue_2025_2026.pdf` | הקשר כללי על אופן העברת הכשרות GICHD, הערכה מעצבת/מסכמת; **לא סילבוס EOD 1-3 מפורט** |
| IMAS Standards index | אינדקס | נבדק 25.11.2026 | https://www.mineactionstandards.org/standards/ | נצפה ברשת | איתור תקנים קשורים |

## מקורות משניים/מסבירים (נבדקו, לא תחליף לתקן)
| מקור | סוג | קישור | הערה |
|---|---|---|---|
| JMU CISR - IMAS Levels of EOD & IEDD Qualifications (Drew Prater) | מאמר הסבר | https://www.jmu.edu/news/cisr/2023/02/271/07-271-prater.shtml | מסביר רמות IMAS, דוגמאות שטח, חשיבות ניסיון/חניכה; **משני**, לא מסמך תקן |
| PCM ERW - Field Operator/IMAS Level 1 & 2 EOD Course (FO2) | ספק הכשרה מסחרי | https://www.pcm-erw.com/training-courses/technical-courses/fo-imas-level-1-2-eod-course-fo2/ | דוגמה למבנה קורס מסחרי; **לא תקן רשמי** |
| SafeLane Global - IMAS EOD 1-3 | ספק הכשרה מסחרי | https://www.safelaneglobal.com/training/imas-eod-1-3 | דוגמה מסחרית; **לא תקן רשמי** |

## מקורות ישראליים/מסחריים (נבדקו, מוגבל)
| מקור | סוג | מה נמצא | קישור | הערה |
|---|---|---|---|---|
| רלפ"ם/INMAA - הרשות הלאומית לפינוי מוקשים ונפלים | רשמי | דף בית נטען; לא נמצא סילבוס קורס פומבי מפורט | https://inmaa.mod.gov.il/Pages/default.aspx | צריך בדיקה נוספת/פנייה רשמית |
| משרד הביטחון - עמוד רלפ"ם | רשמי | ניסיון גישה החזיר 403 בבדיקה קודמת | https://www.mod.gov.il/אגפים/הרשות-הלאומית-לפינוי-מוקשים-ונפלים | לא נגיש בבדיקה זו |
| OpMS Academy | מסחרי | טוען לאישור רלפ"ם; מציג EOD L1, L2, מסלול L3 בטופס, חניכה | https://www.opms.co.il/he/training/ | לא סילבוס רשמי של הרשות |

## נתיב נוכחות חברה (נסרק בקוד, 25.11.2026)
- `tools/gsheet.py`: קריאה בלבד. ברירת מחדל `gsheet_id` = `1OmyUU7W87L3vagVZHk-30_3h9NxjvUa4ZmwTJUWG2lU`; עקיפה ב-`agent/config.json` (`gsheet_id`). מפתח שירות: `secrets/google-sa.json`. scopes: `spreadsheets.readonly`, `drive.readonly`, `drive.activity.readonly`.
- `tools/gsheet_write.py`: כתיבה רק עם `--approved`. scope: `https://www.googleapis.com/auth/spreadsheets`. גיבוי לפני כתיבה: `~/WhatsApp-Backup/google-sheet-writes/`. לוג: `agent/actions.log`.
- `<<YB_HOME_FWD>>/ppe-tracker/segment_d.json`: כולל `attendance`, `sheet_watch` (עורכים מורשים לוגית), `vehicles.file_id`, והגדרות אוטומציה. `segment_d_local.json` מחזיק השלמות מקומיות.
- מדיניות: אין שליפת נתונים אישיים אוטומטית לקורס; זיהוי נבחן מנוהל בקובץ מקומי מאושר.

## פערים שדורשים אימות
- סילבוס/תוכנית לימודים רשמית של רלפ"ם לקורסי EOD בישראל - לא נמצא מסמך פומבי.
- משך קורס, ציון עובר, מבנה בחינה רשמי בישראל - לא נמצא מקור רשמי פומבי.
- האם רלפ"ם מאמץ IMAS 09.30/T&EP 09.30/01 כפי שהם או עם התאמות ישראליות - לא אומת.
- GICHD Training Catalogue הורד, אך לא חולץ/נותח לעומק בתשובה זו; צריך לקרוא אותו אם רוצים להשתמש בו לתכנון פדגוגי.
- נספח B של T&EP 09.30/01 עדיין לא עובד למטריצת לימוד מלאה לפי כשירות/שיעור/שאלה.

## מקורות שנוספו 25.11.2026 (מחקר 1.8)
- GICHD Training Platform: https://training.gichd.org/ — קורסי EORE Essentials / Advanced / Understanding IMAS (דפי קטלוג נבדקו; תוכן הקורסים מאחורי התחברות). סיכום: `notes/RESEARCH-1.8-similar-courses.md`.
- טריילרים (הורדו, `sources/youtube/`): 7Fx29_Agk64 (EORE Essentials), v-8Ytfm4qGo (Advanced EORE), 95xThk9582A (Understanding IMAS). נצפו בפריימים.
- UNICEF אוקראינה, קורס "איך ללמד ילדים בטיחות מוקשים": מפורסם ב-bezpeka.info (לא נפתח עדיין).
- CAT-UXO TalentLMS: קטלוג קורסי EOD Level 1/2 (מבנה: שיעור לנושא + מבחן איחוד לרמה).
- EORE Advisory Group, "EORE Hour: Exploring new resources for Digital EORE" (סרטון, 59 דק') — מומלץ ביוטיוב לצד הטריילר; טרם נלמד.
