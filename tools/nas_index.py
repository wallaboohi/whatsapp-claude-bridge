"""Index and search of the TrueNAS share (owner 28.11: "אנדקס את תוכן הנס" and "בדוק חיפוש לנס").

Reads the NAS only (never writes, moves or deletes there). The index is a local SQLite file with a full-text table over the path and
the name, and for small text-like files also the first part of the content:
  <Y:/YB-bridge-memory/nas_index/nas_index.db>

  python -X utf8 tools/nas_index.py build [--root \\\\10.0.0.154\\YAKIR] [--content]   walk the share and refresh the index
  python -X utf8 tools/nas_index.py search "<words>" [limit]                         search names, paths and (when indexed) content
  python -X utf8 tools/nas_index.py stats                                            counts, size, last build

A file that is no longer on the NAS is marked gone, not deleted from the index. Content is read only for text files up to 256 KB
(txt, md, csv, json, log, py, html ...) and capped at 20 KB each; binary documents are found by name and path.
"""
import datetime as dt
import json
import os
import re
import sqlite3
import sys
import time

ROOT_DEFAULT = r"\\10.0.0.154\YAKIR"
DB_PATH = os.environ.get("NAS_INDEX_DB", "Y:/YB-bridge-memory/nas_index/nas_index.db")
TEXT_EXT = {".txt", ".md", ".csv", ".json", ".log", ".py", ".html", ".htm", ".xml", ".yml", ".yaml", ".ini", ".cfg", ".toml", ".sql", ".srt", ".js", ".ts"}
SKIP_DIRS = {"$RECYCLE.BIN", "System Volume Information", ".git", "node_modules", "__pycache__", ".snapshots", ".zfs", ".venv", "site-packages",
             ".venv-py313-backup", ".pytest_tmp", "browser_profile"}
MAX_TEXT_SIZE = 256 * 1024
MAX_TEXT_CHARS = 20000


def connect():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=60)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY, name TEXT, ext TEXT, size INTEGER, mtime TEXT, seen TEXT, gone INTEGER DEFAULT 0)")
    db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(path, name, body, tokenize='unicode61')")
    db.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)")
    return db


def tokens(s):
    """Underscores, dots and dashes split words so a name like 'דוח_2026-10.pdf' is found by 'דוח' and '2026'."""
    return re.sub(r"[_.\-\\/]+", " ", s or "")


def build(root, content=False, log=print):
    db = connect()
    started = dt.datetime.now().isoformat(timespec="seconds")
    n = new = 0
    t0 = time.time()
    stack = [root]
    while stack:
        d = stack.pop()
        try:
            it = os.scandir(d)
        except OSError as e:
            log("skip folder", d, str(e)[:80])
            continue
        with it:
            for e in it:
                try:
                    if e.is_dir(follow_symlinks=False):
                        if e.name not in SKIP_DIRS:
                            stack.append(e.path)
                        continue
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                n += 1
                rel = os.path.relpath(e.path, root).replace("\\", "/")
                ext = os.path.splitext(e.name)[1].lower()
                mt = dt.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds")
                old = db.execute("SELECT size, mtime FROM files WHERE path = ?", (rel,)).fetchone()
                if old and old[0] == st.st_size and old[1] == mt:
                    db.execute("UPDATE files SET seen = ?, gone = 0 WHERE path = ?", (started, rel))
                    continue
                body = ""
                if content and ext in TEXT_EXT and st.st_size <= MAX_TEXT_SIZE:
                    try:
                        with open(e.path, encoding="utf-8", errors="ignore") as f:
                            body = f.read(MAX_TEXT_CHARS)
                    except OSError:
                        pass
                db.execute("INSERT OR REPLACE INTO files (path, name, ext, size, mtime, seen, gone) VALUES (?,?,?,?,?,?,0)",
                           (rel, e.name, ext, st.st_size, mt, started))
                db.execute("DELETE FROM fts WHERE path = ?", (rel,))
                db.execute("INSERT INTO fts (path, name, body) VALUES (?,?,?)", (rel, tokens(e.name), tokens(rel) + " " + body))
                new += 1
                if n % 2000 == 0:
                    db.commit()
                    log(f"{n} files, {new} new/changed, {int(time.time() - t0)} s")
    gone = db.execute("UPDATE files SET gone = 1 WHERE seen < ? AND gone = 0", (started,)).rowcount
    db.execute("INSERT OR REPLACE INTO meta VALUES ('last_build', ?)", (json.dumps({"at": started, "root": root, "files": n, "new": new, "gone": gone, "content": content,
                                                                                     "seconds": int(time.time() - t0)}),))
    db.commit()
    log(f"done: {n} files, {new} new/changed, {gone} gone, {int(time.time() - t0)} s")
    return n, new, gone


def search(q, limit=15):
    """[(path, size, mtime)] — every word must appear (AND); a word is a prefix match."""
    words = [w for w in re.findall(r"[\w\u0590-\u05ff]+", q or "") if len(w) > 0]
    if not words:
        return []
    match = " ".join(f'"{w}"*' for w in words)
    db = connect()
    rows = db.execute("SELECT f.path, f.size, f.mtime FROM fts JOIN files f ON f.path = fts.path WHERE fts MATCH ? AND f.gone = 0 "
                      "ORDER BY rank LIMIT ?", (match, int(limit))).fetchall()
    return rows


def stats():
    db = connect()
    n, size = db.execute("SELECT COUNT(*), COALESCE(SUM(size),0) FROM files WHERE gone = 0").fetchone()
    last = db.execute("SELECT v FROM meta WHERE k = 'last_build'").fetchone()
    return {"files": n, "gb": round(size / 1e9, 1), "last_build": json.loads(last[0]) if last else None}


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] not in ("build", "search", "stats"):
        print(__doc__)
        sys.exit(2)
    if a[0] == "build":
        root = a[a.index("--root") + 1] if "--root" in a else ROOT_DEFAULT
        build(root, "--content" in a)
    elif a[0] == "search":
        for p, s, m in search(a[1] if len(a) > 1 else "", int(a[2]) if len(a) > 2 else 15):
            print(f"{m[:10]}  {s:>12,}  {p}")
    else:
        print(json.dumps(stats(), ensure_ascii=False, indent=1))
