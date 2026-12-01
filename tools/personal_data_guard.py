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
  python tools/personal_data_guard.py catalog-scan    catalog every personal file in the repo folder that is not in git
  python tools/personal_data_guard.py verify          alarm if a cataloged file disappeared from disk (exit 1)
Override for one commit (owner's explicit decision only): ALLOW_PERSONAL_DATA=1
"""
import datetime as dt
import hashlib
import json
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

# temp / cache output is neither code nor personal data: not catalogued, not copied
NOISE_PARTS = {".pytest_tmp", "__pycache__", "run_tmp", ".cache", "node_modules", ".venv", ".venv.old-3.11", "tmp"}

# The personal-data HOME (owner 1.12): where personal data belongs from the start, outside the code. Same folder structure as in the repo,
# so a file is found by its old path. A copy is verified by hash and the original is never touched.
HOME = os.environ.get("PERSONAL_HOME") or ("Y:/YB-bridge-memory/personal-data/home" if os.path.isdir("Y:/YB-bridge-memory")
                                           else ROOT + "/agent/home/personal-data-home")

KEY_RX = re.compile(r"AIza[0-9A-Za-z_\-]{30,}|gsk_[0-9A-Za-z]{30,}|nvapi-[0-9A-Za-z_\-]{30,}|(?<![A-Za-z])sk-[0-9A-Za-z_\-]{30,}|ghp_[0-9A-Za-z]{30,}"
                    r"|\b\d{9,10}:AA[0-9A-Za-z_\-]{30,}|(?:api_?key|token|secret|password)\s*[=:]\s*[\"'][0-9A-Za-z_\-\.]{24,}[\"']", re.I)


def personal_reason(path):
    """'' when the path is not personal data; otherwise why (by type or by folder)."""
    p = path.replace("\\", "/").lower()
    if set(p.split("/")) & NOISE_PARTS or os.path.basename(p).startswith(".aider"):
        return ""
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


# The catalog of held / blocked personal files (owner 1.12: "a rejected personal file is catalogued, never deleted"). It lives OUTSIDE the
# code (file names of personal documents are personal too): Y:\YB-bridge-memory\personal-data, else agent/home (ignored by git).
CATALOG = os.environ.get("PERSONAL_CATALOG") or ("Y:/YB-bridge-memory/personal-data/CATALOG.jsonl" if os.path.isdir("Y:/YB-bridge-memory")
                                                  else ROOT + "/agent/home/personal-data-catalog.jsonl")


def _sha(path):
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()[:16]
    except OSError:
        return ""


def catalog_entries():
    try:
        return [json.loads(x) for x in open(CATALOG, encoding="utf-8") if x.strip()]
    except OSError:
        return []


def place(path, root=None):
    """Puts a verified copy of a personal file in its proper home (HOME/<same relative path>). The original is never touched. A different
    file at the same home path is not overwritten: the new one gets a hash suffix. Returns (home path, verified) or ("", False)."""
    full = os.path.join(root or ROOT, path)
    sha = _sha(full)
    if not sha:
        return "", False
    dest = os.path.join(HOME, path.replace("\\", "/"))
    if os.path.isfile(dest) and _sha(dest) != sha:
        base, ext = os.path.splitext(dest)
        dest = f"{base}.{sha[:8]}{ext}"
    if not os.path.isfile(dest):
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        tmp = dest + ".part"
        with open(full, "rb") as src, open(tmp, "wb") as dst:
            while True:
                chunk = src.read(1 << 20)
                if not chunk:
                    break
                dst.write(chunk)
        os.replace(tmp, dest)
    return dest.replace("\\", "/"), _sha(dest) == sha


def catalog(path, reason, action, root=None, copy=True):
    """Records a personal file the guard held or blocked and (copy=True) places a verified copy in the personal-data HOME.
    Never moves or deletes the original; one record per path+content."""
    full = os.path.join(root or ROOT, path)
    rec = {"at": dt.datetime.now().isoformat(timespec="seconds"), "path": path.replace("\\", "/"), "reason": reason, "action": action,
           "exists": os.path.isfile(full), "size": os.path.getsize(full) if os.path.isfile(full) else 0, "sha": _sha(full),
           "status": "kept on disk, not in git" if os.path.isfile(full) else "not on disk here"}
    seen = {(e.get("path"), e.get("sha")) for e in catalog_entries()}
    if (rec["path"], rec["sha"]) in seen:
        return False
    if copy and rec["exists"]:
        try:
            rec["home"], rec["home_ok"] = place(path, root)
        except OSError as e:  # the home is unreachable: the record still stands, the copy is retried by home-sync
            rec["home"], rec["home_ok"] = "", False
            rec["home_error"] = str(e)[:80]
    os.makedirs(os.path.dirname(CATALOG), exist_ok=True)
    with open(CATALOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return True


def verify_catalog():
    """Cataloged files that are NOT on disk any more (and not just on another computer): [(path, last record)]. A missing one is a deletion alarm."""
    last = {}
    for e in catalog_entries():
        last[e["path"]] = e
    return [(p, e) for p, e in last.items() if e.get("exists") and not os.path.isfile(os.path.join(ROOT, p))]


def home_sync():
    """Places a verified copy of every cataloged file that has none yet (idempotent). Returns (copied, already_ok, failed)."""
    last = {}
    for e in catalog_entries():
        last[e["path"]] = e
    ok = done = bad = 0
    for p, e in sorted(last.items()):
        if not e.get("exists") or not os.path.isfile(os.path.join(ROOT, p)):
            continue
        if e.get("home_ok") and os.path.isfile(e.get("home", "")) and _sha(e["home"]) == e.get("sha"):
            ok += 1
            continue
        try:
            dest, good = place(p)
        except OSError:
            bad += 1
            continue
        if good:
            # a live file may have changed since it was cataloged: the record now describes the version that was copied
            e.update(home=dest, home_ok=True, sha=_sha(dest), size=os.path.getsize(dest), at=dt.datetime.now().isoformat(timespec="seconds"),
                     action="home-sync: verified copy placed")
            with open(CATALOG, "a", encoding="utf-8") as f:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
            done += 1
        else:
            bad += 1
    return done, ok, bad


def verify_home():
    """Cataloged files whose home copy is missing or differs: [(path, why)]. (An empty list = every personal file has a verified copy.)"""
    last = {}
    for e in catalog_entries():
        last[e["path"]] = e
    out = []
    for p, e in last.items():
        if not e.get("exists"):
            continue
        h = e.get("home", "")
        if not h or not os.path.isfile(h):
            out.append((p, "אין עותק בבית הנתונים"))
        elif _sha(h) != e.get("sha"):
            out.append((p, "העותק שונה מהמקור"))
    return out


def write_index():
    """HOME/INDEX.md: a readable index of the personal data by folder (path, size, where the verified copy is). Returns the file path."""
    last = {}
    for e in catalog_entries():
        last[e["path"]] = e
    by = {}
    for p, e in sorted(last.items()):
        by.setdefault("/".join(p.split("/")[:2]) if p.count("/") > 1 else p.split("/")[0], []).append(e)
    lines = ["# אינדקס הנתונים האישיים של הגשר", "",
             f"נוצר {dt.datetime.now():%Y-%m-%d %H:%M} · {len(last)} קבצים · בית הנתונים: `{HOME}` · קטלוג: `{CATALOG}`", "",
             "נתונים אישיים לא נכנסים לקוד (git). כאן הם מאוחסנים ומאונדקסים; המקור נשאר במקומו ולעולם לא נמחק.", ""]
    for k, es in by.items():
        lines.append(f"## {k} ({len(es)} קבצים, {sum(x.get('size', 0) for x in es) / 1e6:.1f} MB)")
        for x in es[:200]:
            lines.append(f"- `{x['path']}` · {x.get('size', 0) // 1024} KB · {x.get('reason', '')} · עותק: {'✅' if x.get('home_ok') else '❌'}")
        lines.append("")
    path = os.path.join(HOME, "INDEX.md")
    os.makedirs(HOME, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return path


def scan_and_catalog():
    """Catalogs every personal file that exists in the repo folder and is not in git (ignored or untracked). Returns how many were new."""
    # only the personal folders are walked for ignored files (a full ignored listing also walks every .venv and takes minutes)
    dirs = [d for d in sorted(PERSONAL_DIRS) if os.path.isdir(os.path.join(ROOT, d)) and d != "store"]
    out = _git("ls-files", "--others", "--exclude-standard", "-z").split("\0")
    if dirs:
        out += _git("ls-files", "--others", "--ignored", "--exclude-standard", "-z", "--", *dirs).split("\0")
    n = 0
    for f in sorted({x for x in out if x}):
        r = personal_reason(f)
        if r and catalog(f, r, "scan: ignored/untracked, kept on disk"):
            n += 1
    return n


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
        for f, why in bad:
            catalog(f, why, "blocked by pre-commit (file left untouched on disk)")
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
    if cmd == "catalog-scan":
        print("נרשמו בקטלוג:", scan_and_catalog(), "| קובץ:", CATALOG)
        return 0
    if cmd == "verify":
        missing = verify_catalog()
        nohome = verify_home()
        print("קבצים רשומים שנעלמו מהדיסק:", len(missing), "| בלי עותק מאומת בבית הנתונים:", len(nohome))
        for p, e in missing[:20]:
            print("  נעלם:", p, "←", e.get("reason"))
        for p, why in nohome[:20]:
            print("  ", p, "←", why)
        return 1 if (missing or nohome) else 0
    if cmd == "home-sync":
        done, ok, bad = home_sync()
        print(f"הועתקו: {done} | כבר תקינים: {ok} | נכשלו: {bad} | בית: {HOME}")
        print("אינדקס:", write_index())
        return 1 if bad else 0
    if cmd == "index":
        print(write_index())
        return 0
    print(__doc__)
    return 0


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
