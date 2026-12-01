"""מנגנון ניסוח ההקשר (owner 23.11 evening) — the tables of contents by KIND, so a hosted AI picks the one it needs instead of
receiving everything: tools / code / groups / personal. Pure software, no AI.

The owner: "providers that cannot find files, or do not know where they are — a sign of an inaccurate table of contents. Tools,
code, groups and personal information are different tables and must be split as such, for the right reading and pulling by the
hosted AI." Started with Groq only (a 'lean' provider, or providers.json "context_map": "typed"); opened to all later.

Files: agent/home/index/{tools,code,groups,personal}.md (rebuilt when older than an hour or when a source changed).
Search: the bridge tool index_search (bridge_direct) — a kind and words, the matching lines with their section; no words = the
section headings. Every path outside the bridge folder is written in full (Gemini 23.11 14:09 ran `dir ppe-tracker/` from the
bridge folder: the map said `ppe-tracker\\...` and the folder is <<YB_HOME_FWD>>/ppe-tracker)."""
import json
import math
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HOME = os.path.join(HERE, "home")
DIR = os.path.join(HOME, "index")
FILES_INDEX = os.path.join(HOME, "FILES-INDEX.md")
KINDS = {
    "tools": ("כלים", "כלי הווצאפ, כלי הגשר, ארגזי הכלים והסקריפטים — איך עושים משהו"),
    "code": ("מידע הקוד", "קבצי הגשר והתוספים: נתיב מלא, שם ותיאור — איפה משהו ממומש או נשמר"),
    "groups": ("מידע קבוצות", "כל קבוצה: מטרה, כללים, תקציר, אוטומציות ותיקיות התוסף — מה קורה בקבוצה ומאיפה הנתונים שלה"),
    "personal": ("מידע אישי", "יקיר, אנשים וכינויים, העדפות, מילון, זיכרון ארוך — מי זה ומה יקיר ביקש"),
    "capabilities": ("מקרא יכולות", "מה הגשר יודע לעשות ובאיזה כלי, המנגנונים, האוטומציות, הפקודות ומה נוסף לאחרונה — לפני 'אין לי גישה'"),
    "now": ("מה רץ עכשיו", "האוטומציות ושעותיהן, הבקשות הפתוחות של יקיר לפי קבוצה, הספק בכל קבוצה והסנכרון האחרון"),
}
MAX_AGE = 3600


def path(kind):
    return os.path.join(DIR, f"{kind}.md")


def _fwd(p):
    return os.path.normpath(p).replace("\\", "/")


def _rel(p):
    """Owner 25.11.2026 (30+ requests): every path in every index is FULL, never relative."""
    return _fwd(os.path.abspath(p))


_REL_TOP = r"(?:tools|agent|dash|whatsapp-bridge|whatsapp-mcp-server|research|secrets|outbox|ppe-tracker)"


def absolutize(text):
    """Owner 25.11.2026 (30+ requests: "full paths, never relative"): rewrites every relative path of the bridge folder in a text
    (tools/x.py, agent/home/x.md, research/..., root *.md files) to the full path. Already-full paths are left as they are."""
    root = _fwd(ROOT)
    try:
        top_md = [n[:-3] for n in os.listdir(ROOT) if n.endswith(".md") and os.path.isfile(os.path.join(ROOT, n))]
    except OSError:
        top_md = []
    pre = r"(?<![\w/.:\\])"
    text = re.sub(pre + r"(" + _REL_TOP + r"/[\w./\-]*[\w/])", lambda m: root + "/" + m.group(1), str(text or ""))
    if top_md:
        text = re.sub(pre + "(" + "|".join(re.escape(n) for n in sorted(top_md, key=len, reverse=True)) + r"\.md)", lambda m: root + "/" + m.group(1), text)
    return text


def _sections(md):
    """FILES-INDEX.md as {heading: [lines]}."""
    out, cur = {}, None
    for line in md.splitlines():
        if line.startswith("## "):
            cur = line[3:].strip()
            out[cur] = []
        elif cur and line.startswith("- "):
            out[cur].append(line)
    return out


def _head(kind):
    he, what = KINDS[kind]
    return [f"# תוכן עניינים — {he}", "",
            f"{what}. נבנה אוטומטית ב-agent/context_index.py (אל תערוך ידנית).",
            f"כל הנתיבים מלאים (מוחלטים), בתוך תיקיית הגשר {_fwd(ROOT)} ומחוצה לה — כתוב אותם כמו שהם. אין נתיבים יחסיים.",
            "חיפוש: bridge_call index_search {\"kind\": \"" + kind + "\", \"q\": \"מילים\"}", ""]


def _plugin_dirs(a):
    seen = []
    for p in (a.CFG.get("plugins") or []):
        d = os.path.dirname(os.path.abspath(os.path.expanduser(p)))
        if d not in seen:
            seen.append(d)
    return seen


