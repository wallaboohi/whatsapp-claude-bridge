"""The dashboard's phone control and overview (owner 28.11: "לבצע הכל בטלפון דרך הגשר, בממשק הגשר, מראה פלאפון, גם לטובתי וגם לטובתך").

Used by dash/server.py: GET /phone/screen.jpg (a live frame), GET /phone/status (the overview card), POST /phone/act (a tap, a swipe, a key, text, navigation,
unlock, the scrcpy mirror window). Everything goes through tools/phone_access.py, so the dashboard, the bridge and the AI providers use ONE door. The dashboard
listens on localhost only and POSTs are same-origin only (server.py), like every other owner action.
"""
import io
import json
import os
import sqlite3
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_LAN = {"serial": "", "at": 0.0}


def _pa():
    import phone_access
    return phone_access


def serial():
    """The fastest adb address that answers: the home network when reachable (re-checked every 2 minutes), else Tailscale."""
    import time
    if time.time() - _LAN["at"] > 120:
        _LAN["serial"], _LAN["at"] = (_pa().lan_serial() or ""), time.time()
    return _LAN["serial"] or _pa().DEVICE


def screen_jpeg(width=560):
    pa = _pa()
    r = subprocess.run([pa.phone_sync.adb_exe(), "-s", serial(), "exec-out", "screencap", "-p"], capture_output=True, timeout=25, creationflags=NO_WINDOW)
    if len(r.stdout) < 1000:
        return b"", "image/jpeg"
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(r.stdout)).convert("RGB")
        im = im.resize((width, int(im.height * width / im.width)))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=72)
        return out.getvalue(), "image/jpeg"
    except Exception:
        return r.stdout, "image/png"  # no Pillow in this interpreter: the full PNG still works


def act(d):
    """d: {"do": "tap|swipe|key|text|nav|unlock|wake|mirror|photo|speak", ...}. Fractions (0-1) are mapped to the real screen size."""
    pa = _pa()
    W, H = (pa.calibration().get("screen") or [1220, 2712])
    do = d.get("do")
    if do == "tap":
        return _sh(f"input tap {int(float(d['x']) * W)} {int(float(d['y']) * H)}")
    if do == "swipe":
        return _sh(f"input swipe {int(float(d['x1']) * W)} {int(float(d['y1']) * H)} {int(float(d['x2']) * W)} {int(float(d['y2']) * H)} {int(d.get('ms', 300))}")
    if do == "key":
        keys = {"home": 3, "back": 4, "recents": 187, "power": 26, "vol_up": 24, "vol_down": 25, "enter": 66, "del": 67, "menu": 82}
        return _sh(f"input keyevent {keys[d['name']]}")
    if do == "text":
        import phone_control
        return phone_control.phone_type(str(d.get("s", "")))
    if do == "nav":
        return pa.nav(d.get("what", ""), str(d.get("arg", "")))
    if do == "unlock":
        return pa.unlock()
    if do == "wake":
        return pa.wake()
    if do == "photo":
        return pa.extra("photo", d.get("cam", "back"))
    if do == "speak":
        return pa.extra("speak", str(d.get("s", "")))
    if do == "mirror":
        exe = __import__("phone_audio").scrcpy_exe()
        subprocess.Popen([exe, "-s", serial(), "--window-title", "ראי POCO", "--stay-awake", "--max-size", "1400", "--no-audio"], cwd=ROOT)  # a real window on this desktop
        return {"ok": True, "did": "scrcpy mirror window opened on the desktop"}
    return {"ok": False, "error": "unknown action"}


def _sh(cmd):
    rc, o = _pa().adb("shell", cmd, serial=serial(), timeout=30)
    return {"ok": rc == 0, "out": (o or "")[-120:]}


def status():
    """The overview card: everything the bridge does with the phone and the new channels, from the files (no adb call except the cached last reading)."""
    out = {}
    try:
        lines = open(ROOT + "/agent/phone_monitor.jsonl", encoding="utf-8").read().strip().splitlines()
        out["phone"] = json.loads(lines[-1]) if lines else {}
    except OSError:
        out["phone"] = {}
    try:
        dest = "Y:/תמונות מצלמת POCO יקיר/photos_sync.db"
        c = sqlite3.connect(f"file:{dest}?mode=ro", uri=True, timeout=5)
        out["photos"] = {"on_Y": c.execute("SELECT COUNT(*) FROM photo").fetchone()[0], "freed": c.execute("SELECT COUNT(*) FROM photo WHERE deleted_from_phone IS NOT NULL").fetchone()[0]}
    except Exception:
        out["photos"] = {}
    try:
        c = sqlite3.connect("file:Y:/YB-bridge-memory/phone-audio/phone_audio.db?mode=ro", uri=True, timeout=5)
        out["recordings"] = dict(c.execute("SELECT status, COUNT(*) FROM rec WHERE day = date('now','localtime') GROUP BY status").fetchall())
    except Exception:
        out["recordings"] = {}
    try:
        c = sqlite3.connect(f"file:{ROOT}/agent/inbox.db?mode=ro", uri=True, timeout=5)
        out["inbox"] = dict(c.execute("SELECT channel, COUNT(*) FROM events WHERE day = date('now','localtime') GROUP BY channel").fetchall())
    except Exception:
        out["inbox"] = {}
    try:
        a = json.load(open(ROOT + "/tools/automations.json", encoding="utf-8"))["automations"]
        out["automations"] = {"live": sum(1 for x in a if not x.get("alias_of")), "sending": sum(1 for x in a if str(x.get("sends", "")).startswith("yes"))}
    except Exception:
        out["automations"] = {}
    try:
        shm = open(ROOT + "/agent/home/SHMULIK.md", encoding="utf-8").read()
        import re
        m = re.search(r"פערים פתוחים \((\d+)\)", shm)
        out["shmulik_gaps"] = int(m.group(1)) if m else None
    except OSError:
        out["shmulik_gaps"] = None
    return out
