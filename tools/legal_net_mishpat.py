"""סוכן משנה וכלי משפטי — נט המשפט והתיק המשפטי של יקיר
מחובר ישירות לתיק המשפטי ב-<<YB_HOME_BS2>>\\Desktop\\התיק המשפטי - הכל במקום אחד:
- מעקב תיקים פעילים (תלה"מ 69904-08-26, תלה"מ 23735-10-26)
- בדיקת עדכוני נט המשפט ודואר בית המשפט (החלטות, קליטות, דחיות)
- פקיד הגשות ואימות טרום-הגשה (מניעת הגשה לתיקים סגורים כמו 51413-05-26, אימות נספחים ואגרה)
- חיפוש במסמכי בית המשפט, תצהירים, כתבי טענות ופסיקה
"""
import glob
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional

LEGAL_ROOT = r"<<YB_HOME_BS1>>\Desktop\התיק המשפטי - הכל במקום אחד"
CLOSED_CASES = ["51413-05-26", "26393-05-17", "10356-05-18", "27938-06-21", "29085-01-21", "30437-09-24"]
ACTIVE_CASES = {
    "69904-08-26": "תלה״מ - תובענה בעניין קטין (ספיר נ' בוחבוט - תיק פעיל עיקרי)",
    "23735-10-26": "תלה״מ - תובענה בעניין קטין (בוחבוט נ' ספיר - פתוח/תביעה חדשה)"
}

def list_active_cases() -> Dict[str, Any]:
    """הצגת התיקים הפעילים והסטטוס שלהם בנט המשפט."""
    res = []
    for case_no, desc in ACTIVE_CASES.items():
        case_dir = os.path.join(LEGAL_ROOT, f"01_תיק_פעיל_{case_no}")
        has_dir = os.path.exists(case_dir)
        doc_count = 0
        if has_dir:
            for root, _, files in os.walk(case_dir):
                doc_count += len([f for f in files if f.endswith((".pdf", ".docx", ".doc", ".html"))])
        res.append({
            "case_number": case_no,
            "description": desc,
            "status": "פתוח / פעיל",
            "local_folder": case_dir if has_dir else None,
            "document_count": doc_count
        })
    return {"active_cases": res, "closed_warning": f"תיקים סגורים שאין להגיש אליהם: {', '.join(CLOSED_CASES)}"}

def court_mail_recent(limit: int = 15) -> List[Dict[str, Any]]:
    """קריאת הודעות ועדכוני דואר אחרונים מבית המשפט ומנט המשפט."""
    mail_dirs = [
        os.path.join(LEGAL_ROOT, "01_תיק_פעיל_69904-08-26", "הודעות מייל מבית המשפט"),
        os.path.join(LEGAL_ROOT, "04_סיכומי_מידע")
    ]
    updates = []
    for md in mail_dirs:
        if not os.path.exists(md):
            continue
        for f in os.listdir(md):
            if f.endswith((".txt", ".md", ".html", ".eml", ".pdf")):
                fp = os.path.join(md, f)
                try:
                    mtime = os.path.getmtime(fp)
                    updates.append({
                        "filename": f,
                        "path": fp,
                        "size": os.path.getsize(fp),
                        "mtime": mtime
                    })
                except OSError:
                    pass
    
    # מיון לפי תאריך שינוי יורד
    updates.sort(key=lambda x: x["mtime"], reverse=True)
    return updates[:limit]