# Hebrew words for the tools whose own description is English, so a Hebrew request finds them (search is by words)
HE_TOOLS = {
    "search_contacts": "חיפוש איש קשר לפי שם או טלפון", "list_messages": "הודעות של שיחה או קבוצה, לפי תאריך ושולח",
    "list_chats": "רשימת שיחות וקבוצות", "get_chat": "פרטי שיחה לפי מזהה", "get_direct_chat_by_contact": "שיחה פרטית לפי טלפון",
    "get_contact_chats": "כל השיחות של איש קשר", "get_last_interaction": "ההודעה האחרונה עם איש קשר",
    "get_message_context": "ההודעות סביב הודעה מסוימת", "send_message": "שליחת הודעה (לאחרים — טיוטה לאישור יקיר)",
    "send_file": "שליחת קובץ, תמונה, מסמך או PDF", "send_audio_message": "שליחת הודעה קולית", "download_media": "הורדת מדיה וקובץ מצורף מהודעה",
    "get_status": "מצב החיבור לווצאפ", "search_all": "חיפוש טקסט בכל ההודעות והתמלולים", "sms_index": "SMS תוכן עניינים לפי שולח",
    "sms_search": "חיפוש SMS", "sms_show": "SMS מלא", "phone_who": "מי זה — כל מה שידוע על אדם", "phone_calls": "יומן שיחות טלפון",
    "phone_events": "יומן ופגישות מהטלפון", "phone_search": "חיפוש בקטלוג הטלפון: אנשים, אימייל, יומן", "phone_index": "אנשים לפי קשר אחרון",
    "list_transcripts": "תמלולי הודעות קוליות", "list_polls": "סקרים והצבעות", "list_drafts": "טיוטות שממתינות לאישור",
    "react_to_message": "תגובת אייקון להודעה", "recent_messages": "15 ההודעות הקודמות בשיחה הזו",
    "history_search": "זיכרון ארוך: חיפוש בכל ההודעות והתשובות הקודמות (תזכר, שכחת, אמרתי לך)",
    "draft_message": "הודעה או קובץ לאדם או לקבוצה אחרת — טיוטה לאישור, דוח כ-PDF אחד",
    "run_command": "הרצת פקודת PowerShell במחשב הגשר", "read_file": "קריאת קובץ", "write_file": "כתיבת קובץ", "edit_file": "עריכת קובץ",
    "list_files": "רשימת קבצים לפי תבנית בתיקייה", "search_text": "חיפוש טקסט בתוך קבצים", "fetch_url": "קריאת דף אינטרנט",
    "index_search": "תוכני העניינים לפי סוג",
    "web_search": "חיפוש ברשת / באינטרנט / בגוגל — מידע עדכני, מחירים, חדשות", "browser_open": "פתיחת אתר או דף בדפדפן כרום אמיתי וקריאת התוכן",
    "browser_read": "קריאת הדף הפתוח בדפדפן", "browser_click": "לחיצה על כפתור או קישור בדפדפן", "browser_type": "הקלדה בטופס בדפדפן",
    "browser_screenshot": "צילום מסך של הדף הפתוח בדפדפן — איך האתר נראה", "phone_status": "מצב הטלפון: מחובר, סוללה, מסך",
    "phone_screenshot": "צילום מסך של הטלפון", "phone_notifications": "התראות שמוצגות בטלפון", "phone_call_log": "שיחות אחרונות מהטלפון (חי)",
    "phone_apps": "אפליקציות מותקנות בטלפון", "phone_tools_index": "תוכן עניינים של כלי הטלפון והווצאפ",
    "capabilities": "מקרא היכולות — מה הגשר יודע ובאיזה כלי",
    "gov_vehicle": "פרטי רכב ממאגר כלי רכב ברישוי (שנתון, טסט, בעלות, תו נכה)",
    "gov_company": "רשם החברות: פרטי חברה לפי שם או ח.פ (סטטוס, כתובת)",
    "gov_disabled_badge": "בדיקת תו נכה לרכב במאגר משרד התחבורה",
    "gov_shabbat": "זמני כניסת/יציאת שבת, פרשת שבוע ותאריך עברי",
    "phone_tap": "לחיצה על נקודה במסך הטלפון",
    "phone_swipe": "גלילה או משיכה במסך הטלפון",
    "phone_key": "לחיצה על מקש מערכת בטלפון (בית, חזור, כיבוי)",
    "phone_type": "הקלדת טקסט בעברית ובאנגלית בטלפון",
    "phone_click_text": "איתור טקסט במסך הטלפון ולחיצה עליו",
    "phone_open_app": "פתיחת אפליקציה בטלפון לפי שם או חבילה",
    "phone_kill_app": "סגירה מאולצת של אפליקציה בטלפון",
    "phone_call": "חיוג ישיר למספר טלפון מהמכשיר",
    "phone_end_call": "ניתוק שיחה בטלפון",
    "phone_set_torch": "הדלקה או כיבוי של פנס הטלפון",
    "legal_cases": "מעקב תיקים פעילים בנט המשפט (69904-08-26, 23735-10-26)",
    "legal_court_mail": "הודעות דואר ועדכונים אחרונים מבית המשפט ומנט המשפט",
    "legal_prefile_check": "בדיקת פקיד הגשות לפני הגשה לנט המשפט (מניעת הגשות שגויות)",
    "legal_search": "חיפוש טקסט חופשי בתיק המשפטי, סיכומים והחלטות",
    "media_sticker": "יצירת מדבקת WhatsApp מכל תמונה (512x512 WebP עם שקיפות)",
    "media_cut_video": "חיתוך וידאו מהיר ללא איבוד איכות (ffmpeg stream copy)",
    "media_extract_audio": "חילוץ פס קול מסרטון לקובץ MP3 או OGG",
    "media_auto_subtitle": "תמלול וידאו בעברית והטבעת כתוביות צרובות על הסרטון",
    "doc_render_typst": "הפקת מסמך או דוח PDF מעוצב ברמה גבוהה ב-Typst",
    "doc_render_card": "הפקת כרטיס מידע ויזואלי כתמונת PNG לשיתוף בווצאפ",
    "audio_speak": "קריינות עברית טבעית (edge-tts + phonikud) לקובץ שמע לווצאפ",
    "audio_briefing": "מהדורת שמע יומית מרוכזת (מזג אוויר, לוז, עדכונים)",
    "gmail_search": "חיפוש במייל של יקיר (Gmail)", "gmail_read": "קריאת מייל מלא", "gmail_attachments": "הורדת קבצים מצורפים ממייל",
    "gmail_send_attachments": "שליחת הקבצים המצורפים של מייל ליקיר בווצאפ", "invoice_search": "חיפוש בחשבוניות לפי משמעות (OCR עברית+אנגלית)", "invoice_summary": "סיכום חשבוניות לפי ספק/חודש/תיבה", "invoice_show": "חשבונית אחת: שדות + טקסט מלא", "tasks_list": "המשימות הפתוחות (Google Tasks, כל החשבונות)", "task_add": "משימה חדשה / תזכורת (Google Tasks)", "task_done": "סימון משימה כבוצעה", "agenda": "מה ביומן (כל היומנים של כל החשבונות)", "drive_search": "חיפוש בדרייב לפי תוכן", "drive_send": "שליחת קובץ מהדרייב לווצאפ", "expenses_month": "הוצאות חודש לפי ספק מול החודש הקודם", "identity_who": "מי זה לפי שם/כינוי (מקרא הזהויות)", "identity_alias_add": "לימוד כינוי חדש לאדם (כשיקיר מתאר אדם בשם חדש)", "identity_alias_remove": "הסרת כינוי שגוי", "important_people": "רשימת האנשים החשובים (לכל ההתראות)", "important_add": "הוספת אדם חשוב", "important_remove": "הסרת אדם חשוב", "who_is_email": "מי זה לפי כתובת מייל", "gmail_newsletters": "דוח דיוור לפי שולח ותיבה (כמה, כמה לא נפתחו)", "gmail_label": "תווית ג'ימייל לפי חיפוש", "gmail_draft": "טיוטת מייל (לא נשלחת; יקיר שולח)", "gmail_trash": "הצעת מחיקה לפח (כרטיס אישור בווצאפ; יקיר עונה מחק)", "gmail_archive": "ארכוב מיילים מהתיבה (לא מחיקה)", "nas_search": "חיפוש בקבצי ה-NAS של יקיר לפי שם, נתיב ותוכן טקסט (קריאה בלבד)", "google_api": "שליטה מלאה בגוגל של יקיר: Drive, Docs, Sheets, Slides, Tasks, אנשי קשר, יומן, ג'ימייל (מחיקה ושליחה חסומות)", "phone_audio": "אוזני הגשר בטלפון: הקלטת שיחות ורשמקול דרך scrcpy, ניקוי רעש, תמלול עברי, תקציר יומי", "phone_access": "הדלת של הגשר לטלפון: להרים ערוצים, להדליק מסך, לפתוח נעילה, Shizuku, כיול, לחיצה לפי טקסט", "calendar_events": "אירועים ביומני גוגל של יקיר",
    "calendar_add": "הוספת אירוע ליומן גוגל של יקיר (רק לבקשתו)",
    "calendar_create_ics": "יצירת קובץ זימון פגישה (.ics) לשיתוף בווצאפ",
    "calendar_add_reminder": "הוספת תזכורת מתוזמנת למערכת ה-SQLite של הגשר",
    "calendar_list_reminders": "הצגת רשימת התזכורות הממתינות",
    "desktop_search_files": "חיפוש קבצים מיידי בכל המחשב (Everything / es.exe)",
    "context_recommend_tools": "המלצה פרואקטיבית על כלים מתאימים מהארגז למשימה נוכחית",
    "context_health_audit": "בדיקת בריאות ואיכות ההקשר המוזרק וציון ביצועים",
}


