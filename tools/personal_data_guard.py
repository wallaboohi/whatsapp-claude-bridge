"""Code vs personal data: one guard for the whole bridge (owner 1.12.2026).

Why: since the bridge exists, personal data kept reaching git (photos, PDFs, videos, provider files with API keys) because the daily
sync saved "every new file" and only looked at names / key text. A release then stopped, or GitHub refused the push. The rule now:
personal data lives OUTSIDE the code (on disk, NAS and Y: backups, in .gitignore), and three layers enforce it with the same definition:

  1. the daily sync (agent.py day_sync) saves a NEW file only when it is code, in a known code folder, and not personal
     (everything else is held and named in the daily notice; the owner decides);
  2. the pre-commit hook blocks a commit that ADDS a personal-data file or a key (tools/install_git_hooks.py installs it);
  3. the release tool (tools/release.py) refuses to publish them (its own check, same extensions).

  python tools/personal_data_guard.py staged          check what is staged right now (exit 1 = blocked)
  python tools/personal_data_guard.py check <paths>   verdict for given paths (new-file rules)
Override for one commit (owner's explicit decision only): ALLOW_PERSONAL_DATA=1
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")

# personal data by type: photos, documents, spreadsheets, audio / video, databases, archives, backups
PERSONAL_EXT = {".pdf", ".jpg", ".jpeg", ".heic", ".mp4", ".mov", ".mkv", ".avi", ".webm", ".mp3", ".wav", ".m4a", ".ogg", ".opus",
                ".xlsx", ".xls", ".csv", ".docx", ".doc", ".pptx", ".zip", ".7z", ".rar", ".sqlite", ".db", ".bak"}
# folders whose content is personal / working data by nature (never code)
PERSONAL_DIRS = {"research", "scratch", "groups_work", "walkman", "recordings", "downloads", "sent", "personal-data", "store", "private"}
# new files saved automatically must be one of these (code and its docs); json / txt / toml data files are held for the owner
CODE_EXT = {".py", ".go", ".md", ".sh", ".ps1", ".cmd", ".bat", ".js", ".css", ".html", ".yml", ".yaml", ".java", ".gradle", ".mod", ".sum"}

KEY_RX = re.compile(r"AIza[0-9A-Za-z_\-]{30,}|gsk_[0-9A-Za-z]{30,}|nvapi-[0-9A-Za-z_\-]{30,}|(?<![A-Za-z])sk-[0-9A-Za-z_\-]{30,}|ghp_[0-9A-Za-z]{30,}"
                    r"|\b\d{9,10}:AA[0-9A-Za-z_\-]{30,}|(?:api_?key|token|secret|password)\s*[=:]\s*[\"'][0-9A-Za-z_\-\.]{24,}[\"']", re.I)


def personal_reason(path):
    """'' when the path is not personal data; otherwise why (by type or by folder)."""
    p = path.replace("\\", "/").lower()
    if p.endswith(".json.bak") or os.path.splitext(p)[1] in PERSONAL_EXT:
        return "נתון אישי לפי סוג קובץ"
    if set(p.split("/")[:-1]) & PERSONAL_DIRS:
        return "תיקיית נתונים אישיים"
    return ""


def new_file_verdict(path, known_top):
    """For the daily sync: '' = save automatically; otherwise the reason it is held for the owner."""
    r = personal_reason(path)
    if r:
        return r
    p = path.replace("\\", "/")
    if "/" in p and p.split("/")[0] not in known_top:
        return "תיקייה חדשה שאינה תיקיית קוד מוכרת"
    if os.path.splitext(p.lower())[1] not in CODE_EXT:
        return "סוג קובץ שאינו קוד (json / txt / toml ועוד): לאישור"
    return ""


def holds_key(path):
    try:
        if not os.path.isfile(path) or os.path.getsize(path) > 2_000_000:
            return False
        with open(path, encoding="utf-8", errors="ignore") as f:
            return bool(KEY_RX.search(f.read()))
    except OSError:
        return False


def _git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout


def staged_violations():
    """Files this commit would ADD (a change to an already tracked file is not judged here) that are personal data or hold a key."""
    out = []
    for f in [x for x in _git("diff", "--cached", "--name-only", "--diff-filter=A").splitlines() if x]:
        r = personal_reason(f)
        if r:
            out.append((f, r))
        elif holds_key(os.path.join(ROOT, f)):
            out.append((f, "מכיל מפתח / טוקן"))
    return out


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "staged"
    if cmd == "staged":
        if os.environ.get("ALLOW_PERSONAL_DATA") == "1":
            return 0
        bad = staged_violations()
        if bad:
            sys.stderr.write("⛔ הקומיט נחסם: נתונים אישיים או מפתחות לא נכנסים לקוד (הם נשארים בדיסק, ב-NAS וב-Y:).\n")
            for f, why in bad:
                sys.stderr.write(f"   {f}  ← {why}\n")
            sys.stderr.write("   להסיר מהקומיט: git restore --staged <קובץ>. עקיפה חד-פעמית (רק בהחלטת יקיר): ALLOW_PERSONAL_DATA=1\n")
            return 1
        return 0
    if cmd == "check":
        known = {x.split("/")[0] for x in _git("ls-files").splitlines() if "/" in x}
        for f in argv[2:]:
            print(f, "→", new_file_verdict(f, known) or "ok (קוד)")
        return 0
    print(__doc__)
    return 0


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