def prefile_check(case_number: str, doc_name: str, doc_path: Optional[str] = None) -> Dict[str, Any]:
    """בדיקת פקיד הגשות לפני הגשה לנט המשפט:
    - מוודא שהתיק אינו תיק סגור
    - בודק מספר תיק תקין
    - בודק שקובץ המסמך קיים ולא ריק
    - מציג הנחיות אגרה וסיווג
    """
    clean_case = case_number.strip()
    checks = []
    can_file = True

    # 1. בדיקת תיק סגור
    if clean_case in CLOSED_CASES:
        can_file = False
        checks.append(f"❌ שגיאה קריטית: התיק {clean_case} הוא תיק סגור (יישוב סכסוך/צו הגנה). אין להגיש אליו שום מסמך!")
    elif clean_case in ACTIVE_CASES:
        checks.append(f"✅ מספר תיק תקין ופעיל: {clean_case} ({ACTIVE_CASES[clean_case]})")
    else:
        checks.append(f"⚠️ אזהרה: מספר התיק {clean_case} אינו ברשימת התיקים הפעילים המוכרים. נדרש אימות נוסף.")

    # 2. בדיקת קובץ
    if doc_path:
        if os.path.exists(doc_path):
            size_kb = os.path.getsize(doc_path) / 1024
            if size_kb < 1:
                can_file = False
                checks.append(f"❌ שגיאה: הקובץ {doc_name} ריק (גודל {size_kb:.1f} KB).")
            else:
                checks.append(f"✅ קובץ מסמך קיים ותקין ({size_kb:.1f} KB).")
        else:
            can_file = False
            checks.append(f"❌ שגיאה: נתיב הקובץ לא נמצא בדיסק: {doc_path}")
    else:
        checks.append("ℹ️ לא סופק נתיב קובץ פיזי לבדיקה.")

    # 3. סיווג הגשה ואגרה
    if "תביעה" in doc_name or "כתב תביעה" in doc_name:
        checks.append("📌 שים לב: תביעה חדשה מחייבת פתיחת תיק עם אגרה (פרט 6ב), לא בקשה בתוך תיק.")
    else:
        checks.append("📌 בקשה/הודעה בתוך תיק: יש לוודא שהמסמך העיקרי והנספחים מופרדים כנדרש בנט המשפט.")

    return {
        "can_file": can_file,
        "case_number": clean_case,
        "document": doc_name,
        "verdict": "מותר להגיש" if can_file else "אסור להגיש - נדרש תיקון",
        "checklist": checks
    }

def legal_search(query: str, limit: int = 10) -> List[Dict[str, Any]]:
    """חיפוש טקסט חופשי בכל קבצי התיק המשפטי, סיכומים והחלטות."""
    q_words = query.lower().split()
    results = []
    
    # חיפוש לפי שמות קבצים ותוכן בקבצי md / txt / csv
    for root, _, files in os.walk(LEGAL_ROOT):
        # דילוג על ארכיונים ישנים או גיבויי ענק
        if "16_גיבוי_מלא" in root or "node_modules" in root or ".git" in root:
            continue
        for f in files:
            fp = os.path.join(root, f)
            name_match = any(w in f.lower() for w in q_words)
            snippet = ""
            if f.endswith((".md", ".txt", ".csv")):
                try:
                    with open(fp, "r", encoding="utf-8", errors="ignore") as fh:
                        content = fh.read()
                        if all(w in content.lower() for w in q_words):
                            idx = content.lower().find(q_words[0])
                            start = max(0, idx - 100)
                            end = min(len(content), idx + 200)
                            snippet = content[start:end].replace("\n", " ").strip()
                            name_match = True
                except Exception:
                    pass
            
            if name_match:
                results.append({
                    "filename": f,
                    "path": fp,
                    "snippet": snippet or "התאמה בשם הקובץ"
                })
                if len(results) >= limit:
                    break
        if len(results) >= limit:
            break
            
    return results

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("שימוש: python tools/legal_net_mishpat.py cases | mail | prefile <case> <doc> [path] | search <query>")
        sys.exit(1)
    cmd = sys.argv[1].lower()
    if cmd == "cases":
        print(json.dumps(list_active_cases(), ensure_ascii=False, indent=2))
    elif cmd == "mail":
        print(json.dumps(court_mail_recent(), ensure_ascii=False, indent=2))
    elif cmd == "prefile" and len(sys.argv) >= 4:
        p = sys.argv[4] if len(sys.argv) > 4 else None
        print(json.dumps(prefile_check(sys.argv[2], sys.argv[3], p), ensure_ascii=False, indent=2))
    elif cmd == "search" and len(sys.argv) >= 3:
        print(json.dumps(legal_search(sys.argv[2]), ensure_ascii=False, indent=2))