# Owner 23.11 22:30: OpenCode answered "I have no access to weather forecasts" — the bridge has two weather tools, and the owner had to
# tell it. The legend of capabilities, by the words a request uses: what the bridge HAS (and the tool), and what it does NOT have —
# then the AI completes it with its own means (its web search, fetch_url) and says that it did. Kept by hand: a new tool = a new line.
CAPS = [
    ("מזג אוויר / תחזית / טמפרטורה / גשם", "ארגמן ובקעת הירדן: run_command `uv run -q --no-project python -I -X utf8 tools/weather_forecast.py` (Open-Meteo, 3 ימים, הודעה מעוצבת) · כל מקום (גם ארגמן; עכשיו ותחזית עד 7 ימים): bridge_call get_weather {\"location\": \"<מקום בעברית או באנגלית>\", \"days\": 3}, או בפקודה: `uv run -q --no-project python -I -X utf8 tools/box/shared/get_weather/main.py \"<מקום>\" 3` (Open-Meteo)"),
    ("חיפוש ברשת / אינטרנט / גוגל / מחירים / חדשות / מידע עדכני", "web_search {\"query\": \"...\"} (3 מנועים בזה אחר זה; בעברית Jina ראשון) · קריאת דף: fetch_url"),
    ("לפתוח אתר / לראות איך דף נראה / קובץ HTML / צילום מסך של אתר", "browser_open · browser_screenshot · browser_click · browser_type (כרום אמיתי של הגשר) · צילום מלא לקובץ: tools/web_view.py <url> <תיקייה> [--full]"),
    ("לקרוא / לראות / לחפש הודעות ווצאפ, גם של יקיר וגם של הבינה", "list_messages (שיחה), search_all (חיפוש בכל השיחות והתמלולים), recent_messages, get_message_context — ההודעות נשמרות חי; 'לא רואה את ההודעות' נכון רק אחרי שהכלי הופעל וחזר ריק"),
    ("להמשיך עבודה שבינה אחרת התחילה / נגמרה המכסה באמצע", "תקציר הסשן (למעלה) ← recent_messages ← history_search לפי נושא ← מה נשמר בפועל: run_command `git log --oneline -15` · נושאים של כל הבינות: Y:/YB-bridge-memory/_bridge/topics-index.md"),
    ("טלפון של יקיר: מצב, צילום מסך, התראות, אפליקציות", "phone_status · phone_screenshot · phone_notifications · phone_apps (דרך ADB; לא מחובר — הכלי אומר). תקלת חיבור מדווחת רק לקבוצת לוג הגשר, לא בפתיחת תשובה"),
    ("בקשות פתוחות / מה לא טופל / מה חסר", "tools/asks.py list|done|not · bridge_call index_search {\"kind\": \"now\"}"),
    ("חישוב / מתמטיקה / אי ודאות / כיול / סטטיסטיקה", "run_command עם python (numpy, pandas מותקנים — tools/toolbox.py search) — מחשבים בקוד ומציגים את החישוב, לא מהראש"),
    ("קורס EOD / מבחן / למידה", "<<YB_HOME_FWD>>/whatsapp-mcp/research (קורס EOD: מקורות, בנייה, QA) · המשך עבודה: HANDOFF בתיקיית הקורס"),
    ("מי זה / טלפון / איש קשר / כינוי", "חובה לפני זיהוי אדם, פנייה אליו או טיוטה בשמו: בדיקה במאגר הזהויות — מסד התרגום והכינויים של כל אדם (טבלת people ב-agent.db: איש קשר, שם בווצאפ, כינוי, תפקיד, שם בקובץ החברה ועמודת extra להוספות). כלים: bridge_call phone_who · tools/people.py who <שם|טלפון|LID> · people.py report (שמות שלא זוהו, אנשים בלי תפקיד, סתירות). לא ברור — שואלים את יקיר, לא מנחשים."),
    ("יומן / פגישות / אירועים", "bridge_call phone_events · phone_search"),
    ("שיחות טלפון", "bridge_call phone_calls"),
    ("SMS", "קריאה: sms_search / sms_show / sms_index · שליחה: tools/sms_send.py (טיוטה לאישור יקיר)"),
    ("מייל / ג'ימייל", "tools/gmail.py (קריאה, חיפוש, טיוטות)"),
    ("תזכורת ליקיר", "tools/wa_remind.py add|list|done|cancel|snooze"),
    ("הודעה לאדם או לקבוצה אחרת", "bridge_call draft_message (טיוטה לאישור; הגשר מעצב וחותם)"),
    ("קובץ / PDF / תמונה לשלוח", "bridge_call send_file (בשיחה הזו) · draft_message (לאחרים)"),
    ("הודעה קולית / תמלול", "list_transcripts (תמלולים קיימים) · send_audio_message"),
    ("סקר / הצבעות", "bridge_call list_polls"),
    ("גיליון מקטע D / נוכחות", "tools/gsheet.py (קריאה) · tools/gsheet_write.py (כתיבה) · מבנה הקובץ, חוקיות, צבעים, מי כותב מה: agent/home/SHEET-KNOWLEDGE.md (לא בודקים מחדש)"),
    ("זיכרון / מה אמרתי / שכחת", "bridge_call history_search · recent_messages"),
    ("שם קבוצה / פרטי קבוצה", "bridge_call get_group_info · set_group_name (רק בבקשה מפורשת של יקיר)"),
    ("תקלה / לוג", "tools/fault_log.py list (הגשר כותב ללוג בעצמו; בינה רק קוראת)"),
    ("קובץ PDF — לקרוא / לראות / לחלץ תמונות או טקסט", "tools/pdf_read.py info|text|render|images <pdf> (הרצה: python -X utf8, pymupdf מותקן בנייח; עמוד בלי טקסט = סרוק: render ל-PNG וקריאה בעין). פירוט: AI-KNOWLEDGE.md סעיף 12"),
    ("הקשרי אייקונים — איזה אייקון מתאים להקשר, הקשרים של אייקון, הוספת הקשר (אותו מנגנון של הודעת המצב)", "tools/emoji_contexts.py for <תיאור>|show <אייקון>|word <מילה>|add <אייקון> <מילים>|stats; המקור agent/emoji_legend.json + emoji_contexts_extra.json"),
    ("ארגז הכלים החיצוניים (ספריות ותוכנות: PDF, OCR, אופיס...) — מה מותקן, מה מוצע, איך מוסיפים", "tools/toolbox.py list|search <מילים>|check|add (הרישום: tools/toolbox.json). כלי מסומן 💡 הוא רק מוצע: אין אומרים 'אין לי יכולת' — מציעים ליקיר להוריד, והורדה רק באישורו. פירוט: AI-KNOWLEDGE.md סעיף 14"),
    ("טפסי החתמת ציוד חתומים / חבילת טפסים לבר נוי / חתימת יקיר על טופס", "tools/forms_bundle.py --list|--add|--rename|--stamp|--build|--sync · tools/sign_form_link.py (קישור לטופס עם כל פרטי העובד). שמות בכל עמוד: ppe-tracker/signed_forms_bundle/names.json. פירוט: AI-KNOWLEDGE.md סעיף 12"),
    ("מחשב אחר: נייח (ybhw) / לפטופ (4-MINE), ssh, מה בכל מחשב", "AI-KNOWLEDGE.md סעיף 13 — פקודות מוכנות, מלכודות של cmd.exe, מה משותף ומה לא"),
    ("ספק בינה חדש", "/הוספת ספק חדש — אשף בשלבים בכל קבוצה, בלי בינה: שם, כתובת, מפתח (נשמר רק ב-secrets), בדיקת מודלים ותשובה אמיתית, ואז /N"),
    ("כלי שאין בגשר", "בנה אותו לתוך הגשר: save_tool (ארגז הכלים שלך; shared=true לכולם), כדי שיעבוד גם בלי בינה"),
    ("שליטה מלאה בטלפון הנייד: לחיצה, הקלדה, גלילה, חיוג, פנס, פתיחת אפליקציות", "phone_tap, phone_swipe, phone_key, phone_type, phone_click_text, phone_open_app, phone_kill_app, phone_call, phone_end_call, phone_set_torch · tools/phone_control.py (שליטה מלאה באנדרואיד דרך ADB ללא מגבלות)"),
    ("נט המשפט / התיק המשפטי של יקיר / דואר בית משפט / בדיקת הגשות", "legal_cases, legal_court_mail, legal_prefile_check, legal_search · tools/legal_net_mishpat.py (מחובר ל-<<YB_HOME_FWD>>/Desktop/התיק המשפטי - הכל במקום אחד; תיקים פעילים: 69904-08-26 ו-23735-10-26; מונע הגשה לתיקים סגורים)"),
    ("מאגרי מידע ממשלתיים: רכבים, רשם החברות, תווי נכה, זמני כניסת שבת", "gov_vehicle, gov_company, gov_disabled_badge, gov_shabbat · tools/gov_israel.py (שאילתות חיות ל-Data.gov.il ו-Hebcal ללא מפתח)"),
    ("מייל / ג'ימייל / אימייל / יומן גוגל / פגישה / אירוע ביומן", "gmail_search, gmail_read, gmail_attachments, gmail_draft (טיוטה בלבד — יקיר שולח), gmail_trash (הצעה + כרטיס; נמחק לפח רק על מחק), gmail_archive, calendar_events, calendar_add · tools/gmail.py — כל התיבות שמחוברות לגשר (work = yakirb@4-mine.com, personal = wallaboohi@gmail.com, ועוד שיתווספו); gmail_search ו-gmail_archive עוברים על כולן ומסמנים account; read/trash מוצאים לבד את התיבה; בתשובה תמיד לציין מאיזו תיבה · חשבוניות: תווית 'חשבוניות' בכל תיבה + קבצים ב-Documents\\חשבוניות + invoice_search/summary/show · מקרא זהויות חי: agent/home/IDENTITIES.md + identity_who / identity_alias_add (כל כינוי חדש שיקיר אומר על אדם -> identity_alias_add) · אנשים חשובים: רשימה אחת (identity.py important: important_people.json + config + push_important, מיילים מאנשי הקשר בגוגל ובטלפון) לשיחה שלא נענתה, הודעת ווצאפ, SMS ומייל · בסוכן: mail_watch = התראה על מייל חשוב, ארכוב יומי של פרסומות, התראה כשתיבה מתנתקת; יומי: חשבוניות (תווית + קבצים ל-Documents\חשבוניות), תוויות מ-mail_labels, שולחים מושתקים; שבועי (ראשון 08:00): כרטיס ביטול מינויים + הצעת מחיקה לקבצים גדולים וישנים"),
    ("מה ווצאפ מאפשר / יכולות ומגבלות ווצאפ / סקר, אירוע, מיקום, ערוץ, קהילה, הודעות נעלמות, עריכה, מחיקה", "תוכן העניינים של ווצאפ: agent/home/whatsapp-capabilities.md — לכל יכולת: מצב בגשר, הכלי או נקודת הקצה, והמגבלה (28.11)"),
    ("מדבקות לווצאפ / חיתוך וידאו / כתוביות בעברית לסרטון / חילוץ שמע", "media_sticker, media_cut_video, media_extract_audio, media_auto_subtitle · tools/media_editor.py (מבוסס ffmpeg, pillow, rembg ו-ivrit-whisper)"),
    ("הפקת מסמכי PDF רשמיים / חוזים / כרטיסי אינפוגרפיקה ודוחות", "doc_render_typst, doc_render_card · tools/doc_twins.py (מנוע Typst ב-<<YB_HOME_FWD>>/tools/bin/typst.exe וכרטיסי Playwright לתמונות PNG בווצאפ)"),
    ("הקראה חיה של טקסט / הודעה קולית בווצאפ / מהדורת שמע יומית", "audio_speak, audio_briefing · tools/audio_digest.py (מבוסס edge-tts בעברית טבעית ו-phonikud-onnx להודעות .ogg לווצאפ; מנועי הקראה לגלגל ב-tools/tts_engines.py: Gemini ← ElevenLabs ← מקומי ← edge, בחירה ידנית ב-config tts_engine)"),
    ("זימון פגישה ליומן / קובץ ICS / תזכורות מתוזמנות בווצאפ", "calendar_create_ics, calendar_add_reminder, calendar_list_reminders · tools/calendar_reminders.py (קובץ .ics שנפתח בלחיצה ביומן, ומנוע SQLite agent/reminders.db)"),
    ("חיפוש קבצים מהיר בכל המחשב (בכל הכוננים)", "desktop_search_files · tools/desktop_search.py (מבוסס Everything CLI es.exe וחיפוש מקומי מהיר)"),
    ("המלצת כלים פרואקטיבית / בריאות ואיכות ההקשר / כלים שלא נוצלו", "context_recommend_tools, context_health_audit · tools/context_optimizer.py (סורק את ארגז הכלים ומציע ליקיר כלים רלוונטיים כדי שלא יישכחו)"),
]
CAPS_RULE = ("לפני שאתה עונה 'אין לי גישה' או 'אני לא יכול' — חפש כאן. יש כלי: השתמש בו. אין כלי בגשר: השלם בכלים שלך "
             "(חיפוש ברשת, fetch_url) וכתוב שזה לא מכלי של הגשר. לעולם לא 'אין לי גישה' בלי לבדוק את המקרא. "
             "לפני תשובה שלילית על יכולת: הרץ `toolbox.py search <מילים>` או `bridge_call index_search {\"kind\":\"capabilities\",\"q\":\"<מילים>\"}` וציין מה בדקת; כלי מוצע אינו יכולת קיימת.")


