"""Owner 23.11 17:02: a table of contents of every file of the bridge, with its Hebrew name and description, that any AI can pull.
Builds agent/home/FILES-INDEX.md: path | Hebrew name | what it is. The Hebrew text below is a translation of each file's own
docstring/heading; a file that is not in the table is listed with its own first line and marked "ללא תרגום עדיין" (nothing is invented).
Run: uv run -q --no-project python -I -X utf8 tools/build_file_index.py   (also checks that no listed file is missing)."""
import ast
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ABS = ROOT.replace("\\", "/")
OUT = os.path.join(ROOT, "agent", "home", "FILES-INDEX.md")

HE = {
    # ---- owner 24.11: files that were still "ללא תרגום עדיין" (each checked against its own content)
    ".aider.chat.history.md": ("יומן שיחות Aider", "היסטוריית השיחות של כלי הקוד Aider בתיקיית הגשר"),
    "tools/build_file_index.py": ("בניית תוכן העניינים של הקבצים", "בונה את FILES-INDEX.md: כל קובץ בגשר עם שם ותיאור בעברית"),
    "tools/compress_server.py": ("שרת הכיווץ", "LLMLingua-2 בכונן Y: מכווץ תשובות קודמות של הבינה בהקשר (ניסוי, Groq), נתיבים ותאריכים לא מתכווצים; פורט 8797"),
    "tools/identity.py": ("נתיב זהויות אחד", "שם מוצג לכל אדם בגשר: שם בקובץ החברה, אחרת איש קשר בטלפון, אחרת שם בווצאפ; אף פעם לא מספר"),
    "tools/y_remote.py": ("כונן Y מהלפטופ", "גישה לקריאה בלבד לכונן Y של הנייח מהלפטופ דרך ssh ybhw: רשימה, קריאה, הורדה"),
    "agent/COST-CHANGES.md": ("יומן שינויי עלות ותצוגה", "שינויים שהשפיעו על עלות הריצות ועל הודעת המצב, לפי תאריך"),
    "agent/config.example.json": ("דוגמת הגדרות", "תבנית config.json להתקנה חדשה, בלי סודות"),
    "agent/context_index.py": ("מנגנון ניסוח ההקשר", "תוכני העניינים לפי סוג (כלים, קוד, קבוצות, מידע אישי, מקרא יכולות, מה רץ עכשיו) והחיפוש בהם"),
    "agent/engine.json": ("המנוע שנבחר", "מנוע הבינה שנבחר במחשב הזה, עם שעה"),
    "agent/model_catalog.json": ("קטלוג המודלים החי", "רשימת המודלים שכל ספק החזיר בבדיקה האחרונה, עם שעה"),
    "agent/model_limits.json": ("גודל הקשר ותשובה לכל מודל", "כמה טוקנים כל מודל מקבל ומחזיר, כפי שהספק פרסם"),
    "agent/model_override.json": ("המודל שנקבע", "המודל שנבחר בפקודה (/מודל) — כללי ולכל קבוצה, עם תוקף"),
    "agent/models_live.json": ("רשימות מודלים במחשב הזה", "רשימות מודלים חיות לכל ספק במחשב הזה (לא בגיט); גוברות על providers.json"),
    "agent/nas_backup_status.json": ("מצב הגיבוי ל-NAS", "הגיבוי האחרון ל-NAS: מתי, לאן ומה עבר בכל שלב"),
    "agent/peers.json": ("המחשבים השכנים", "המחשבים שהגשר מתאם איתם (סודי: מכיל אסימון)"),
    "agent/pending.json": ("שינויים שממתינים להפעלה", "שינויי קוד שנכנסים לתוקף רק בהפעלה מחדש של הסוכן (tools/pending.py)"),
    "agent/progress_bars.md": ("קטלוג פסי ההתקדמות (קריא)", "כל פסי ההתקדמות עם הסבר, הקשרים ודוגמאות; נבנה ב-tools/build_progress_bars.py"),
    "agent/provider.json": ("הספק שנבחר", "הספק שנבחר בפקודה (/ספק) — כללי ולכל קבוצה"),
    "agent/provider_names.json": ("שמות וסדר הספקים", "הטבלה של יקיר: מילים לכל ספק ומספרי הפקודות (/1, /2 ...)"),
    "agent/provider_wizard.py": ("אשף הוספת ספק", "/הוספת ספק חדש — שם, כתובת, מפתח, בדיקת מודלים ותשובה, ושמירה; תוכנה בלי בינה"),
    "agent/providers_removed.json": ("ספקים שהוסרו", "רשומות ספקים שהוצאו מ-providers.json, שמורות להחזרה"),
    "agent/selftest.json": ("תוצאות הבדיקה העצמית", "התוצאה האחרונה של tools/selftest.py, בדיקה בדיקה"),
    "agent/update_check.json": ("בדיקת עדכון", "הגרסה הנוכחית והאחרונה שפורסמה, עם הערות הגרסה"),
    "agent/watchdog.json": ("מצב כלב השמירה", "הקומיט התקין האחרון שאליו חוזרים אם הסוכן נופל אחרי עדכון"),
    "agent/home/LUNCH-RULES.md": ("כללי הזמנת האוכל", "הכללים של יקיר לבדיקת הזמנת ארוחת הצהריים של מקטע D"),
    "agent/home/OWNER-PROMPT.md": ("הפרומט הקבוע של יקיר", "מי הוא, מה הוא בונה ומה הוא מצפה — לכל בינה (/פרומט)"),
    "agent/home/handoff-log.md": ("יומן התקצירים", "התקצירים הקודמים של הסשן, לפי תאריך וספק"),
    "agent/home/whatsapp-capabilities.md": ("תוכן עניינים: ווצאפ בגשר", "כל יכולת של ווצאפ: מצב בגשר, הכלי או נקודת הקצה, המגבלה (שליחה, הודעות, קריאה, קבוצות, סטטוס, שיחות, בטיחות; 28.11)"),
    "agent/home/day_tasks_2026-11-11.md": ("משימות יום 11.11", "רשימת משימות מ-11.11 (ארכיון)"),
    "agent/home/night_plans_2026-11-11.md": ("תוכניות לילה 11.11", "תוכניות עבודת לילה מ-11.11 (ארכיון)"),
    "agent/home/night_tasks_2026-11-11.md": ("משימות לילה 11.11", "משימות לילה מ-11.11 (ארכיון)"),
    # ---- tools/
    "tools/adb_keeper.py": ("שומר ADB", "שומר שקישור adb לטלפון יישאר למעלה (יקיר 11.11)"),
    "tools/add_emoji_contexts_243.py": ("הקשרים ל-243 אייקונים", "הקשרים בעברית ל-243 האייקונים הבסיסיים האחרונים שהיו בלי הקשר ידני (23.11)"),
    "tools/add_emoji_contexts_rest.py": ("הקשרים לשאר האייקונים", "הקשר בעברית לכל שאר האייקונים (גווני עור, דגלים, רצפי ZWJ) (23.11)"),
    "tools/asks.py": ("נושאים פתוחים (שורת פקודה)", "מנגנון הנושאים הפתוחים של יקיר משורת הפקודה, לכל בינה שעובדת בגשר"),
    "tools/bridge_recording.py": ("הקלטת הגשר", "24 שעות של התנהגות הגשר: תקלות ופעולות (23.11)"),
    "tools/build_emoji_he.py": ("בניית שמות עבריים לאייקונים", "טבלת הקשרים אפשריים לכל האייקונים, גם שעוד לא בשימוש (19.11)"),
    "tools/build_emoji_legend.py": ("בניית מקרא האייקונים", "בונה את emoji_legend.json ו-emoji_legend.md (19.11)"),
    "tools/build_progress_bars.py": ("בניית קטלוג פסי התקדמות", "שכבת קטלוג של פסי התקדמות/טעינה לצד מקרא האייקונים (22.11)"),
    "tools/build_unicode_layer.py": ("שכבת יוניקוד רשמית", "השכבה הרשמית של יוניקוד למקרא האייקונים (22.11)"),
    "tools/chain_config.py": ("הגדרות שרשרת המחשבים", "שרשרת הגיבוי של 4 המחשבים במקום אחד (18.11; הסוויצ'ר כבוי מ-21.11)"),
    "tools/chain_relay.py": ("העברת הפעלה לאורך השרשרת", "העברת הפעלה מחדש לאורך שרשרת 4 המחשבים, כל מחשב שיכול להחזיק את הגשר (20.11)"),
    "tools/chain_update.py": ("עדכון מתגלגל בשרשרת", "הפעלה מחדש לפי סדר השרשרת, מחשב אחרי מחשב (18.11)"),
    "tools/desktop_ai.py": ("בינות בשולחן העבודה", "שיחה עם אפליקציות הבינה בשולחן העבודה (Claude, ChatGPT, Copilot, Grok ועוד)"),
    "tools/emoji_legend_xlsx.py": ("מקרא אייקונים באקסל", "המקרא לאקסל עם עמודה ריקה להקשרים נוספים של יקיר (20.11)"),
    "tools/fault_log.py": ("לוג תקלות מרכזי", "יומן תקלות שהגשר כותב בעצמו; בינה קוראת (list) ולא כותבת (23.11, 27.11)"),
    "tools/gmail.py": ("ג'ימייל", "קריאה, חיפוש וטיוטות בתיבות של יקיר (10.11)"),
    "tools/gsheet.py": ("גיליון מקטע D (קריאה)", "קריאה בלבד מהגיליון של מקטע D"),
    "tools/gsheet_write.py": ("גיליון מקטע D (כתיבה)", "כתיבה לתאים רק אחרי אישור יקיר על הנוסח הממוספר המדויק"),
    "tools/migrate_lid.py": ("איחוד שיחות LID", "העברה חד-פעמית: מיזוג שיחות פרטיות שנשמרו תחת LID לשיחה לפי מספר טלפון"),
    "tools/nas_backup.py": ("גיבוי ל-NAS", "הגיבוי היומי המלא של הגשר ל-TrueNAS (21.11)"),
    "tools/oai_proxy.py": ("מתרגם Anthropic ל-OpenAI", "ממיר בקשות Anthropic Messages לפורמט OpenAI Chat Completions (13.11)"),
    "tools/peer_sync.py": ("סנכרון בין שני המחשבים", "שומר את שני המחשבים מיושרים: ממזג קבצים בלי לדרוס"),
    "tools/pending.py": ("שינויים שממתינים להפעלה", "רשימה אחת של התיקונים שבצנרת לפני הפעלה מחדש (20.11)"),
    "tools/people.py": ("מסד שמות אנשים", "מי עומד מאחורי טלפון / LID (טבלת people ב-agent.db)"),
    "tools/phone_db.py": ("קטלוג נתוני הטלפון", "מקום אחד שבו כל בינה מוצאת אנשי קשר ונתוני טלפון (19.11)"),
    "tools/phone_net.py": ("רשת הטלפון לפי דרישה", "הגשר מדליק את Tailscale בטלפון לפי צורך (18.11)"),
    "tools/phone_sync.py": ("תיקיית נתוני הטלפון", "עותק מקומי של מדיה ומסמכי ווצאפ מהטלפון (11.11)"),
    "tools/provider_check_all.py": ("בדיקת ספקים בכל המחשבים", "צ'ק-ליסט חי של ספקי הבינה בכל מחשב (18.11)"),
    "tools/provider_inventory.py": ("מצאי ספקים וחשבונות", "רישום אחד של הספקים והחשבונות בכל מחשב (18.11)"),
    "tools/release.py": ("שחרור גרסה", "בונה ומפרסם גרסה חדשה של הגשר (למתחזק)"),
    "tools/release_dash.py": ("שחרור לוח הבקרה", "בונה ומפרסם גרסה חדשה של WhatsAppDash.exe"),
    "tools/restore_emoji_translations.py": ("שחזור תרגומי אייקונים", "מילים אנגליות בהקשרי אייקונים הוחזרו ותורגמו לעברית (23.11 13:55)"),
    "tools/routing_test.py": ("בדיקת ניתוב ספקים", "שאלות אמיתיות לספקים בלי זיכרון סשן (22.11–23.11)"),
    "tools/selftest.py": ("בדיקה עצמית מלאה", "דוח בעברית (✔/✖) לכל שלב בגשר"),
    "tools/setup.py": ("אשף התקנה", "אשף ההתקנה של הגשר ב-Windows (setup.cmd)"),
    "tools/sms_send.py": ("שליחת SMS", "שליחת SMS מהטלפון רק דרך טיוטה ואישור יקיר (17.11)"),
    "tools/sms_sync.py": ("גשר SMS", "קורא את תיבת ה-SMS בטלפון דרך adb (קריאה בלבד) ושומר מטא-דאטה (17.11)"),
    "tools/sync_job.py": ("משימת סנכרון שעתית", "סנכרון דו-כיווני בין שני המחשבים בכל שעה עגולה (23.11 13:55)"),
    "tools/update.py": ("עדכון גרסה", "מעדכן גשר מותקן לגרסה האחרונה עם חזרה אוטומטית אחורה"),
    "tools/versioning.py": ("חוק מספור הגרסאות", "חוק מספור הגרסאות של הגשר במקום אחד (14.11)"),
    "tools/wa_admin.py": ("קריאה לנקודת ניהול בגשר", "קריאה בטוחה ל-endpoint ניהולי; JSON ב-UTF-8 מקובץ"),
    "tools/wa_draft_cancel.py": ("ביטול טיוטות", "ביטול טיוטות ממתינות בהוראת יקיר, למשל 24 25 30-42"),
    "tools/wa_draft_card.py": ("פרסום מחדש של כרטיס טיוטה", "מפרסם שוב את כרטיס האישור של טיוטה ממתינה (נוסח מלא וקובץ)"),
    "tools/wa_history.py": ("טעינת היסטוריה מהטלפון", "טוען היסטוריה ישנה של שיחה מהטלפון עמוד אחרי עמוד עד שהיא שלמה"),
    "tools/wa_learn.py": ("העדפות נלמדות", "העדפות של יקיר שנלמדו מתיקוני התנהגות בטקסט חופשי (17.11)"),
    "tools/wa_push.py": ("התראת פוש לטלפון", "מכניס לתור התראה לטלפון של יקיר"),
    "tools/wa_remind.py": ("תזכורות", "תזכורת ליקיר: add / list / done / cancel / snooze"),
    "tools/wa_rich.py": ("הודעות עשירות", "אירוע, אזכור ומיקום (event / mention / location)"),
    "tools/wa_send.py": ("שליחה לאחרים", "שליחה לאדם אחר; במצב טיוטה נוצר כרטיס אישור"),
    "tools/watchdog.py": ("כלב שמירה עם חזרה אחורה", "אם הגשר לא עולה אחרי שינוי, חוזר לגרסה הקודמת (18.11)"),
    "tools/install_dash.ps1": ("התקנת לוח הבקרה", "מתקין את WhatsAppDash האחרון למשתמש + קיצורי דרך"),
    "tools/phone_mirror.ps1": ("מראת טלפון", "מרפא את חיבור ה-adb, מפעיל scrcpy ומציג שגיאה בעברית (18.11)"),
    "tools/uvr.cmd": ("uv עם נתיב פייתון אמיתי", "פותר שגיאה 448 ב-ssh"),
    "tools/salon_gateway": ("שער מחשב הסלון", "README, config.example.yaml, start.ps1"),
    "tools/recycle_guard.py": ("שומר סל מיחזור", "check/purge --reason: בודק שלא אבד דבר לפני מחיקה סופית (26.11)"),
    "tools/gov_israel.py": ("מאגרי מידע ישראליים", "שאילתות חיות ללא מפתח: כלי רכב ברישוי, רשם החברות, תווי נכה, זמני כניסת שבת ופרשת שבוע (25.11)"),
    "tools/phone_control.py": ("שליטה מלאה בטלפון", "שליטה בלתי מוגבלת באנדרואיד: לחיצה, הקלדה בעברית, חיוג, ניתוק, פנס, ושאיבת אלמנטים ולחיצה לפי טקסט (25.11)"),
    "tools/legal_net_mishpat.py": ("נט המשפט והתיק המשפטי", "מעקב תיקים פעילים (69904-08-26, 23735-10-26), דואר בית משפט, ובדיקות פקיד הגשות (25.11)"),
    "tools/media_editor.py": ("עריכת מדיה ווידאו", "מדבקות לווצאפ (WebP 512x512 עם הסרת רקע), חיתוך וידאו, חילוץ שמע, והטבעת כתוביות בעברית (25.11)"),
    "tools/doc_twins.py": ("מחולל מסמכים כפול", "Typst למסמכי PDF רשמיים, ו-Playwright לכרטיסי אינפוגרפיקה מודרניים כתמונת PNG לווצאפ (25.11)"),
    "tools/audio_digest.py": ("הקראה חיה ומהדורת שמע", "קריינות עברית טבעית (edge-tts + phonikud) להקראת הודעות, יומן וסיכומים כהודעה קולית לווצאפ (25.11)"),
    "tools/calendar_reminders.py": ("זימוני פגישות ותזכורות חי", "יצירת קבצי זימון פגישה iCalendar (.ics) שנפתחים בלחיצה ביומן, ומנוע תזכורות חי ב-SQLite (25.11)"),
    "tools/desktop_search.py": ("חיפוש קבצים במחשב", "איתור כל קובץ במחשב בשבריר שנייה דרך Everything CLI או חיפוש מקומי מהיר (25.11)"),
    "tools/context_optimizer.py": ("סוכן מיטוב הקשר והמלצת כלים", "מציע פרואקטיבית כלים מתאימים מהארגז למשימה נוכחית, בודק בריאות הקשר ומדווח על כלים לא מנוצלים (25.11)"),
    "tools/weather_forecast.py": ("תחזית יומית", "תחזית לארגמן (בקעת הירדן), 3 ימים (22.11)"),
    "tools/bridge_read.py": ("קריאת הגשר מהמחשב", "קורא בקשת JSON ומפעיל את ה-API המקומי של הגשר; התשובה חוזרת כ-JSON"),
    "tools/docs_check.py": ("בדיקת תוכן עניינים ומקרא", "בודק שהתוכן והמקרא תואמים את הקוד: כלים, נקודות קצה ונתיבים (24.11)"),
    "tools/emoji_audit.py": ("ביקורת מנוע האייקונים", "על הודעות אמיתיות: כל בחירת אייקון לפי מילה, והשכבה שממנה באה (25.11)"),
    "tools/box/kilo/get_weather_haifa/main.py": ("תחזית חיפה (כלי ספק)", "כלי ארגז של ספק kilo: מזג אוויר עכשווי בחיפה"),
    "tools/box/shared/ask_done_485/main.py": ("סגירת נושא 485 (כלי משותף)", "כלי ארגז משותף: מסמן את הנושא 485 כבוצע"),
    "tools/requirements-bridge.txt": ("תלויות הכלים", "כל חבילות הצד השלישי שהכלים מייבאים; מותקנות ל-agent/.venv"),
    "tools/cleanup_c_28-11.ps1": ("ניקוי כונן C", "סקריפט ניקוי חד-פעמי לכונן C, עם יומן ב-agent/cleanup_c.log (28.11)"),
    "tools/walkman_page.html": ("ווקמן הגשר (עמוד נייד)", "עמוד HTML לנייד של הגשר: השמעת הודעות ושליטה מרחוק"),
    "tools/after_restart_once.py": ("פעולה חד-פעמית אחרי הפעלה מחדש", "פותח ליקיר פעם אחת את עורך האוטומציה על הודעת התחזית, אחרי הפעלה מחדש של הסוכן"),
    "tools/gemini_summarize.py": ("סיכום טקסט בג'מיני", "כלי עזר: סיכום טקסט נתון דרך Gemini Interactions API"),
    "tools/identity_try.py": ("ניסוי נתיב הזהויות", "כלי בדיקה לנתיב הזהויות האחד (identity.py) לפני חיבור מלא (27.11)"),
    "tools/sched_exempt_send.py": ("שליחה מוחרגת מתוזמנת", "שליחה חד-פעמית במועד שנקבע בהחרגה של יקיר, עם מראה בלוג וביטול תזכורת"),
    "tools/tts_engines.py": ("מנועי הקראה", "מנועי ההקראה להודעות הקוליות: Gemini (ברירת מחדל), ElevenLabs, מקומי, עם נפילה בין מנועים (28.11)"),
    # ---- agent/*.py
    "agent/agent.py": ("הסוכן הראשי", "הסוכן שרץ תמיד לצד גשר הווצאפ: מקבל הודעות, מפעיל בינות ומשיב"),
    "agent/asks.py": ("נושאים פתוחים", "מנגנון לנושאים שיקיר מעלה ולא מתממשים בקוד מכל סיבה (19.11)"),
    "agent/attach.py": ("קבצים מצורפים", "קובץ מצורף להודעה או לטיוטה (16.11, בקוד מ-23.11)"),
    "agent/bridge_direct.py": ("הגשר מדבר ישירות עם ספק", "הגשר מדבר בעצמו עם ספק בינה (21.11, OWNER-SPEC 1-5, 14)"),
    "agent/dictlearn.py": ("למידת מילון הקלדה", "למידה מתיקוני יקיר בהקלדה/הכתבה (10.11, 14.11)"),
    "agent/emoji_icons.py": ("אייקונים בהודעות (🔥)", "🔥 על הודעה של יקיר מוסיף אייקונים מתאימים אחרי המילים שלהם; שכבות: טבלה ידנית, CLDR, הקשרים וקבוצות הקשר"),
    "agent/history.py": ("זיכרון ארוך טווח בכונן Y", "הזיכרון ארוך הטווח של כל בינה בכונן Y (22.11, CONTINUITY-SPEC חלק ב')"),
    "agent/progress_bars.py": ("פסי התקדמות", "קטלוג פסי התקדמות/טעינה (22.11)"),
    "agent/state_he.py": ("תרגום מצבים לעברית", "טבלה אחת שמתרגמת כל מצב (סיבות ספק, סוגי ספק) לעברית (19.11)"),
    "agent/translate.py": ("כלי תרגום של הגשר", "תרגום אנגלית ← עברית ככלי של הגשר (22.11, ACTION-PLAN 2.3)"),
    "agent/wa_format.py": ("עיצוב טקסט בווצאפ", "עיצוב טקסט ווצאפ ככלים של הגשר (17.11)"),
    # ---- root md
    "4M-MAP.md": ("מפת 4M / מקטע D", "מפת עבודה לבינות לאוטומציית 4M / מקטע D"),
    "ACTION-PLAN.md": ("תוכנית פעולה", "תוכנית הפעולה של הגשר (נפתחה 22.11)"),
    "AGENTS.md": ("כניסה לבינה", "נקודת כניסה לכל בינה שמארחת בגשר"),
    "AI_HOSTING.md": ("אירוח בינות", "אירוח בינה נוספת בגשר"),
    "ARCHITECTURE.md": ("ארכיטקטורה", "ארכיטקטורת הגשר ותפקידי המחשבים"),
    "CHANGELOG.md": ("יומן שינויים", "יומן גרסאות"),
    "CONTINUITY-SPEC.md": ("אפיון ההקשר המתמשך", "אפיון מנגנון ההקשר המתמשך וההיסטוריה בכונן Y"),
    "COST-CHANGES.md": ("שינויי עלות", "יומן שינויי תצורה ועלות וכיצד מחזירים"),
    "DEEP_CHANGES.md": ("הוראות לשינויי עומק", "הוראות לבינה שמבצעת שינויי עומק בגשר (14.11)"),
    "MAINTAINING.md": ("תחזוקה", "תחזוקת הכלי למתחזק"),
    "MORNING-TEST.md": ("ניסוי כלים בוקר 23.11", "ניסוי כלים של בוקר 23.11.2026"),
    "OWNER-SPEC.md": ("אפיון ודרישות יקיר", "אפיון ודרישות של יקיר לגשר מסשן 20–21.11"),
    "PHONE-HELPER-PLAN.md": ("תוכנית גשר עזר בטלפון", "אפיון ותוכנית לגשר עזר בטלפון (22.11, לאישור)"),
    "README.he.md": ("קרא-אותי בעברית", "תיאור הגשר בעברית"),
    "README.md": ("קרא-אותי באנגלית", "תיאור הגשר באנגלית"),
    "RULES-TO-CODE.md": ("סקר כללים ← קוד", "כללי הגשר שקיימים רק כמלל וצריכים להפוך לקוד (ACTION-PLAN 7.3)"),
    "SECURITY.md": ("אבטחה", "הערות אבטחה"),
    "TODO.md": ("לוח משימות", "רשימת המשימות הפתוחות עם סטטוסים (לא יומן); הכרונולוגיה ב-TODO-ARCHIVE.md"),
    "TODO-ARCHIVE.md": ("ארכיון יומן המשימות", "כל סעיפי היומן לפי תאריך, עד 01.12.2026 — מה בוקש, מה בוצע, בדיקות וקומיטים"),
    # ---- agent/home md
    "agent/home/AI-KNOWLEDGE.md": ("ידע משותף לכל בינה", "ידע שעד 15.11 ידע רק Claude: טיוטות, טפסים, כללי פיתוח, שני המחשבים"),
    "agent/home/CLAUDE.md": ("הוראות Claude", "הוראות העוזר שרץ ברקע (עותק מקומי, לא בגיט)"),
    "agent/home/DEAD-FEATURES.md": ("פיצ'רים שהושבתו", "פיצ'רים שהושבתו או בוטלו ולמה (תיעוד בלבד, לא להחיות)"),
    "agent/home/MACHINES.md": ("מחשבי הגשר", "טבלת מכונות וסנכרון (17.11)"),
    "agent/home/PROVIDERS-CHECK-20261120.md": ("צ'ק-ליסט ספקים 20.11", "בדיקת ספקי הבינה במחשבים ב-20.11"),
    "agent/home/PROVIDERS-STATUS.md": ("מצב ספקים", "צ'ק-ליסט ספקי בינה בכל המחשבים"),
    "agent/home/SESSION-TASKS.md": ("משימות הסשן", "זיכרון ארוך טווח של משימות לפי נושא (נוצר 23.11)"),
    "agent/home/SYNC-LOG.md": ("יומן סנכרון", "כל סנכרון וכל שינוי קוד, עם הצלחה/כשלון וסיבה"),
    "agent/home/SYSTEM-MAP.md": ("מפת המערכת", "מזהים, נתיבים ותצורה אישית של יקיר; סעיף \"מפת נתונים וקבצי עזר\""),
    "agent/home/audit_2026-11-09.md": ("בדיקת דרישות 09.11", "בדיקת דרישות יקיר מ-09.11"),
    "agent/home/bridge_rules.md": ("כללי הגשר", "כללי הבסיס של כל הגשר (לא בגיט)"),
    "agent/home/dictionary.md": ("מילון תמלול", "טעויות מוכרות בהקלדה הקולית של יקיר: טעות ← נכון"),
    "agent/home/handoff.md": ("תקציר סשן", "סיכום מהשיחה הקודמת"),
    "agent/home/handoff-dev.md": ("תקציר סשן פיתוח", "סיכום משיחת הפיתוח הקודמת"),
    "agent/home/handoff-120363431750.md": ("תקציר סשן קבוצה", "סיכום משיחה קודמת של קבוצה אחת"),
    "agent/home/handoff_from_laptop_4MD.md": ("העברה מהלפטופ 4M-D", "העברה מהלפטופ מקבוצת אוטומציה 4M-D (10.11)"),
    "agent/home/learned.md": ("מה נלמד", "העדפות והבהרות שנלמדו"),
    "agent/home/shared-sync.md": ("קובץ סנכרון משותף", "קובץ סנכרון משותף לשני סשנים של Claude"),
    "agent/home/tzipora_billing.md": ("חשבון חודשי לציפורה", "חשבון חודשי לציפורה (10.11)"),
    "agent/home/FILES-INDEX.md": ("תוכן עניינים של הקבצים", "הקובץ הזה; נבנה ב-tools/build_file_index.py"),
    # ---- agent json / md data
    "agent/config.json": ("הגדרות הסוכן", "הגדרות הסוכן (שינוי נכנס לתוקף אחרי הפעלה מחדש)"),
    "agent/groups.json": ("קבוצות שהסוכן מאזין להן", "לכל קבוצה סשן, הוראות, מודל ותקרה משלה"),
    "agent/models.json": ("מדריך מודלים", "מדריך בחירת מודל"),
    "agent/providers.json": ("ספקי בינה", "הגדרות ספקי הבינה"),
    "agent/provider_registry.json": ("רישום ספקים", "רישום ספקים וחשבונות"),
    "agent/emoji_he.json": ("שמות עבריים לאייקונים", "שם עברי לכל אייקון"),
    "tools/emoji_contexts.py": ("הקשרי אייקונים", "כלי: איזה אייקון מתאים להקשר, הקשרים של אייקון, הוספת הקשר"),
    "agent/emoji_contexts_extra.json": ("הקשרים לאייקונים", "הקשר עברי לכל 4,255 האייקונים"),
    "agent/emoji_groups.json": ("קבוצות הקשר לאייקונים", "לכל אחד מ-4,255 האייקונים חמש קבוצות הקשר בעברית: מילולי, פעולה, רגש, מצב, ביטוי (23.11 16:47)"),
    "agent/emoji_legend.json": ("מקרא האייקונים", "אייקון ← מילים עבריות שמתארות אותו"),
    "agent/emoji_legend.md": ("מקרא האייקונים לקריאה", "המקרא בעברית לקריאה"),
    "agent/emoji_translate_en.json": ("תרגומי מילים אנגליות", "5,084 תרגומים של מילים אנגליות בהקשרי האייקונים"),
    "agent/emoji_unicode.json": ("שכבת יוניקוד", "הנתונים הרשמיים של יוניקוד לאייקונים"),
    "agent/progress_bars.json": ("קטלוג פסי התקדמות", "נתוני פסי ההתקדמות"),
}

