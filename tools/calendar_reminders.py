"""יומן פגישות, זימונים ותזכורות חי עבור הגשר:
- יצירת קבצי זימון פגישה iCalendar (.ics) לשליחה בווצאפ (נפתח בלחיצה אחת ביומן המקבל)
- מנוע תזכורות עצמאי ב-SQLite (agent/reminders.db) עם תאריך ושעת יעד
- בדיקת תזכורות שהגיע זמנן להתרעה
"""
import datetime as dt
import json
import os
import sqlite3
import sys
import tempfile
import uuid
from typing import Any, Dict, List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "agent", "reminders.db")

def _init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                due_time TEXT NOT NULL,
                context TEXT,
                status TEXT DEFAULT 'pending',
                created_at TEXT NOT NULL
            )
        """)
        conn.commit()

def create_ics_invite(title: str, start_iso: str, end_iso: Optional[str] = None, location: str = "", description: str = "", out_path: Optional[str] = None) -> Dict[str, Any]:
    """יצירת קובץ זימון פגישה (.ics) לשיתוף בווצאפ.
    
    Args:
        title: כותרת הפגישה
        start_iso: תאריך ושעת התחלה בפורמט ISO (למשל: 2026-11-28T14:00:00)
        end_iso: תאריך ושעת סיום (אם ריק יוגדר שעה אחרי ההתחלה)
        location: מיקום הפגישה
        description: פירוט הפגישה
    """
    try:
        start_dt = dt.datetime.fromisoformat(start_iso)
        if end_iso:
            end_dt = dt.datetime.fromisoformat(end_iso)
        else:
            end_dt = start_dt + dt.timedelta(hours=1)
    except Exception as e:
        return {"error": f"תאריך לא תקין (נדרש YYYY-MM-DDTHH:MM:SS): {str(e)}"}
        
    uid = str(uuid.uuid4())
    dtstamp = dt.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    dtstart = start_dt.strftime("%Y%m%dT%H%M%S")
    dtend = end_dt.strftime("%Y%m%dT%H%M%S")

    ics_content = f"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//WhatsApp Bridge Yakir//Meeting Scheduler//HE
CALSCALE:GREGORIAN
METHOD:REQUEST
BEGIN:VEVENT
UID:{uid}
DTSTAMP:{dtstamp}
DTSTART:{dtstart}
DTEND:{dtend}
SUMMARY:{title}
DESCRIPTION:{description}
LOCATION:{location}
STATUS:CONFIRMED
BEGIN:VALARM
TRIGGER:-PT15M
ACTION:DISPLAY
DESCRIPTION:תזכורת לפגישה
END:VALARM
END:VEVENT
END:VCALENDAR
"""
    if not out_path:
        fd, out_path = tempfile.mkstemp(suffix=".ics")
        os.close(fd)
        
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(ics_content)
        
    return {
        "success": True,
        "ics_path": out_path,
        "title": title,
        "start": start_iso,
        "end": end_iso or end_dt.isoformat()
    }

def add_reminder(title: str, due_time_iso: str, context: str = "") -> Dict[str, Any]:
    """הוספת תזכורת למערכת."""
    _init_db()
    now_iso = dt.datetime.now().isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        cur.execute("INSERT INTO reminders (title, due_time, context, status, created_at) VALUES (?, ?, ?, 'pending', ?)",
                    (title, due_time_iso, context, now_iso))
        rid = cur.lastrowid
        conn.commit()
    return {"success": True, "reminder_id": rid, "title": title, "due_time": due_time_iso}

def list_reminders(status: str = "pending") -> List[Dict[str, Any]]:
    """הצגת תזכורות קיימות."""
    _init_db()
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        rows = cur.execute("SELECT * FROM reminders WHERE status = ? ORDER BY due_time ASC", (status,)).fetchall()
        return [dict(r) for r in rows]

def check_due_reminders() -> List[Dict[str, Any]]:
    """בדיקה אילו תזכורות הגיע זמנן להתרעה ועדכון סטטוס."""
    _init_db()
    now_iso = dt.datetime.now().isoformat()
    due = []
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        rows = cur.execute("SELECT * FROM reminders WHERE status = 'pending' AND due_time <= ?", (now_iso,)).fetchall()
        for r in rows:
            d = dict(r)
            due.append(d)
            conn.execute("UPDATE reminders SET status = 'notified' WHERE id = ?", (d["id"],))
        conn.commit()
    return due

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("שימוש: python tools/calendar_reminders.py ics <title> <start_iso> | add <title> <due_iso> | list | check")
        sys.exit(1)
    cmd = sys.argv[1].lower()
    if cmd == "ics" and len(sys.argv) >= 4:
        print(json.dumps(create_ics_invite(sys.argv[2], sys.argv[3]), ensure_ascii=False, indent=2))
    elif cmd == "add" and len(sys.argv) >= 4:
        print(json.dumps(add_reminder(sys.argv[2], sys.argv[3]), ensure_ascii=False, indent=2))
    elif cmd == "list":
        print(json.dumps(list_reminders(), ensure_ascii=False, indent=2))
    elif cmd == "check":
        print(json.dumps(check_due_reminders(), ensure_ascii=False, indent=2))