# Owner 25.11 (the careful check of the tables): the code table knew files, not subjects — "where is the code of the lunch order" found
# nothing. By subject, then the file. Paths are checked by the test; a moved file fails it.
CODE_TOPICS = [
    ("הסוכן: קבלת הודעה, תור, הרצת בינה, תשובה, הודעת מצב / סטטוס / התקדמות", "agent/agent.py"),
    ("ספקים: חיבור, כלים לספק, לולאת הכלים, מעבר ספק, מכסה", "agent/bridge_direct.py · agent/providers.json · agent/provider_wizard.py (הוספת ספק)"),
    ("שומר תשובות: הבטחה בלי ביצוע, תשובה חוזרת, תקציר פגום", "agent/answer_guard.py"),
    ("הקשר / תוכני עניינים / מקרא יכולות / מפת הגשר", "agent/context_index.py"),
    ("טיוטות, כרטיס אישור, שליחה", "whatsapp-bridge/sync_extras.go · tools/wa_send.py · tools/wa_draft_card.py"),
    ("הגשר עצמו (Go): חיבור ווצאפ, שמירת הודעות, API", "whatsapp-bridge/main.go · whatsapp-bridge/api_extra.go"),
    ("כלי הווצאפ, הדפדפן, החיפוש והטלפון לבינות (שרת MCP)", "whatsapp-mcp-server/main.py · whatsapp-mcp-server/browser.py"),
    ("לוח הבקרה / דשבורד / ממשק", "dash/server.py · dash/static/app.js · dash/static/index.html"),
    ("נוסחי הודעות הגשר שיקיר ערך", "agent/owner_texts.py · agent/owner_texts.json"),
    ("אייקונים והקשרים / להבה", "agent/emoji_icons.py · agent/emoji_legend.json · tools/emoji_contexts.py"),
    ("פסי התקדמות", "agent/progress_bars.py · tools/build_progress_bars.py"),
    ("תחזית / מזג אוויר", "tools/weather_forecast.py"),
    ("בקשות פתוחות / נושאים", "agent/asks.py · tools/asks.py"),
    ("זיכרון ארוך / היסטוריה", "agent/history.py"),
    ("זיהוי אנשים / כינויים", "tools/people.py · tools/phone_db.py"),
    ("סנכרון בין המחשבים / מראה ללפטופ", "tools/sync_job.py · tools/peer_sync.py"),
    ("שחרור גרסה / עדכון", "tools/release.py · tools/update.py"),
    ("לוג תקלות", "tools/fault_log.py"),
    ("מאגרי מידע ישראליים (רכבים, חברות, תו נכה, שבת)", "tools/gov_israel.py"),
    ("שליטה מלאה בטלפון (לחיצה, הקלדה, חיוג, פנס)", "tools/phone_control.py"),
    ("נט המשפט והתיק המשפטי של יקיר", "tools/legal_net_mishpat.py"),
    ("עריכת מדיה, וידאו, מדבקות וכתוביות", "tools/media_editor.py"),
    ("מחולל מסמכים Typst וכרטיסי אינפוגרפיקה", "tools/doc_twins.py"),
    ("הקראה חיה עבור הגשר ומהדורת שמע", "tools/audio_digest.py"),
    ("זימוני פגישות (.ics) ותזכורות חי", "tools/calendar_reminders.py"),
    ("חיפוש קבצים במחשב (Everything)", "tools/desktop_search.py"),
    ("מיטוב הקשר והמלצת כלים פרואקטיבית", "tools/context_optimizer.py"),
]
PLUGIN_TOPICS = [
    ("הזמנת האוכל / ציפורה / ארוחת צהריים", "segment_d_auto.py (lunch_tick, run_lunch) · lunch_rules.py · segment_d.json"),
    ("נוכחות / תזכורות נוכחות / אישורי קבלה", "segment_d_auto.py · segment_d.json"),
    ("דוח יומי / PDF", "daily_report_plus.py"),
    ("רכז לינה / קבלת חדר / מסירת חדר", "rooms/flow.py · rooms/messages.json · rooms/PROJECT.md"),
    ("עורך האוטומציות (תצוגת ווצאפ, פורט 8796)", "automation_editor.py"),
]


def code_topic_lines(a):
    full = lambda where, base: " · ".join(re.sub(r"^([\w./-]+\.\w+)", lambda m: _fwd(os.path.join(base, m.group(1))), w.strip()) for w in where.split(" · "))
    L = ["## לפי נושא — איפה הקוד של… (חפש כאן ראשון)"] + [f"- {k} ← {full(v, ROOT)}" for k, v in CODE_TOPICS]
    for d in _plugin_dirs(a):
        L += [f"- {k} ← {full(v, d)}" for k, v in PLUGIN_TOPICS if os.path.exists(os.path.join(d, v.split(" ")[0]))]
    return L + [""]


def _doc_line(path):
    """The first line of a file's docstring or heading: what a plugin file is (its own words)."""
    try:
        head = open(path, encoding="utf-8", errors="replace").read(1500)
    except OSError:
        return ""
    m = re.search(r'^\s*(?:#[^\n]*\n\s*)*[rRuU]?"""\s*([^\n]+)', head) or re.match(r"#+ ([^\n]+)", head)
    return m.group(1).strip().strip('"')[:140] if m else ""


def caps_lines():
    return ["## מקרא יכולות — מה יש בגשר ובאיזה כלי (חפש כאן ראשון)", f"- {CAPS_RULE}"] + [f"- {k} ← {v}" for k, v in CAPS] + [""]


def caps_map_line():
    """The legend inside every provider's map (not only the typed one): OpenCode never opened a file before saying 'no access'."""
    return ("• מקרא יכולות הגשר (מה יש ובאיזה כלי; המלא, עם המנגנונים, האוטומציות, הפקודות ומה נוסף לאחרונה: "
            "bridge_call capabilities {\"q\": \"<מילים>\"} או agent/home/index/capabilities.md): " + CAPS_RULE + "\n"
            + "\n".join(f"  – {k} ← {v}" for k, v in CAPS))