SKIP_DIRS = {".git", ".claude", "__pycache__", "node_modules", "groups_work", "tests", "store", "outbox", "memory"}


def first_line(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            txt = f.read()
        if path.endswith(".py"):
            return (ast.get_docstring(ast.parse(txt)) or "").strip().split("\n")[0][:110]
        return next((ln.lstrip("# ").strip() for ln in txt.splitlines() if ln.strip()), "")[:110]
    except (OSError, SyntaxError):
        return ""


def candidates():
    out = []
    for d, exts in (("", (".md",)), ("tools", (".py",)), ("agent", (".py", ".json", ".md")), ("agent/home", (".md",))):
        base = os.path.join(ROOT, d)
        for n in sorted(os.listdir(base)):
            p = os.path.join(base, n)
            if os.path.isfile(p) and n.endswith(exts):
                out.append((d + "/" + n) if d else n)
    return out


def main():
    files = candidates()
    missing = [k for k in HE if not os.path.exists(os.path.join(ROOT, k))]
    lines = ["# תוכן עניינים של קבצי הגשר — נתיב · שם בעברית · מה זה",
             "", "נבנה אוטומטית ב-`tools/build_file_index.py` (אל תערוך ידנית; הוסף שורה לטבלה בסקריפט). כל הנתיבים מלאים (מוחלטים); אין נתיבים יחסיים.",
             "קובץ שמסומן *(ללא תרגום עדיין)* מוצג עם השורה הראשונה שלו כפי שהיא; לא הומצא לו תיאור.", ""]
    groups = (("שורש הפרויקט (מסמכים)", lambda f: "/" not in f), ("כלים — tools/", lambda f: f.startswith("tools/")),
              ("הסוכן — agent/", lambda f: f.startswith("agent/") and not f.startswith("agent/home/")),
              ("בית הבינה — agent/home/", lambda f: f.startswith("agent/home/")))
    untranslated = 0
    for title, pred in groups:
        lines += [f"## {title}", ""]
        for f in filter(pred, files):
            he = HE.get(f)
            full = ABS + "/" + f  # owner 25.11: full absolute paths only, never relative
            if he:
                lines.append(f"- `{full}` · *{he[0]}* — {he[1]}")
            else:
                untranslated += 1
                lines.append(f"- `{full}` · *(ללא תרגום עדיין)* — {first_line(os.path.join(ROOT, f))}")
        lines.append("")
    # research projects (owner 25.11: the EOD course was unreachable because the index did not list research/)
    lines += ["## מחקר ופרויקטים — research/", ""]
    rroot = os.path.join(ROOT, "research")
    if os.path.isdir(rroot):
        for dp, dn, fn in os.walk(rroot):
            dn[:] = sorted(d for d in dn if d not in ("__pycache__", ".git", "node_modules"))
            for n in sorted(fn):
                if n.endswith((".md", ".py", ".html", ".json", ".pdf", ".txt", ".jpg", ".png", ".zip")):
                    full = (dp.replace("\\", "/") + "/" + n)
                    sz = os.path.getsize(os.path.join(dp, n)) // 1024
                    lines.append(f"- `{full}` · {sz}KB · {first_line(os.path.join(dp, n)) if n.endswith(('.md', '.py')) else ''}")
        lines.append("")
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))
    print(f"{len(files)} files, {untranslated} without translation, {len(missing)} table entries with no file: {missing}")


if __name__ == "__main__":
    sys.exit(main())
