"""החייאת הטלפון דרך ADB ברשת המקומית (יקיר 30.11): כשה-ntfy וה-Tailscale לא עונים, פותחים את האפליקציות בעצמנו.
שלב 1: מעירים את Termux ומפעילים בו sshd והמאזין של הגשר (HyperOS סוגר אותו ברקע).
שלב 2: פותחים את אפליקציית Tailscale ולוחצים על המתג: כיבוי והדלקה, ובודקים בעץ הממשק שהמתג חזר למצב דלוק.
ברירת מחדל: לא יותר מפעם בשעה (agent/phone_adb_revive.json). לא מצלם מסך, קורא רק את מצב המתג.
    python tools/phone_adb_revive.py [termux|tailscale|all]"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
STATE = ROOT + "/agent/phone_adb_revive.json"
ADB = shutil.which("adb") or "Y:/android-dev/sdk/platform-tools/adb.exe"
FALLBACK_ADDR = "192.168.0.176:5555"
MIN_GAP = 3600


def _run(args, timeout=30):
    r = subprocess.run([ADB] + args, capture_output=True, text=True, timeout=timeout, creationflags=0x08000000)
    return (r.stdout or "") + (r.stderr or "")


def device():
    for _ in range(2):
        for ln in _run(["devices"]).splitlines()[1:]:
            parts = ln.split()
            if len(parts) == 2 and parts[1] == "device":
                return parts[0]
        _run(["connect", FALLBACK_ADDR], 15)
    return ""


def _sh(dev, cmd, timeout=30):
    return _run(["-s", dev, "shell", cmd], timeout)


def _home(dev):
    _sh(dev, "am start -a android.intent.action.MAIN -c android.intent.category.HOME")


def wake(dev):
    _sh(dev, "input keyevent KEYCODE_WAKEUP")
    time.sleep(1)


def revive_termux(dev):
    """מפעיל sshd והמאזין בתוך Termux; מחזיר True אחרי שהמאזין רץ (נבדק ב-ntfy ping על ידי הקורא)."""
    wake(dev)
    _sh(dev, "am start -n com.termux/.app.TermuxActivity")
    time.sleep(3)
    cmd = "sh ~/bin/start-listener.sh"
    _sh(dev, "input text \"" + cmd.replace(" ", "%s") + "\"")
    _sh(dev, "input keyevent 66")
    time.sleep(6)
    _home(dev)
    return True


def _switch_state(dev):
    """(מרכז-x, מרכז-y, מסומן) של מתג Tailscale, או None."""
    p = os.path.join(tempfile.gettempdir(), "ts_ui.xml")
    _sh(dev, "uiautomator dump /sdcard/ts_ui.xml")
    _run(["-s", dev, "pull", "/sdcard/ts_ui.xml", p])
    _sh(dev, "rm /sdcard/ts_ui.xml")
    try:
        root = ET.parse(p).getroot()
    except (OSError, ET.ParseError):
        return None
    for n in root.iter("node"):
        if n.get("package") == "com.tailscale.ipn" and n.get("checkable") == "true":
            m = re.findall(r"\d+", n.get("bounds", ""))
            if len(m) == 4:
                x1, y1, x2, y2 = map(int, m)
                return (x1 + x2) // 2, (y1 + y2) // 2, n.get("checked") == "true"
    return None


TS_IP = "100.115.100.33"


def phone_reachable(wait=0):
    """האם הטלפון עונה ב-Tailscale (tailscale ping). בודק שוב ושוב עד wait שניות: התצוגה של הנייח מתעדכנת באיחור."""
    end = time.time() + wait
    while True:
        r = subprocess.run(["tailscale", "ping", "-c", "1", "--timeout", "3s", TS_IP], capture_output=True, text=True,
                           timeout=15, creationflags=0x08000000)
        if "pong" in (r.stdout or ""):
            return True
        if time.time() >= end:
            return False
        time.sleep(2)


def _connect_button(dev):
    """מרכז הכפתור 'Connect' במסך Tailscale, אם מוצג (מצב 'Not connected'), אחרת None."""
    p = os.path.join(tempfile.gettempdir(), "ts_ui2.xml")
    _sh(dev, "uiautomator dump /sdcard/ts_ui.xml")
    _run(["-s", dev, "pull", "/sdcard/ts_ui.xml", p])
    _sh(dev, "rm /sdcard/ts_ui.xml")
    try:
        root = ET.parse(p).getroot()
    except (OSError, ET.ParseError):
        return None
    for n in root.iter("node"):
        if n.get("package") == "com.tailscale.ipn" and n.get("text") == "Connect":
            m = re.findall(r"\d+", n.get("bounds", ""))
            if len(m) == 4:
                x1, y1, x2, y2 = map(int, m)
                return (x1 + x2) // 2, (y1 + y2) // 2
    return None


def toggle_tailscale(dev):
    """מחבר את Tailscale דרך האפליקציה. קודם בודק אם כבר מחובר (עם המתנה לעדכון), אחר כך לוחץ Connect אם מוצג,
    ורק אם עדיין לא עונה: כיבוי והדלקה. אחרי כל פעולה ממתין ובודק מחדש. מחזיר (הצלחה, תיאור)."""
    if phone_reachable(10):
        return True, "כבר מחובר, לא נגעתי"
    wake(dev)
    _sh(dev, "am start -n com.tailscale.ipn/.MainActivity")
    time.sleep(3)
    b = _connect_button(dev)
    if b:  # מצב "Not connected": לוחצים Connect וממתינים שהנייח יראה אותו
        _sh(dev, f"input tap {b[0]} {b[1]}")
        if phone_reachable(40):
            _home(dev)
            return True, "לחצתי Connect והטלפון ענה"
    s = _switch_state(dev)
    if not s:
        _home(dev)
        return False, "לא נמצא מתג או כפתור Connect (ייתכן שהמסך נעול או שהאפליקציה בגרסה אחרת)"
    x, y, on = s
    if on:  # מוצג כמחובר אבל לא עונה (משולש אדום): כיבוי והדלקה
        _sh(dev, f"input tap {x} {y}")
        time.sleep(4)
        _sh(dev, f"input tap {x} {y}")
    ok = phone_reachable(40)
    _home(dev)
    return ok, "הטלפון ענה אחרי כיבוי והדלקה" if ok else "הטלפון לא ענה גם אחרי כיבוי והדלקה"


def allowed():
    try:
        last = json.load(open(STATE, encoding="utf-8")).get("t", 0)
    except (OSError, ValueError):
        last = 0
    return time.time() - last >= MIN_GAP


def mark():
    json.dump({"t": time.time()}, open(STATE, "w", encoding="utf-8"))


def revive(what="all", force=False):
    if not force and not allowed():
        return {"state": "rate-limited"}
    dev = device()
    if not dev:
        return {"state": "no-adb"}
    mark()
    out = {"state": "done", "device": dev}
    if what in ("termux", "all"):
        out["termux"] = revive_termux(dev)
    if what in ("tailscale", "all"):
        out["tailscale"] = toggle_tailscale(dev)
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(revive(sys.argv[1] if len(sys.argv) > 1 else "all", force=True))