# Owner 24.11: "the legend of capabilities as a TOOL, updated with the development stages; add the mechanisms and more". The kind
# "capabilities" — written by hand: what a request asks (CAPS) and the bridge's mechanisms (MECHANISMS, each with where it lives);
# built by itself on every rebuild: the automations of every group, the WhatsApp commands, and what was added to the code in the
# last 7 days (git) — so a new stage of development shows up without anyone editing the legend.
MECHANISMS = [
    ("טיוטה לאישור", "כל הודעה לאדם אחר או לקבוצה אחרת יוצאת כטיוטה לאישור יקיר (send_policy); אוטומציה מוחרגת יוצאת לבד", "whatsapp-bridge/store/send_policy.json · bridge_call draft_message"),
    ("מראה בקבוצת הלוג", "כל הודעה מוחרגת וכל טיוטה מאושרת שיצאה — הודעה נלווית בקבוצת לוג הגשר (כלל ברזל)", "agent/agent.py draft_mirror_watch · <<YB_HOME_FWD>>/ppe-tracker/segment_d_auto.py mirror_note"),
    ("נושאים פתוחים", "כל בקשה של יקיר נשמרת עד שיש לה מענה; קומיט רק נרשם עליה", "agent/asks.py · /פתוחים · tools/asks.py done|not"),
    ("זיכרון ארוך", "כל הודעה וכל תשובה נשמרות בכונן Y, חיפוש לפי מילים, נושא ותאריכים", "bridge_call history_search · Y:/YB-bridge-memory"),
    ("תקציר סשן", "הגשר מתקצר את השיחה לזיכרון לפני איפוס הסשן אצל הספק", "agent/home/handoff_*.md (handoff_path)"),
    ("מנגנון ניסוח ההקשר", "תוכני עניינים לפי סוג, נפתחים לפי צורך (כולל המקרא הזה)", "agent/context_index.py · bridge_call index_search · bridge_call capabilities"),
    ("כיווץ תשובות קודמות", "LLMLingua-2 מכווץ את תשובות הבינה בהקשר (ניסוי, Groq בלבד); מילים של יקיר ונתיבים לא מתכווצים", "tools/compress_server.py (פורט 8797)"),
    ("בחירת ספק", "מעבר ספק רק בפקודה של יקיר; שם הקבוצה מתעדכן לפי הספק; מכסה יומית נעצרת ב-90%", "/ספק · /מודל · agent/providers.json"),
    ("לוג תקלות מרכזי", "כל תקלה של כל ספק ושל הגשר, עם תיקון ואימות", "whatsapp-bridge/store/faults.jsonl · tools/fault_log.py"),
    ("סנכרון בין המחשבים", "כל שעה עגולה: קוד דרך hub, קבצים דרך peer_sync בלי דריסה", "tools/sync_job.py · agent/home/SYNC-LOG.md"),
    ("שומר המסד", "מסד הסוכן ב-WAL; נעילה ארוכה מתגלה ומדווחת", "agent/agent.py db_lock_watch"),
    ("פיקוח", "מה נשלח לספק, מה הוא פתח ומה נשכח", "/פיקוח · agent/supervision.log"),
    ("פרומט קבוע של יקיר", "מי הוא ומה הוא מצפה — לכל בינה", "/פרומט · agent/home/OWNER-PROMPT.md"),
    ("מאגר זהויות", "מסד התרגום והכינויים של כל אדם: איש קשר בטלפון, שם בווצאפ, שם עסק וכינוי של יקיר — בלי מיזוג ובלי דריסה. חובה לבדוק לפני פנייה/טיוטה לאדם", "tools/people.py who|nick|role|extra|sync-segment|report · phone_who · agent.db people"),
    ("תמלול והקראה", "הודעה קולית מתומללת לבד; 🛞 מקריא; 🔥 להבה — תוכנה, בלי בינה", "list_transcripts · /🛞"),
    ("עורך האוטומציות", "כל נוסח, שעה ופרט של אוטומציה — עריכה בתצוגת ווצאפ, בלי בינה", "<<YB_HOME_FWD>>/ppe-tracker/automation_editor.py (http://127.0.0.1:8796)"),
]


_MOJIBAKE_RE = re.compile(r"[\uFFFD\u2500-\u259F]")  # replacement char / box-drawing = broken encoding, never real Hebrew commit text


def _readable_subject(s):
    """Owner 24.11 (M-003/A-001): git history can hold mojibake subjects; showing them pollutes the legend. Skip unreadable subjects
    instead of inventing text. Keep the filter narrow so real Hebrew subjects are not dropped."""
    s = " ".join(str(s or "").split())
    if not s or not re.search(r"[֐-׿]", s):
        return ""
    if _MOJIBAKE_RE.search(s):
        return ""
    # Another signal: many C1/Latin-1 control-like chars mixed with Hebrew often means mis-decoded bytes.
    weird = sum(1 for c in s if "\u00C0" <= c <= "\u00FF" or "\u0100" <= c <= "\u024F")
    if weird >= 3 and weird * 3 >= max(1, len(s)):
        return ""
    return s


def _git_recent(repo, days=7, limit=25):
    import subprocess
    try:
        out = subprocess.run(["git", "-C", repo, "log", f"--since={days}.days", "--date=format:%d.%m", "--format=%ad\x1f%s"],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20).stdout
    except Exception:
        return []
    rows = [l.split("\x1f", 1) for l in out.splitlines() if "\x1f" in l]
    clean = []
    for d, s in rows:
        s = _readable_subject(s)
        if s:
            clean.append((d, s))
        if len(clean) >= limit:
            break
    return clean  # Hebrew subjects only; mojibake/merges/English skipped


def _segment_areas(plugin_dirs):
    for d in plugin_dirs:
        f = os.path.join(d, "segment_d_auto.py")
        try:
            src = open(f, encoding="utf-8").read()
        except OSError:
            continue
        m = re.search(r"AREA_HE\s*=\s*\((.*?)\)\s*\n\S", src, re.S)
        if m:
            return re.findall(r'\("([^"]+)",\s*"([^"]+)"\)', m.group(1))
    return []


def build_capabilities(a, bd):
    L = _head("capabilities")
    L += ["## איך משתמשים", f"- {CAPS_RULE}", "- בקשה שאין לה שורה כאן: חפש גם ב-index_search tools; עדיין אין — בנה כלי (save_tool) ודווח ליקיר.", ""]
    L += ["## יכולות לפי בקשה (מה מבקשים ← באיזה כלי)"] + [f"- {k} ← {v}" for k, v in CAPS] + [""]
    L += ["## מנגנונים (מה הגשר עושה לבד, ואיפה)"] + [f"- {n} — {w} · {where}" for n, w, where in MECHANISMS] + [""]
    plug = _plugin_dirs(a)
    L.append("## אוטומציות (נבנה לבד מקובץ הקבוצות ומהתוספים)")
    try:
        for jid, g in a.load_groups().items():
            if isinstance(g, dict) and g.get("automations") and re.search(r"@g\.us$|^local", str(jid)):
                L.append(f"- {g.get('name') or jid}: " + ", ".join(g["automations"]))
    except Exception:
        pass
    areas = _segment_areas(plug)
    if areas:
        L.append("- מקטע D — התהליכים: " + " · ".join(he for _, he in areas) + " (עריכה: עורך האוטומציות)")
    L.append("")
    try:
        cmds = [l.strip() for l in a.commands_index().splitlines() if l.strip().startswith("*") and "/" in l]
        L += ["## פקודות ווצאפ (נבנה לבד מ-/תוכן)"] + [f"- {re.sub(r'[*]', '', c)}" for c in cmds] + [""]
    except Exception:
        pass
    recent = [(d, s, "גשר") for d, s in _git_recent(ROOT)] + [(d, s, "מקטע D") for p in plug for d, s in _git_recent(p)]
    if recent:
        L += ["## נוסף לאחרונה (7 ימים, מהקוד עצמו — שלבי הפיתוח)"]
        L += [f"- {d} · {where} · {s[:220]}" for d, s, where in sorted(recent, key=lambda x: (x[0][3:], x[0][:2]), reverse=True)[:30]] + [""]
    return L


def _tool_line(name, desc):
    he = HE_TOOLS.get(name)
    return f"- {name} — " + (f"{he} · " if he else "") + desc


def build_tools(a, bd):
    L = _head("tools") + caps_lines()
    L.insert(len(_head("tools")) + 2, "- מקור אמת לרשימת היכולות לפי בקשה: `agent/home/index/capabilities.md`; הרשימה כאן לשם גילוי מהיר (M-002, יקיר 24.11).")
    try:
        mcp_tools = [t for t in bd.MCP.tools() if t["name"] not in bd.BRIDGE_TOOLS]
    except Exception as e:
        raise RuntimeError(f"the tool server did not answer, the old tools table stays: {e}") from e
    if mcp_tools:
        L += ["## כלי הווצאפ (bridge_call <שם>)"] + [_tool_line(t["name"], bd._first_line(t.get("description"))) for t in mcp_tools] + [""]
    L += ["## כלי הגשר הכלליים (bridge_call <שם>)"] + [_tool_line(n, v[1]) for n, v in bd.BRIDGE_TOOLS.items()] + [""]
    shared = bd._box_tools(bd.toolbox_dir(bd.SHARED))
    L += [f"## ארגז הכלים המשותף ({_rel(bd.toolbox_dir(bd.SHARED))}; bridge_call <שם>)"]
    L += [f"- {t['name']} — {t.get('description', '')}" for t in shared] or ["- (ריק)"]
    L += ["", "## ארגז הכלים שלך: agent/providers/<הספק שלך>/tools (save_tool שומר שם; bridge_tools בלי שם מציג אותו)", ""]
    try:
        sec = _sections(open(FILES_INDEX, encoding="utf-8").read())
    except OSError:
        sec = {}
    try:
        reg = json.loads(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "toolbox.json"), encoding="utf-8").read())["tools"]
        L += ["## ארגז הכלים החיצוניים (tools/toolbox.py list|search|check|add)",
              "- כלל: ✅ מותקן = יכולת קיימת. 💡 מוצע = לא מותקן במחשב; לא מציגים כיכולת קיימת, ומציעים ליקיר להוריד רק באישורו.",
              ""]
        installed = [t for t in reg if t.get("status") == "installed"]
        proposed = [t for t in reg if t.get("status") != "installed"]
        if installed:
            L += ["### מותקנים (יכולות קיימות)"]
            L += [f"- ✅ [מותקן] {t['id']} — {t['he']} · {t['why']}" + (f" · {t['use']}" if t.get("use") else "") for t in installed] + [""]
        if proposed:
            L += ["### מוצעים (לא מותקנים — דורשים אישור יקיר לפני התקנה)"]
            L += [f"- 💡 [מוצע - לא מותקן] {t['id']} — {t['he']} · {t['why']}" + (f" · {t.get('install', '')}" if t.get("install") else "") for t in proposed] + [""]
        if not reg:
            L += ["- (הרישום ריק)", ""]
    except Exception:
        pass
    tools = next((v for k, v in sec.items() if k.startswith("כלים")), [])
    if tools:
        L += ["## סקריפטים של הגשר (run_command: uv run -q --no-project python -I -X utf8 <נתיב> ...)"] + tools
    return L


