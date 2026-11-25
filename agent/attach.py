"""A file attached to a message or a draft (owner 16.11 + 11.11, in code 23.11 — RULES-TO-CODE 2, 3). Software only, no AI.

- resolve(path): the path is always made absolute. A relative path failed after the owner's ✅ ("Error reading media file"), because
  the bridge runs from another folder. Looked for in: as given, the bridge folder, agent/home/draft_files, agent/home.
- problem(path, text): a report or document goes as ONE file of its real type — a report as one PDF, not an image; a file that does
  not exist or is empty is not sent. Returns "" when the file is fine, else the reason in Hebrew.
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRAFT_FILES = os.path.join(ROOT, "agent", "home", "draft_files")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif")
HTML_EXT = (".html", ".htm")
REPORT_RE = re.compile(r"(דוח|דו\"ח|דו״ח|סיכום יומי|מצגת|report)", re.I)


def resolve(path):
    p = str(path or "").strip().strip('"').strip("'")
    if not p:
        return ""
    p = os.path.expandvars(os.path.expanduser(p))
    if os.path.isabs(p):
        return os.path.normpath(p).replace("\\", "/")
    for base in (os.getcwd(), ROOT, DRAFT_FILES, os.path.join(ROOT, "agent", "home"), os.path.join(ROOT, "agent")):
        c = os.path.normpath(os.path.join(base, p))
        if os.path.exists(c):
            return c.replace("\\", "/")
    return os.path.normpath(os.path.join(ROOT, p)).replace("\\", "/")


def problem(path, text=""):
    if not path:
        return ""
    if not os.path.isfile(path):
        return f"הקובץ לא נמצא: {path}"
    if os.path.getsize(path) == 0:
        return f"הקובץ ריק: {path}"
    if path.lower().endswith(IMAGE_EXT) and REPORT_RE.search(f"{text} {os.path.basename(path)}"):
        return ("דוח או מסמך נשלח כקובץ אחד בסוג האמיתי שלו — PDF אחד (כלל יקיר 11.11), לא תמונה. "
                "צור PDF מהדוח ושלח אותו.")
    if path.lower().endswith(HTML_EXT):
        return ("קובץ HTML לא נשלח כקובץ מצורף בווצאפ — בנייד הוא לרוב נפתח ריק/לא תקין. "
                "המר ל-PDF לפני שליחה (למשל LibreOffice headless: soffice --headless --convert-to pdf --outdir <תיקייה> <קובץ>), "
                "בדוק שה-PDF נפתח ושהתוכן נראה, ואז צרף את ה-PDF.")
    return ""
