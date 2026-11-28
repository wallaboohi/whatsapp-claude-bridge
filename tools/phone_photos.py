"""The camera roll of the phone lives on Y: (owner 28.11: "סנכרון תמידי של כל גלריית המצלמה לתיקייה בY, ושכל תמונה שתצולם תעבור לשם ולא תתפוס מקום בפלאפון").

Every file of /sdcard/DCIM/Camera is copied to  Y:/תמונות מצלמת POCO יקיר/<YYYY>/<YYYY-MM>/  and checked (size and SHA-256 compared with the copy on the phone). Only a verified
copy that is older than GRACE_HOURS is removed from the phone, so an upload that Nextcloud may be doing at the same time is not cut. Nothing else on the phone is touched.

    python tools/pyenv.py run tools/phone_photos.py sync [--no-delete]   copy new files, verify, free the phone's space (default)
    python tools/pyenv.py run tools/phone_photos.py status               what is on the phone, what is on Y:, what waits
Index: <Y folder>/photos_sync.db. The bridge runs `sync` every 15 minutes (agent.py phone_photos_loop); a run in progress is never started twice.
"""
import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phone_access as pa  # noqa: E402

DEST = os.environ.get("PHONE_PHOTOS_DIR", "Y:/תמונות מצלמת POCO יקיר")
SRC = "/sdcard/DCIM/Camera"
GRACE_HOURS = 2
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LOCK = DEST + "/.sync.lock"


def db():
    os.makedirs(DEST, exist_ok=True)
    c = sqlite3.connect(DEST + "/photos_sync.db", timeout=30)
    c.execute("CREATE TABLE IF NOT EXISTS photo (name TEXT, size INTEGER, mtime INTEGER, sha TEXT, dest TEXT, copied TEXT, deleted_from_phone TEXT, PRIMARY KEY (name, size, mtime))")
    return c


def listing():
    """[(name, size, mtime_epoch)] of the files in DCIM/Camera."""
    rc, o = pa.adb("shell", f"cd {SRC} && find . -maxdepth 1 -type f -printf '%f|%s|%T@\\n' 2>/dev/null || ls -l --time-style=+%s", timeout=120)
    out = []
    for line in (o or "").splitlines():
        m = re.match(r"^(.+)\|(\d+)\|(\d+)", line.strip())
        if m:
            out.append((m.group(1), int(m.group(2)), int(m.group(3))))
    return out


def sha_local(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def sync(delete=True, limit=0):
    if os.path.exists(LOCK) and time.time() - os.path.getmtime(LOCK) < 6 * 3600:
        return {"ok": False, "skipped": "another sync is running"}
    os.makedirs(DEST, exist_ok=True)
    open(LOCK, "w").write(str(os.getpid()))
    try:
        c = db()
        files = listing()
        serial = pa.lan_serial() or pa.DEVICE  # big transfers over the home network when the phone is reachable there
        copied = freed = failed = 0
        freed_bytes = 0
        done_names = set()
        for name, size, mt in sorted(files, key=lambda x: x[2]):
            if limit and copied >= limit:
                break
            row = c.execute("SELECT dest, copied, deleted_from_phone FROM photo WHERE name=? AND size=? AND mtime=?", (name, size, mt)).fetchone()
            d = dt.datetime.fromtimestamp(mt)
            folder = f"{DEST}/{d:%Y}/{d:%Y-%m}"
            dest = f"{folder}/{name}"
            if not row:
                os.makedirs(folder, exist_ok=True)
                r = subprocess.run([pa.phone_sync.adb_exe(), "-s", serial, "pull", f"{SRC}/{name}", dest], capture_output=True, timeout=600, creationflags=NO_WINDOW)
                if r.returncode or not os.path.exists(dest) or os.path.getsize(dest) != size:
                    failed += 1
                    continue
                rc, o = pa.adb("shell", f"sha256sum '{SRC}/{name}'", serial=serial, timeout=300)
                remote = (o.split() or [""])[0]
                local = sha_local(dest)
                if remote and remote != local:
                    os.remove(dest)
                    failed += 1
                    continue
                os.utime(dest, (mt, mt))
                c.execute("INSERT OR REPLACE INTO photo VALUES (?,?,?,?,?,?,NULL)", (name, size, mt, local, dest, dt.datetime.now().isoformat(timespec="seconds")))
                c.commit()
                copied += 1
                row = (dest, "now", None)
            if delete and row and not row[2] and time.time() - mt > GRACE_HOURS * 3600 and os.path.exists(row[0]) and os.path.getsize(row[0]) == size:
                rc, o = pa.adb("shell", f"rm -f '{SRC}/{name}'", timeout=60)
                if rc == 0:
                    c.execute("UPDATE photo SET deleted_from_phone=? WHERE name=? AND size=? AND mtime=?", (dt.datetime.now().isoformat(timespec="seconds"), name, size, mt))
                    c.commit()
                    freed += 1
                    freed_bytes += size
        if freed:
            pa.adb("shell", "content call --uri content://media/ --method scan_volume --arg external_primary", timeout=60)  # the gallery forgets what was moved
        return {"ok": True, "on_phone": len(files), "copied": copied, "freed_from_phone": freed, "freed_mb": round(freed_bytes / 1e6), "failed": failed}
    finally:
        try:
            os.remove(LOCK)
        except OSError:
            pass


def status():
    files = listing()
    c = db()
    n = c.execute("SELECT COUNT(*) FROM photo").fetchone()[0]
    gone = c.execute("SELECT COUNT(*) FROM photo WHERE deleted_from_phone IS NOT NULL").fetchone()[0]
    waiting = sum(1 for f in files if not c.execute("SELECT 1 FROM photo WHERE name=? AND size=? AND mtime=?", (f[0], f[1], f[2])).fetchone())
    return {"on_phone": len(files), "phone_mb": round(sum(f[1] for f in files) / 1e6), "on_Y": n, "removed_from_phone": gone, "waiting_to_copy": waiting, "dest": DEST}


if __name__ == "__main__":
    a = sys.argv[1:] or ["status"]
    if a[0] == "sync":
        print(json.dumps(sync(delete="--no-delete" not in a, limit=int(a[a.index("--limit") + 1]) if "--limit" in a else 0), ensure_ascii=False))
    else:
        print(json.dumps(status(), ensure_ascii=False))