def build_code(a, bd):
    L = _head("code") + code_topic_lines(a)
    try:
        sec = _sections(open(FILES_INDEX, encoding="utf-8").read())
    except OSError:
        sec = {}
    for head, rows in sec.items():
        if not head.startswith("כלים"):
            L += [f"## {head}"] + rows + [""]
    for d in _plugin_dirs(a):  # the plugins live outside the bridge folder: full paths
        try:
            files = sorted(f for f in os.listdir(d) if f.endswith((".py", ".md")) and not f.startswith(("tmp", "_")))
        except OSError:
            continue
        L += [f"## תוסף מחוץ לגשר — {_fwd(d)} (נתיב מלא!)"] + [f"- `{_fwd(os.path.join(d, f))}`" + (f" — {x}" if (x := _doc_line(os.path.join(d, f))) else "") for f in files] + [""]
    L += ["## לפי סוג קובץ", "- תוכן עניינים מלא עם תיאורים: agent/home/FILES-INDEX.md", "- מפת המערכת: agent/home/SYSTEM-MAP.md · ארכיטקטורה: ARCHITECTURE.md"]
    return L


def build_groups(a, bd):
    L = _head("groups")
    groups = {}
    try:
        groups = a.load_groups()
    except Exception:
        pass
    plug = _plugin_dirs(a)
    for jid, g in groups.items():
        if not isinstance(g, dict) or not g.get("name") or not re.search(r"@(g\.us|s\.whatsapp\.net|lid)$|^local", str(jid)):
            continue  # owner 23.11: groups.json holds two broken keys ("...@g" -> {"us": ...}) — not a group
        L.append(f"## {g['name']}")
        L.append(f"- מזהה: {jid}" + (f" · מטרה: {g.get('purpose')}" if g.get("purpose") else "") + (f" · מחשב: {g.get('host')}" if g.get("host") else ""))
        if g.get("instructions"):
            L.append(f"- כללי הקבוצה: {_rel(os.path.join(HOME, g['instructions']))} (וגם bridge_rules בשיחה הזו)")
        try:
            L.append(f"- תקציר הסשן של הקבוצה: {_rel(a.handoff_path(jid))}")
        except Exception:
            pass
        for au in g.get("automations") or []:
            L.append(f"- אוטומציה: {au}" + (" — מפה מלאה: 4M-MAP.md; קוד ונתונים: " + ", ".join(_fwd(d) for d in plug) + " (נתיב מלא)"
                                             if au == "segment_d" and plug else ""))
        if g.get("guest"):
            L.append(f"- קבוצת אורח · תיקיית האורח: {_fwd(g.get('home') or '')}")
        L.append(f"- ההודעות שלה: bridge_call list_messages {{\"chat_jid\": \"{jid}\"}} · ישנות: bridge_call history_search")
        n = len(_open_asks().get(jid, []))
        if n:  # owner 23.11 (8.9): a request without an answer sits in its group's branch
            L.append(f"- בקשות פתוחות של יקיר בקבוצה: {n} — bridge_call index_search {{\"kind\": \"now\", \"q\": \"{g['name']}\"}}")
        L.append("")
    L += ["## כל שאר הקבוצות בווצאפ", "- רשימה: bridge_call list_chats · חברים ותיאור: bridge_call group_info", ""]
    for d in plug:
        if os.path.exists(os.path.join(d, "segment_d_state")):
            L += ["## מקטע D — איפה הנתונים (נתיב מלא)",
                  f"- דוח יומי ו-PDF זמני: {_fwd(os.path.join(d, 'segment_d_state'))}",
                  f"- נקודת הכניסה לדוח: {_fwd(os.path.join(d, 'daily_report_plus.py'))} · הפקה: {_fwd(os.path.join(d, 'segment_d_auto.py'))}",
                  f"- מצב סנכרון (קריאה בלבד): python -X utf8 {_fwd(os.path.join(d, 'last_sync.py'))}",
                  f"- דוח שנשמר ליקיר: {_rel(os.path.join(HOME, 'outbox'))}", ""]
        if os.path.exists(os.path.join(d, "rooms", "INDEX.md")):  # owner 23.11 evening: the room mechanism in one folder
            L += ["## מקטע D — מנגנון קבלת החדר / רכז הלינה (נתיב מלא)",
                  f"- תוכן עניינים מלא (הודעות, קבצים, פורמטים, יומנים): {_fwd(os.path.join(d, 'rooms', 'INDEX.md'))}",
                  f"- ההקשר וההחלטות של הפרויקט: {_fwd(os.path.join(d, 'rooms', 'PROJECT.md'))}",
                  f"- כל נוסחי ההודעות: {_fwd(os.path.join(d, 'rooms', 'messages.json'))}",
                  "- טפסים חתומים וקבצים מאוגדים: Y:/YB-bridge-memory/_automations/segment_d/rooms/ (אינדקס: index.jsonl)", ""]
    return L


def build_personal(a, bd):
    L = _head("personal")
    items = [
        ("OWNER-PROMPT.md", "הפרומט הקבוע של יקיר: מי הוא, מה הוא בונה, מה הוא מצפה"),
        ("dictionary.md", "המילון של יקיר: מילים וקיצורים שלו ומה הם אומרים"),
        ("learned.md", "העדפות ותיקונים שיקיר נתן (מה למדנו)"),
        ("LUNCH-RULES.md", "כללי הזמנת ארוחת הצהריים"),
        ("handoff.md", "תקציר הסשן הראשי (קבוצת השליטה)"),
        ("SESSION-TASKS.md", "משימות פתוחות לפי נושא"),
    ]
    L.append("## קבצים")
    for f, what in items:
        if os.path.exists(os.path.join(HOME, f)):
            L.append(f"- agent/home/{f} — {what}")
    if os.path.exists(os.path.join(ROOT, "OWNER-SPEC.md")):
        L.append("- OWNER-SPEC.md — האפיון והדרישות של יקיר לגשר")
    L += ["", "## אנשים",
          "- מי זה אדם, שם, טלפון, כינוי, קשר אחרון: bridge_call phone_who {\"query\": \"<שם או טלפון>\"}",
          "- מי זה (שם, טלפון, LID; 4 מקורות: איש קשר, שם בווצאפ, עסק, כינוי): run_command uv run -q --no-project python -I -X utf8 tools/people.py who <שם|טלפון>",
          "- אנשי קשר ונתוני הטלפון: tools/phone_db.py · כינויים: טבלת people ב-agent/agent.db",
          "- כלל: בתשובה — שם, לא מספר (אלא אם ביקשו את המספר)", "",
          "## זיכרון",
          "- זיכרון ארוך (כל הודעה ותשובה, בכונן Y): bridge_call history_search",
          "- תוכן עניינים נושאי של כל הבינות: Y:/YB-bridge-memory/_bridge/topics-index.md (נתיב מלא)",
          "- ג'ימייל של יקיר (קריאה וטיוטות בלבד): tools/gmail.py"]
    return L


def _open_asks():
    """{chat: [(id, at, text)]} of the owner's requests still without an answer (agent/asks.py)."""
    try:
        import asks
        out = {}
        for i, at, chat, text, *_ in asks.open_asks(days=30):
            out.setdefault(chat, []).append((i, at, text))
        return out
    except Exception:
        return {}


def _plugin_settings(plug):
    """The segment plugin's settings as it runs them (its defaults merged with segment_d.json); {} when not loadable."""
    import importlib.util
    for d in plug:
        f = os.path.join(d, "segment_d_auto.py")
        if not os.path.exists(f):
            continue
        try:
            spec = importlib.util.spec_from_file_location("segd_index_view", f)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            return m.settings()
        except Exception:
            try:
                return json.load(open(os.path.join(d, "segment_d.json"), encoding="utf-8"))
            except (OSError, ValueError):
                return {}
    return {}


DAYS_HE = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]


