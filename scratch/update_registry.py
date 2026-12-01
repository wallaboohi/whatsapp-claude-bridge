import json
import os

TOOLBOX_PATH = r"<<YB_HOME_BS1>>\whatsapp-mcp\tools\toolbox.json"

with open(TOOLBOX_PATH, "r", encoding="utf-8") as f:
    d = json.load(f)

new_tools = [
    {
        "id": "phone_contacts",
        "he": "איתור אנשי קשר מהנייד (Phone Contacts and Reverse Lookup)",
        "kw": ["איש קשר", "אנשי קשר", "טלפון", "מספר", "ספר טלפונים", "מי זה", "חיפוש מספר", "זיהוי שיחה", "שיחות", "שיחה"],
        "why": "חיפוש שם לפי מספר טלפון או מספר לפי שם מתוך 2,200+ אנשי הקשר בנייד דרך ADB בשבריר שנייה",
        "use": "python tools/phone_contacts.py search|reverse|sync",
        "status": "installed"
    },
    {
        "id": "govmap_realestate",
        "he": "איתור כתובות, נדל\"ן וטאבו (Real Estate and Cadastre)",
        "kw": ["כתובת", "רחוב", "עיר", "מיקוד", "גוש", "חלקה", "טאבו", "נסח טאבו", "מקרקעין", "נדלן", "דירה", "מפה", "וויז", "waze"],
        "why": "איתור כתובת, מיקוד רשמי, גוש וחלקה, סוג בעלות במאגר פנקסי המקרקעין וקישור ישיר לטאבו",
        "use": "python tools/govmap_realestate.py address|cadastre",
        "status": "installed"
    },
    {
        "id": "insolvency_check",
        "he": "בדיקת חדלות פירעון ופירוק חברות (Insolvency and Liquidation)",
        "kw": ["חדלות פירעון", "פשיטת רגל", "פירוק", "פירוק חברה", "כונס", "כונס רשמי", "תביעת חוב", "חובות", "עיקול"],
        "why": "שאילתות חיות מול מאגר הכונס הרשמי של משרד המשפטים לבדיקת חברות בפירוק ותביעות חוב",
        "use": "python tools/insolvency_check.py check|claims",
        "status": "installed"
    },
    {
        "id": "location_vcard",
        "he": "כרטיסי ביקור vCard וכרטיסי מיקום לוויז (vCard and Location Pins)",
        "kw": ["כרטיס ביקור", "vcard", "vcf", "איש קשר לשיתוף", "מיקום", "וויז", "waze", "גוגל מפות", "ניווט"],
        "why": "יצירת קובצי vCard (.vcf) לשיתוף בוואטסאפ וכרטיסי מיקום עם קישורי ניווט בלחיצה אחת",
        "use": "python tools/location_vcard.py vcard|location",
        "status": "installed"
    },
    {
        "id": "call_recorder",
        "he": "סוכן הקלטות שיחה מהנייד ותמלול משפטי (Call Recorder and Transcriber)",
        "kw": ["הקלטה", "הקלטות", "הקלטת שיחה", "שיחה מוקלטת", "תמלל שיחה", "ראיה", "ראיות", "תמלול הקלטה"],
        "why": "שאיבת הקלטות שיחה מהנייד ב-ADB, תמלול מקומי בעברית עם Whisper ושמירה ישירה לתיק המשפטי",
        "use": "python tools/call_recorder.py list|pull|transcribe",
        "status": "installed"
    },
    {
        "id": "yt_summarizer",
        "he": "תמצות סרטוני יוטיוב ומדיה בווצאפ (YouTube Audio Summarizer)",
        "kw": ["יוטיוב", "youtube", "סרטון", "וידאו", "פודקאסט", "תמצות סרטון", "סיכום סרטון", "yt"],
        "why": "הורדת שמע מסרטון יוטיוב ב-yt-dlp, תמלול עם Whisper והפקת תקציר מנהלים מהיר בווצאפ",
        "use": "python tools/yt_summarizer.py url",
        "status": "installed"
    },
    {
        "id": "israel_post",
        "he": "מעקב דואר רשום וחבילות (Israel Post Tracker)",
        "kw": ["דואר", "דואר רשום", "חבילה", "אישור מסירה", "מעקב דואר", "משלוח", "דואר ישראל", "מספר מעקב"],
        "why": "מעקב דואר רשום ואישורי מסירה של כתבי בית דין ומשלוחים מול דואר ישראל",
        "use": "python tools/israel_post.py tracking_number",
        "status": "installed"
    }
]

existing_ids = {t["id"] for t in d.get("tools", [])}
added = 0
for nt in new_tools:
    if nt["id"] not in existing_ids:
        d["tools"].append(nt)
        added += 1

with open(TOOLBOX_PATH, "w", encoding="utf-8") as f:
    json.dump(d, f, ensure_ascii=False, indent=2)

print(f"Added {added} new tools. Total tools in toolbox.json: {len(d['tools'])}")