def build_now(a, bd):
    """Owner 23.11 evening (8.8, the tree: the bridge -> WHAT RUNS NOW -> the owner -> the groups -> each group): the automations and
    their hours, the owner's open requests by group, the provider of every group, the last sync. Rebuilt with every context."""
    L = _head("now")
    plug = _plugin_dirs(a)
    s = _plugin_settings(plug)
    g = lambda path, dflt="": (lambda d: d if d not in (None, "") else dflt)(
        __import__("functools").reduce(lambda x, k: x.get(k) if isinstance(x, dict) else None, path.split("."), s))
    if s:
        on = lambda k: "פעיל" if g(k + ".enabled", False) or g(k + ".active", False) else "כבוי"
        wd = lambda k: DAYS_HE[int(g(k, 2))] if str(g(k, "")).isdigit() else "?"
        L += ["## אוטומציות מקטע D — מתי רצות (מהקובץ החי; עריכה: עורך האוטומציות)",
              f"- הזמנת האוכל ({on('lunch')}): תזכורת {g('lunch.reminder.at')} (ראשון {g('lunch.reminder.at_sun')}) · בדיקה {g('lunch.check_minutes_before')} דק׳ לפני · "
              f"שליחה לציפורה {g('lunch.send')} (ראשון {g('lunch.send_sun')}) · עדכון תיאור {g('lunch.date_update')}",
              f"- תזכורות נוכחות ({on('attendance')}): " + " · ".join(f"{k} {v}" for k, v in (g('attendance.times', {}) or {}).items()),
              f"- הדוח היומי ({on('report')}): למנהל האתר {g('report.manager_time', '09:30')}",
              f"- מזג אוויר ({on('weather')}): {g('weather.at', '05:55')} — " + ", ".join(t.get("name", "") for t in (g('weather.targets', []) or [])),
              f"- רכז הלינה ({on('rooms')}): סקר {wd('rooms.poll_weekday')} {g('rooms.poll_time')} · טופס לרכז {wd('rooms.coord_weekday')} {g('rooms.coord_time')} · "
              f"תזכורות {g('rooms.reminder_time')} · מסירת חדר {g('rooms.exit_time')}"
              + (f" · ביקורת יקיר {g('rooms.owner_inspection.time')}" if g('rooms.owner_inspection.enabled', False) else ""), ""]
    try:
        groups = a.load_groups()
    except Exception:
        groups = {}
    name = lambda j: (groups.get(j) or {}).get("name") or j
    asks_by = _open_asks()
    L.append("## בקשות פתוחות של יקיר (ממתינות למענה; סגירה: tools/asks.py done <id>)")
    for chat, rows in asks_by.items():
        for i, at, text in rows[-12:]:
            L.append(f"- {name(chat)} · #{i} ({at[8:10]}.{at[5:7]} {at[11:16]}): {' '.join(str(text).split())[:180]}")
    if not asks_by:
        L.append("- אין")
    L.append("")
    try:
        L.append("## הספק בכל קבוצה עכשיו")
        for j, gg in groups.items():
            if isinstance(gg, dict) and gg.get("name") and str(j).endswith("@g.us"):
                L.append(f"- {gg['name']}: {a.active_provider(j)[0]}")
        L.append("")
    except Exception:
        pass
    try:
        tail = [l for l in open(os.path.join(HOME, "SYNC-LOG.md"), encoding="utf-8").read().splitlines() if l.startswith(("-", "|", "*"))][-3:]
        L += ["## הסנכרון האחרון בין המחשבים (agent/home/SYNC-LOG.md)"] + [f"- {l.lstrip('-*| ').strip()[:200]}" for l in tail] + [""]
    except OSError:
        pass
    return L


BUILDERS = {"tools": build_tools, "code": build_code, "groups": build_groups, "personal": build_personal, "capabilities": build_capabilities,
            "now": build_now}


def _sources(a):
    out = [FILES_INDEX, os.path.join(ROOT, "tools", "toolbox.json"), os.path.join(HERE, "groups.json"), os.path.join(ROOT, ".git", "logs", "HEAD")]  # a new commit = a new stage
    try:
        out.append(a.GROUPS_FILE)
        out += [os.path.join(d, ".git", "logs", "HEAD") for d in _plugin_dirs(a)]
    except Exception:
        pass
    return [p for p in out if os.path.exists(p)]


def cleanliness_issues(dir_path=None):
    """M-004/A-001: scan built index files for mojibake/replacement chars. Returns ['file:line: ...']."""
    base = dir_path or DIR
    pat = re.compile(r"[\uFFFD\u2500-\u259F]")
    issues = []
    try:
        names = sorted(f for f in os.listdir(base) if f.endswith(".md"))
    except OSError:
        return [f"index dir missing: {base}"]
    for name in names:
        p = os.path.join(base, name)
        try:
            lines = open(p, encoding="utf-8", errors="replace").read().splitlines()
        except OSError:
            continue
        for i, line in enumerate(lines, 1):
            if pat.search(line):
                issues.append(f"{name}:{i}: {line[:160]}")
    return issues


# M-007: soft gate — detect "I have no capability/access" answers that skipped the legend/toolbox check.
CAPABILITY_DENIAL_RE = re.compile(
    r"(אין לי (גישה|יכולת|אפשרות)|אין ביכולתי|אני לא (יכול|מסוגל) (לגשת|לעשות|לקרוא|לבדוק|להשתמש)?|"
    r"לא ניתן לי (לגשת|לעשות|לקרוא)|I (can't|cannot|do not have) (access|the ability|permission))",
    re.IGNORECASE,
)
CAPABILITY_CHECK_EVIDENCE_RE = re.compile(
    r"(toolbox\.py search|index_search|capabilities\.md|bridge_call capabilities|מקרא יכולות|בדקתי במקרא|חיפשתי במקרא|חיפשתי ב(?:מקרא|ארגז הכלים))",
    re.IGNORECASE,
)


def detect_capability_denial(text):
    """M-007: return the matched denial phrase, or '' if the answer does not deny capability."""
    t = str(text or "")
    m = CAPABILITY_DENIAL_RE.search(t)
    return " ".join(m.group(0).split()) if m else ""


def capability_gate_report(text, evidence_text=""):
    """M-007: soft gate report. ok=True when no denial, or when legend/toolbox check evidence is visible.
    evidence_text may include tool trace/context; empty means check the answer text only. Log-only by design."""
    denial = detect_capability_denial(text)
    if not denial:
        return {"denial": "", "checked": False, "ok": True}
    hay = "\n".join([str(text or ""), str(evidence_text or "")])
    checked = bool(CAPABILITY_CHECK_EVIDENCE_RE.search(hay))
    return {"denial": denial, "checked": checked, "ok": checked}


def coverage_report(root=None):
    """M-008: lightweight source-of-truth/coverage check for capabilities, mechanisms, toolbox and index files.
    Returns a list of issue strings; empty list means no obvious gaps found."""
    base = root or ROOT
    issues = []
    # CAPS: referenced local paths should exist (skip bridge_call/commands/prose refs)
    for k, v in CAPS:
        for ref in re.findall(r"`([^`]+)`", v):
            if ref.startswith("bridge_call ") or ref.startswith("/"):
                continue
            cand = ref.split()[0].replace("\\", "/")
            if cand.startswith(("tools/", "agent/", "whatsapp-bridge/")):
                p = os.path.join(base, cand.replace("/", os.sep))
                if not os.path.exists(p):
                    issues.append(f"CAPS ref missing: {k} -> {cand}")
    # MECHANISMS: path-like refs should exist
    for name, _w, where in MECHANISMS:
        for part in re.split(r"\s*·\s*", where):
            part = part.strip()
            if not part or part.startswith(("bridge_call", "http", "/")):
                continue
            cand = part.split()[0].replace("\\", "/")
            if "*" in cand or "?" in cand:
                continue
            if "/" in cand or cand.endswith((".json", ".py", ".md")):
                p = cand.replace("/", os.sep)
                if not os.path.exists(p) and not os.path.exists(os.path.join(base, p)):
                    issues.append(f"MECHANISM path missing: {name} -> {cand}")
    # toolbox consistency
    try:
        tbox = json.load(open(os.path.join(base, "tools", "toolbox.json"), encoding="utf-8"))
        # owner 28.11: since 27.11 the scripts live in tools/ and tools/box/<provider>/<tool>/ — a bare probe name is looked for there too
        boxed = {f for _d, _s, fs in os.walk(os.path.join(base, "tools", "box")) for f in fs}
        for t in tbox.get("tools", []):
            st = t.get("status")
            if st not in ("installed", "proposed"):
                issues.append(f"toolbox bad status: {t.get('id')} -> {st}")
            probe = (t.get("probe") or "").strip()
            if st == "installed" and probe and (probe.endswith(".py") or probe.endswith(".exe") or "/" in probe or "\\" in probe):
                pp = os.path.join(base, probe.replace("/", os.sep))
                if not (os.path.exists(pp) or os.path.exists(probe) or os.path.exists(os.path.join(base, "tools", probe.replace("/", os.sep)))
                        or os.path.basename(probe) in boxed):
                    issues.append(f"toolbox installed probe missing: {t.get('id')} -> {probe}")
    except Exception as e:
        issues.append(f"toolbox read failed: {e}")
    # index kinds present
    for kind in KINDS:
        pth = os.path.join(base, "agent", "home", "index", f"{kind}.md")
        if not os.path.exists(pth):
            issues.append(f"index missing: {kind}")
    return issues


def build(a, bd, force=False):
    """Writes the four files when missing, older than an hour, or older than a source. Returns {kind: path}."""
    os.makedirs(DIR, exist_ok=True)
    newest = max([os.path.getmtime(p) for p in _sources(a)] or [0])
    for kind, fn in BUILDERS.items():
        p = path(kind)
        age = 300 if kind == "now" else MAX_AGE  # "what runs now" changes with every request and every switch: 5 minutes
        if not force and os.path.exists(p) and time.time() - os.path.getmtime(p) < age and os.path.getmtime(p) >= newest:
            continue
        try:
            text = "\n".join(fn(a, bd)).rstrip() + "\n"
        except Exception as e:
            a.log("context index build failed", kind, e)
            continue
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
    issues = cleanliness_issues()
    if issues:
        try:
            a.log("context index cleanliness issues", len(issues), issues[:5])
        except Exception:
            pass
    try:
        cov = coverage_report()
        if cov:
            a.log("context index coverage issues", len(cov), cov[:5])
    except Exception as e:
        try:
            a.log("context index coverage check failed", e)
        except Exception:
            pass
    return {k: path(k) for k in KINDS}


STOP = {"של", "את", "על", "עם", "מה", "מי", "איך", "איפה", "למה", "כל", "גם", "או", "זה", "זו", "the", "and", "אני", "לי", "לך", "יש", "אין", "לא",
        "בקבוצה", "צריך", "רוצה", "אפשר", "תן", "תעשה"}
# Owner 25.11 (the check: 32 of 55 real questions found in the first 5 lines): the owner's words against the table's words
SYN = {"אינטרנט": "רשת", "גוגל": "רשת", "נט": "רשת", "תוכנית": "קוד", "דשבורד": "לוח", "ממשק": "לוח", "צהריים": "אוכל", "ציפורה": "אוכל", "לינה": "חדר",
       "חדרים": "חדר", "וואטסאפ": "ווצאפ", "וואצאפ": "ווצאפ", "ווטסאפ": "ווצאפ", "פלאפון": "טלפון", "נייד": "טלפון", "מייל": "ג'ימייל", "סטטוס": "מצב",
       "פתוח": "פתוחות", "תחזית": "מזג", "תזכיר": "תזכורת", "כרום": "דפדפן", "אתר": "דף", "מוקשים": "eod", "תמונה": "צילום", "בינה": "ספק", "אמרתי": "זיכרון",
       "כינוי": "כינויים", "איש": "אנשים", "תיקונים": "העדפות"}


def _stem(w):
    """A Hebrew word without its one-letter prefix and its plural / article ending — "הטיוטות" and "טיוטה" meet."""
    if re.search(r"[א-ת]", w):
        if len(w) > 3 and w[0] in "הובלמשכ":
            w = w[1:]
        if len(w) > 4 and w[-2:] in ("ים", "ות", "יה"):
            w = w[:-2]
        elif len(w) > 3 and w[-1] in "הת":
            w = w[:-1]
    return w


def _words(s):
    out = set()
    for w in re.findall(r"[֐-׿A-Za-z0-9_.-]{2,}", str(s or "").lower()):
        w = w.strip(".-")
        if w in STOP or not w:
            continue
        for x in {w, _stem(w)}:
            out.add(x)
            if x in SYN:
                out.add(_stem(SYN[x]))
        if len(w) > 3 and w[0] in "הובלמשכ" and w[1:] in SYN:
            out.add(_stem(SYN[w[1:]]))
        out.update(p for p in re.split(r"[_.-]", w) if len(p) > 2 and p != w)
    return out - STOP


def _rows(kind):
    head, out = "", []
    for i, l in enumerate(open(path(kind), encoding="utf-8").read().splitlines()):
        if l.startswith("## "):
            head = l[3:]
        elif l.startswith("- "):
            out.append((i, head, l, _words(l), _words(head)))
    return out


def _scored(kind, q):
    rows = _rows(kind)
    want = _words(q)
    df = {w: sum(1 for r in rows if w in r[3] or w in r[4]) for w in want}
    n = len(rows) or 1
    out = []
    for i, head, l, lw, hw in rows:
        s = 0.0
        for w in want:
            rare = math.log(1 + n / (1 + df[w]))  # a rare word says more than a common one
            if w in lw:
                # the left side of "request <- tool" is what the row is about
                s += rare * (1.6 if w in _words(l.split("←")[0].split(" — ")[0]) else 1.0)
            elif w in hw:
                s += rare * 0.4
            elif len(w) > 3 and any(x.startswith(w) or (len(x) > 3 and w.startswith(x)) for x in lw):
                s += rare * 0.5
        if s:
            out.append((s, i, head, l))
    return sorted(out, key=lambda x: (-x[0], x[1]))


def search(kind, q="", limit=8):
    """The best matching lines of one kind's table, best first, with their section; no words = the headings (what is in it). Nothing (or
    little) in this kind -> the best lines of the other kinds, marked with theirs: a wrong kind is not a dead end."""
    if kind not in KINDS:
        return "סוג לא מוכר. הסוגים: " + ", ".join(f"{k} ({v[0]})" for k, v in KINDS.items())
    try:
        lines = open(path(kind), encoding="utf-8").read().splitlines()
    except OSError:
        return f"תוכן העניינים {kind} עוד לא נבנה ({_rel(path(kind))})"
    if not str(q or "").strip():
        heads = [l for l in lines if l.startswith("## ")]
        return (f"{KINDS[kind][0]} — {len(heads)} פרקים ({_rel(path(kind))}). חפש במילה כדי לקבל שורות:\n" + "\n".join(heads))
    top = _scored(kind, q)
    best = top[0][0] if top else 0
    top = [x for x in top if x[0] >= best * 0.35][:limit]
    out, last = [], None
    for _, i, head, l in top:
        if head != last:
            out.append(f"[{head}]")
            last = head
        out.append(l)
    others = []
    for k in KINDS:
        if k != kind:
            try:
                others += [(s, k, l) for s, _, _, l in _scored(k, q)[:2] if s > best * 1.15]
            except OSError:
                pass
    if others:
        out += ["— מסוגים אחרים (התאמה חזקה יותר):"] + [f"{l}  [סוג: {k}]" for s, k, l in sorted(others, key=lambda x: -x[0])[:4]]
    if re.search(r"מי (זה|זו|הוא|היא)", str(q)):  # a person's name is in no table: the tool that knows people, first
        out.insert(0, "- שם של אדם: phone_who {\"query\": \"<השם>\"} (איש קשר, שם בווצאפ, כינוי של יקיר)")
    if not out:
        heads = [l[3:] for l in lines if l.startswith("## ")]
        return (f"לא נמצאה שורה ב-{KINDS[kind][0]} עבור '{q}'. הפרקים שיש בו: " + " · ".join(heads)
                + ". נסה מילה מפרק מתאים, או סוג אחר. שם של אדם: phone_who.")
    return "\n".join(out)


def map_text(owner, handoff_rel, toolbox_rel, memory_rel):
    """The short map a provider with the typed contents gets instead of the long one (bridge_map_text)."""
    L = ([f"מי אני (יקיר, הפרומט הקבוע שלו):\n{owner}", ""] if owner else []) + [
        "מנגנון ניסוח ההקשר — איך לעבוד:",
        "• למעלה כבר יש תקציר הסשן וההודעות האחרונות. הודעה שלא צריכה יותר מזה — ענה מיד, בלי כלים.",
        "• צריך מידע? בחר את הסוג שמתאים להודעה, חפש בו במילה, ופתח רק את מה שנמצא. אל תפתח כמה תוכני עניינים יחד ואל תקרא קבצים שלמים בלי צורך.",
        "תוכני עניינים לפי סוג — bridge_call index_search {\"kind\": \"<סוג>\", \"q\": \"<מילים>\"} (בלי q: רשימת הפרקים):"]
    tree = ("capabilities", "tools", "now", "personal", "groups", "code")  # owner 23.11 (8.8): the bridge -> what runs now -> the owner -> the groups
    L += ["• העץ (מלמעלה למטה): הגשר (מה אפשר ואיך) ← מה רץ עכשיו ← יקיר ← הקבוצות ← כל קבוצה; תוכן עניינים מפנה לתוכן עניינים."]
    L += [f"• {k} — {KINDS[k][0]}: {KINDS[k][1]}" for k in tree if k in KINDS]
    L += [caps_map_line()]
    L += ["• כללים: bridge_rules (בלי מספר = תוכן העניינים; עם מספר = הכלל המלא)",
          "• הודעות קודמות בשיחה: bridge_call recent_messages · ישנות יותר: bridge_call history_search",
          f"• תקציר הסשן: {handoff_rel}" + (f" · הזיכרון שלך לשיחה: {memory_rel}" if memory_rel else "")
          + (f" · ארגז הכלים שלך: {toolbox_rel}" if toolbox_rel else ""),
          f"• נתיבים: יחסי = לתיקיית הגשר {_fwd(ROOT)}; run_command הוא PowerShell שרץ בה. נתיב שמחוץ לגשר כתוב בתוכן העניינים במלואו — השתמש בו כמו שהוא.",
          "• הודעה לאדם או לקבוצה אחרת: bridge_call draft_message. ציטוט: כל טענה עם מקור (מספר כלל או נתיב); לא מצאת — כתוב 'לא נמצא'."]
    return "\n".join(L)
