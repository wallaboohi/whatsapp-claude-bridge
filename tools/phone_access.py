"""The bridge's one door to the phone (owner 28.11): "הגישה של הגשר לפלאפון לא תהיה מוגבלת בכלל, תדע להרים את כל ערוצי התקשורת לבד,
תדליק מסך ותיכנס". Pure code: the bridge, a script or any AI provider runs it; no AI is needed.

    python -X utf8 tools/phone_access.py status     every channel (adb over Tailscale, adb over USB, wireless debugging, Termux ssh, ntfy) + screen state
    python -X utf8 tools/phone_access.py ensure     bring every channel up in order, wake the screen, unlock it   (what to run before any phone work)
    python -X utf8 tools/phone_access.py wake       screen on
    python -X utf8 tools/phone_access.py unlock     wake + draw the unlock pattern (from secrets/phone_unlock.md, line "PATTERN: ...")
    python -X utf8 tools/phone_access.py calibrate  re-measure the screen and the pattern grid (tools/phone/calibration.json)
    python -X utf8 tools/phone_access.py shizuku    start the Shizuku service when it is not running
    python -X utf8 tools/phone_access.py tap "<text>"  tap a button by its text
    python -X utf8 tools/phone_access.py channels   the spec of the channels (tools/phone/access.json) that Shmulik checks

The owner's standing permission (28.11): the bridge and every AI open the phone on the owner's order, without asking again. The unlock
pattern is a secret: it stays in secrets/phone_unlock.md, never in messages, logs or git. Prints JSON.
The pattern grid is read live from the lock screen (lockPatternView bounds), so it works at any screen size.
"""
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phone_sync  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEVICE = phone_sync.DEVICE
NO_WINDOW = phone_sync.NO_WINDOW
UNLOCK_FILE = os.path.join(ROOT, "secrets", "phone_unlock.md")
SPEC = os.path.join(ROOT, "tools", "phone", "access.json")


LAN_FILE = os.path.join(ROOT, "tools", "phone", "lan_serial.txt")  # the phone's last known home-network address (written when it answers)


def _run(cmd, timeout):
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
        return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace").strip()
    except subprocess.TimeoutExpired:
        return 1, "timeout"
    except Exception as e:  # adb missing
        return 1, str(e)[:120]


def adb(*args, serial=None, timeout=30):
    cmd = [phone_sync.adb_exe()] + (["-s", serial or DEVICE] if (serial or DEVICE) else []) + list(args)
    rc, out = _run(cmd, timeout)
    if serial is None and rc != 0 and "not found" in out:
        # Tailscale path is down (owner 28.11: the phone is reachable on the home Wi-Fi even when Tailscale is not): try the last known LAN address
        try:
            lan = open(LAN_FILE).read().strip()
        except OSError:
            lan = "192.168.0.176:5555"
        exe = phone_sync.adb_exe()
        _run([exe, "connect", lan], 12)
        rc2, out2 = _run([exe, "-s", lan] + list(args), timeout)
        if rc2 == 0 or "not found" not in out2:
            return rc2, out2
    return rc, out


def _helper(name, *args, timeout=120):
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(ROOT, "tools", name), *args], capture_output=True, timeout=timeout,
                       creationflags=NO_WINDOW, cwd=ROOT)
    lines = (r.stdout or b"").decode("utf-8", "replace").strip().splitlines()
    try:
        return json.loads(lines[-1]) if lines else {}
    except ValueError:
        return {"raw": " ".join(lines)[-200:]}


def screen():
    """{'awake': bool, 'locked': bool, 'focus': str} — '' when the phone does not answer."""
    rc, out = adb("shell", "dumpsys power | grep mWakefulness=; dumpsys window | grep -E 'mCurrentFocus|isKeyguardShowing'; "
                           "dumpsys window | grep -E 'mShowingLockscreen|mDreamingLockscreen' | head -2", timeout=25)
    if rc:
        return {"answers": False, "detail": out[:100]}
    awake = "mWakefulness=Awake" in out
    focus = (re.search(r"mCurrentFocus=Window\{\S+ \S+ ([^\s}]+)", out) or [None, ""])[1]
    # locked = the keyguard is up (isKeyguardShowing=true), or the focus is the shade/keyguard window; a plain "Keyguard" substring would also
    # match "isKeyguardShowing=false"
    locked = "isKeyguardShowing=true" in out or bool(re.search(r"Keyguard|Bouncer", focus)) or (awake and focus.endswith("NotificationShade") and "isKeyguardShowing=false" not in out)
    return {"answers": True, "awake": awake, "locked": locked, "focus": focus}


def wake():
    adb("shell", "input keyevent 224")  # WAKEUP: never POWER (26) — that toggles and can put the screen to sleep
    time.sleep(1.2)
    return screen()


def _log(event):
    """Owner 1.12: every open/close of the phone's screen is logged with who asked (before: no trace, so a lock or a hang-up could not be tied to anyone)."""
    try:
        with open(os.path.join(ROOT, "agent", "phone_access.log"), "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%F %T')} pid={os.getpid()} {event} | {' '.join(sys.argv)[:120]}\n")
    except OSError:
        pass


def in_call():
    """True while the phone is in a call (ringing or active, any SIM or VoWiFi). Owner 1.12: the bridge must never swipe, draw or type on the phone
    then: the unlock sequence would land on the call screen (the risk the owner reported: calls cut off since the bridge can open the phone)."""
    rc, out = adb("shell", "dumpsys telephony.registry | grep -E 'mCallState'", timeout=20)
    return rc == 0 and bool(re.search(r"mCallState=[12]", out))


def pattern_from_file():
    try:
        t = open(UNLOCK_FILE, encoding="utf-8").read()
    except OSError:
        return []
    m = re.findall(r"^PATTERN:\s*([1-9](?:\s+[1-9])+)\s*$", t, re.M)
    return [int(x) for x in m[-1].split()] if m else []  # the last one in the file is the current one


def _grid():
    """Centres of the 3x3 pattern nodes from the live lock screen; None when the pattern view is not shown."""
    rc, xml = adb("shell", "cat /data/local/tmp/_lock.xml")
    m = re.search(r'resource-id="[^"]*lockPatternView"[^>]*?bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', xml or "")
    if not m:
        return None
    x0, y0, x1, y1 = map(int, m.groups())
    cw, ch = (x1 - x0) / 3, (y1 - y0) / 3
    return {n: (int(x0 + cw * ((n - 1) % 3 + 0.5)), int(y0 + ch * ((n - 1) // 3 + 0.5))) for n in range(1, 10)}


GRID_CACHE = os.path.join(ROOT, "agent", "phone_grid.json")
DEFAULT_BOUNDS = (115, 1404, 1104, 2393)  # measured live 28.11 on the POCO X7 lock screen (lockPatternView)


def _centres(b):
    x0, y0, x1, y1 = b
    cw, ch = (x1 - x0) / 3, (y1 - y0) / 3
    return {n: (int(x0 + cw * ((n - 1) % 3 + 0.5)), int(y0 + ch * ((n - 1) // 3 + 0.5))) for n in range(1, 10)}


def _draw_cmds(pts):
    prev = pts[0]
    cmds = [f"input motionevent DOWN {prev[0]} {prev[1]}"]
    for p in pts[1:]:
        for k in (1, 2, 3):
            cmds.append(f"input motionevent MOVE {int(prev[0] + (p[0] - prev[0]) * k / 3)} {int(prev[1] + (p[1] - prev[1]) * k / 3)}")
        prev = p
    cmds.append(f"input motionevent UP {prev[0]} {prev[1]}")
    return cmds


RELOCK_IDLE = 75  # seconds without a screen action before the phone is put back to sleep (owner 29.11: it stayed open forever)
RELOCK_LOCAL = os.path.join(ROOT, "tools", "phone", "relock.sh")  # the watcher that runs on the phone (owner 1.12: skips calls and the owner's own use)


def touch_use():
    """Marks 'the screen was just used' on the phone itself; the relock watcher there sleeps the screen after RELOCK_IDLE quiet seconds."""
    adb("shell", "date +%s > /data/local/tmp/_lastuse", timeout=15)


def arm_relock():
    """Owner 29.11: open the phone only while work needs it, then leave it locked and wait. Runs ON the phone (survives this process); one watcher at a time."""
    touch_use()
    adb("push", RELOCK_LOCAL, "/data/local/tmp/relock.sh", timeout=30)
    adb("shell", "[ -f /data/local/tmp/_relock.pid ] && kill -0 $(cat /data/local/tmp/_relock.pid) 2>/dev/null || "
                 f"(nohup sh /data/local/tmp/relock.sh {RELOCK_IDLE} >/dev/null 2>&1 &)", timeout=20)
    _log("relock armed")


def unlock():
    """Wake, open the pattern screen and draw the pattern in ONE shell command on the phone: the pattern screen closes within seconds,
    and every adb call over Tailscale takes about a second. The grid comes from the last live measurement (agent/phone_grid.json)."""
    s = wake()
    if not s.get("answers"):
        return {"ok": False, "step": "phone does not answer", **s}
    if not s.get("locked"):
        return {"ok": True, "note": "already unlocked", **s}
    if in_call():  # owner 1.12: no swipes or pattern drawing while a call is on (they could land on the call screen and hang it up)
        _log("unlock SKIPPED: call active")
        return {"ok": False, "step": "call active: not touching the screen", "in_call": True, **s}
    _log("unlock")
    pat = pattern_from_file()
    if not pat:
        return {"ok": False, "step": "no PATTERN line in secrets/phone_unlock.md"}
    try:
        bounds = tuple(json.load(open(GRID_CACHE))["bounds"])
    except (OSError, ValueError, KeyError):
        bounds = DEFAULT_BOUNDS
    for attempt in range(2):  # at most two tries: five wrong patterns in a row lock the phone for 30 seconds
        pts = [_centres(bounds)[n] for n in pat]
        # the SECOND swipe is at x=40, outside the pattern grid (x 115-1104): at x=610 it drew the middle column on the open pattern screen = a wrong code on every unlock (owner 28.11). The swipe starts at y=2200: from 2500 it falls in the system gesture zone at the bottom edge and does not open the pattern screen
        # (owner 28.11); two swipes up, then the drawing, all in one shell command (verified live: this exact sequence unlocked the phone)
        adb("shell", "; ".join(["input keyevent 224", "sleep 1", "input swipe 610 2200 610 700 250", "sleep 2",
                                "input swipe 40 2200 40 600 350", "sleep 2.5"] + _draw_cmds(pts)), timeout=60)
        time.sleep(1.5)
        s = screen()
        if s.get("answers") and not s.get("locked"):
            arm_relock()  # we opened it, so we close it when the work is over
            return {"ok": True, "opened": True, **s}
        # not open: measure the real grid once and retry with it
        adb("shell", "input keyevent 224; sleep 1; input swipe 610 2200 610 700 250; sleep 2; input swipe 40 2200 40 600 350; sleep 2; "
                     "uiautomator dump /data/local/tmp/_lock.xml >/dev/null 2>&1")
        g = _grid()
        if g:
            xs = sorted({v[0] for v in g.values()})
            ys = sorted({v[1] for v in g.values()})
            half = (xs[1] - xs[0]) // 2
            bounds = (xs[0] - half, ys[0] - half, xs[2] + half, ys[2] + half)
            os.makedirs(os.path.dirname(GRID_CACHE), exist_ok=True)
            json.dump({"bounds": list(bounds), "at": time.strftime("%Y-%m-%d %H:%M")}, open(GRID_CACHE, "w"))
    return {"ok": False, "step": "pattern was drawn but the phone is still locked", **screen()}


CALIB = os.path.join(ROOT, "tools", "phone", "calibration.json")
_READY = {"at": 0.0, "busy": False}


def calibration():
    try:
        return json.load(open(CALIB, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def calibrate():
    """Re-measures what can drift (screen size, the pattern grid) and writes tools/phone/calibration.json together with the fixed
    knowledge: where the system gesture zone starts, the swipe that opens the lock screen, button positions that were verified live."""
    c = calibration()
    rc, o = adb("shell", "wm size")
    m = re.search(r"(\d+)x(\d+)", o or "")
    if m:
        c["screen"] = [int(m.group(1)), int(m.group(2))]
    c.setdefault("lock", {}).update({"swipe_up": [610, 2200, 610, 700], "swipe_up_2": [610, 2200, 610, 600],
                                     "why": "a swipe starting at y>=2500 is inside the bottom system-gesture zone and does not open the pattern screen"})
    u = unlock() if screen().get("locked") else {"ok": True}
    if os.path.exists(GRID_CACHE):
        c["lock"]["pattern_bounds"] = json.load(open(GRID_CACHE)).get("bounds")
    c["measured_at"] = time.strftime("%Y-%m-%d %H:%M")
    json.dump(c, open(CALIB, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return {"ok": True, "calibration": c, "unlock": u.get("ok")}


def tap_text(text, exact=False):
    """Tap the first node whose text or description contains `text` (works at any size/language; no fixed coordinates)."""
    adb("shell", "uiautomator dump /data/local/tmp/_ui.xml >/dev/null 2>&1")
    rc, xml = adb("shell", "cat /data/local/tmp/_ui.xml")
    for m in re.finditer(r'<node [^>]*?text="([^"]*)"[^>]*?content-desc="([^"]*)"[^>]*?bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', xml or ""):
        t, d = m.group(1), m.group(2)
        if (text == t or text == d) if exact else (text in t or text in d):
            x0, y0, x1, y1 = map(int, m.groups()[2:])
            adb("shell", f"input tap {(x0 + x1) // 2} {(y0 + y1) // 2}")
            return {"ok": True, "tapped": text, "at": [(x0 + x1) // 2, (y0 + y1) // 2]}
    return {"ok": False, "not_found": text}


def shizuku():
    """Shizuku server running? If not, start it with the official command of its app (the apk path changes on update, so it is read live)."""
    rc, o = adb("shell", "ps -A | grep shizuku_server")
    if "shizuku_server" in o:
        return {"ok": True, "running": True}
    rc, o = adb("shell", "pm path moe.shizuku.privileged.api")
    m = re.search(r"package:(.+)/base\.apk", o or "")
    if not m:
        return {"ok": False, "step": "Shizuku app is not installed"}
    rc, out = adb("shell", f"{m.group(1)}/lib/arm64/libshizuku.so", timeout=60)
    time.sleep(3)
    rc, o = adb("shell", "ps -A | grep shizuku_server")
    return {"ok": "shizuku_server" in o, "started": True, "tail": out[-120:]}


def ready():
    """Called before any work on the phone (phone_control.adb_cmd does it): the screen is on and unlocked. Checked at most once a minute."""
    if _READY["busy"] or time.time() - _READY["at"] < 60:
        if not _READY["busy"]:
            try:
                import threading
                threading.Thread(target=touch_use, daemon=True).start()  # still working: postpone the relock
            except Exception:  # noqa: BLE001
                pass
        return {"ok": True, "skipped": True}
    _READY["busy"] = True
    try:
        r = unlock()
        if r.get("ok"):
            _READY["at"] = time.time()
        return r
    finally:
        _READY["busy"] = False



def termux_up():
    """sshd and the ntfy listener live inside Termux. When they are down the phone's Termux was killed (a reboot, the battery manager): open Termux on the
    unlocked screen and type the two start commands, then check that port 8022 answers. Returns what is up after."""
    if in_call():  # owner 1.12: opening Termux and typing over a call screen is exactly what must not happen
        _log("termux_up SKIPPED: call active")
        return {"ok": False, "step": "call active: not touching the screen", "in_call": True}
    s = unlock()
    if not s.get("ok"):
        return {"ok": False, "step": "phone locked", **s}
    _log("termux_up")
    adb("shell", "am start -n com.termux/.app.TermuxActivity")
    time.sleep(3)
    for cmd in ("sshd", "nohup sh ~/bin/bridge-phone.sh > /dev/null 2>&1 &"):
        adb("shell", "input text '" + cmd.replace(" ", "%s") + "'")
        adb("shell", "input keyevent 66")
        time.sleep(1.5)
    adb("shell", "input keyevent 3")  # back to the home screen
    time.sleep(2)
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "phone", "echo ok"], capture_output=True, timeout=30, creationflags=NO_WINDOW)
    n = _helper("phone_net.py", "status", timeout=60)
    return {"ok": b"ok" in (r.stdout or b""), "ssh": b"ok" in (r.stdout or b""), "ntfy_listener": bool(n.get("listener"))}


def nav(what, arg=""):
    """Navigation and volume from the calibration (tools/phone/calibration.json): home | back | recents | drawer | notifications | quicksettings |
    volume get|up|down|set N | screenshot <file>. Opens the phone first when it is locked."""
    ready()
    c = calibration()
    w = (what or "").lower()
    if w in ("home", "back", "recents"):
        adb("shell", f"input keyevent {c['nav']['keyevents'][w]}")
        return {"ok": True, "did": w}
    if w == "drawer":
        adb("shell", "input keyevent 3; sleep 1; input swipe 610 2300 610 800 300")
        return {"ok": True, "did": "app drawer"}
    if w == "notifications":
        adb("shell", "input swipe 900 20 900 900 300")
        return {"ok": True, "did": "notification shade"}
    if w == "quicksettings":
        adb("shell", "input swipe 300 20 300 900 300")
        return {"ok": True, "did": "quick settings"}
    if w == "volume":
        stream = c.get("volume", {}).get("music_stream", 3)
        if arg in ("up", "down"):
            adb("shell", f"input keyevent {24 if arg == 'up' else 25}")
        elif str(arg).isdigit():
            adb("shell", f"cmd audio set-volume {stream} {int(arg)}")  # media_session --set does not change the volume on HyperOS (measured 28.11)
        rc, o = adb("shell", f"cmd media_session volume --stream {stream} --get")
        m = re.search(r"volume is (\d+)(?: in range \[(\d+)\.\.(\d+)\])?", o or "")
        return {"ok": rc == 0, "volume": m.group(1) if m else o[-80:], "range": [m.group(2), m.group(3)] if m and m.group(2) else None}
    if w == "screenshot":
        out = arg or os.path.join(ROOT, "scratch", "phone-screen.png")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        r = subprocess.run([phone_sync.adb_exe(), "-s", DEVICE, "exec-out", "screencap", "-p"], capture_output=True, timeout=40, creationflags=NO_WINDOW)
        open(out, "wb").write(r.stdout)
        return {"ok": len(r.stdout) > 1000, "file": out, "bytes": len(r.stdout)}
    return {"ok": False, "error": "home|back|recents|drawer|notifications|quicksettings|volume|screenshot"}


def notifications(limit=30):
    """The phone's current notifications (package, title, text) from `dumpsys notification --noredact` — read-only."""
    # owner 01.12: NO ready()/unlock here - dumpsys is a read and phone_push runs this every 2 minutes; unlocking opened the phone and typed the code in a loop
    rc, o = adb("shell", "dumpsys notification --noredact", timeout=60)
    out, cur = [], {}
    for line in (o or "").splitlines():
        s = line.strip()
        m = re.match(r"NotificationRecord\(.*? pkg=(\S+)", s)
        if m:
            if cur.get("pkg"):
                out.append(cur)
            cur = {"pkg": m.group(1)}
        elif cur is not None and s.startswith("android.title="):
            cur["title"] = re.sub(r"^\w+ \((.*)\)$", r"\1", s.split("=", 1)[1])[:120]
        elif cur is not None and s.startswith("android.text="):
            cur["text"] = re.sub(r"^\w+ \((.*)\)$", r"\1", s.split("=", 1)[1])[:200]
    if cur.get("pkg"):
        out.append(cur)
    out = [x for x in out if x.get("title") or x.get("text")]
    return {"ok": rc == 0, "count": len(out), "notifications": out[-int(limit):]}


def termux(cmd, timeout=60):
    """A command in Termux over ssh (Termux:API commands live there). Raises the phone's Termux up first when ssh is down."""
    try:
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "phone", cmd], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        if cmd.startswith("termux-") and not cmd.startswith("termux-api-start"):
            # the Termux:API service sleeps after an app update or a long idle: wake it (KeepAliveService) and try once more
            try:
                subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "phone", "termux-api-start"], capture_output=True, timeout=30, creationflags=NO_WINDOW)
                r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "phone", cmd], capture_output=True, text=True, encoding="utf-8", errors="replace",
                                   timeout=timeout, creationflags=NO_WINDOW)
                return r.returncode, (r.stdout or "") + (r.stderr or "")
            except subprocess.TimeoutExpired:
                pass
        return 124, "timeout: the command on the phone did not answer"
    if r.returncode == 255:
        termux_up()
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "phone", cmd], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, creationflags=NO_WINDOW)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def extra(what, arg=""):
    """vibrate [ms] | speak <text> | photo [front|back] | battery | install <apk path on this PC> | location."""
    w = (what or "").lower()
    if w == "vibrate":
        rc, o = termux(f"termux-vibrate -d {int(arg or 300)} -f")
        return {"ok": rc == 0, "out": o[-100:]}
    if w == "speak":
        rc, o = termux("termux-tts-speak -l he " + json.dumps(arg, ensure_ascii=False))
        return {"ok": rc == 0, "out": o[-100:]}
    if w == "photo":
        cam = "1" if arg == "front" else "0"
        name = time.strftime("bridge-photo-%Y%m%d-%H%M%S.jpg")
        rc, o = termux(f"termux-camera-photo -c {cam} ~/{name}", timeout=60)
        dest = os.path.join(ROOT, "scratch", name)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        r = subprocess.run(["scp", "-q", f"phone:{name}", dest], capture_output=True, timeout=60, creationflags=NO_WINDOW)
        return {"ok": rc == 0 and r.returncode == 0, "file": dest if r.returncode == 0 else "", "out": o[-100:]}
    if w == "battery":
        rc, o = termux("termux-battery-status")
        try:
            return {"ok": True, **json.loads(o)}
        except ValueError:
            return {"ok": False, "out": o[-150:]}
    if w == "location":
        rc, o = termux("termux-location -p network -r once", timeout=30)
        try:
            return {"ok": True, "source": "termux-api", **json.loads(o)}
        except ValueError:
            pass
        # fallback: the system's last known fix (fresh GPS needs the sky; this is what Android itself holds)
        rc2, o2 = adb("shell", "dumpsys location | grep -m1 'last location=Location.fused'", timeout=40)
        m = re.search(r"Location\[fused ([\d.]+),([\d.]+) hAcc=([\d.]+)", o2 or "")
        if m:
            return {"ok": True, "source": "system last known fix (age unknown)", "latitude": float(m.group(1)), "longitude": float(m.group(2)), "accuracy_m": float(m.group(3))}
        return {"ok": False, "out": (o or o2)[-150:]}
    if w == "install":
        if not (arg and os.path.exists(arg) and arg.lower().endswith(".apk")):
            return {"ok": False, "error": "arg must be the path of an .apk on this PC"}
        rc, o = adb("install", "-r", arg, timeout=300)
        return {"ok": rc == 0 and "Success" in o, "out": o[-150:]}
    return {"ok": False, "error": "vibrate|speak|photo|battery|location|install"}


def lan_serial():
    """The phone's address on the home network (adb over Wi-Fi), far faster than Tailscale for big transfers; "" when it is not reachable from here."""
    rc, o = adb("shell", "ip -4 addr show wlan0 | grep -o 'inet [0-9.]*' | cut -d' ' -f2", timeout=20)
    ip = (o or "").strip().splitlines()[-1].strip() if o and o.strip() else ""
    if not re.fullmatch(r"\d+\.\d+\.\d+\.\d+", ip):
        return ""
    serial = f"{ip}:5555"
    r = subprocess.run([phone_sync.adb_exe(), "connect", serial], capture_output=True, timeout=15, creationflags=NO_WINDOW)
    return serial if b"connected" in r.stdout else ""


def channels():
    """What every channel is: answers now or not."""
    out = {}
    rc, o = adb("shell", "echo ok", timeout=15)
    out["adb_tailscale"] = {"serial": DEVICE, "up": rc == 0 and "ok" in o}
    rc, devs = adb("devices", serial="")
    usb = [l.split()[0] for l in devs.splitlines()[1:] if l.strip().endswith("device") and ":" not in l.split()[0]]
    out["adb_usb"] = {"serials": usb, "up": bool(usb)}
    k = _helper("adb_keeper.py", "status", timeout=90)
    out["adb_wireless_debugging"] = {"state": k.get("state") or k.get("raw", "")[:60], "port": k.get("port")}
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "phone", "echo ok"], capture_output=True, timeout=30, creationflags=NO_WINDOW)
    out["termux_ssh"] = {"host": "phone (100.115.100.33:8022)", "up": b"ok" in (r.stdout or b"")}
    n = _helper("phone_net.py", "status", timeout=60)
    out["ntfy_listener"] = {"detail": n}
    return out


def status():
    return {"channels": channels(), "screen": screen()}


def ensure():
    """Brings what is down back up, in order of cost, then wakes and unlocks. Returns what was done."""
    done = []
    rc, o = adb("shell", "echo ok", timeout=15)
    if not (rc == 0 and "ok" in o):
        r = _helper("adb_keeper.py", "heal", timeout=400)
        done.append({"adb_keeper.heal": r.get("state")})
        rc, o = adb("shell", "echo ok", timeout=15)
    if not (rc == 0 and "ok" in o):
        r = _helper("phone_net.py", "up", "--wait", "60", timeout=150)  # Tailscale on the phone, over ntfy
        done.append({"phone_net.up": r})
        _helper("adb_keeper.py", "heal", timeout=400)
        rc, o = adb("shell", "echo ok", timeout=15)
    if not (rc == 0 and "ok" in o):
        return {"ok": False, "done": done, "problem": "adb does not answer after heal and Tailscale-up: phone off, or adb authorisation lost", "adb": o[:100]}
    u = unlock()
    if u.get("ok"):
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "phone", "echo ok"], capture_output=True, timeout=30, creationflags=NO_WINDOW)
        if b"ok" not in (r.stdout or b""):
            done.append({"termux_up": termux_up()})  # sshd + ntfy listener were down: start them in Termux
    return {"ok": bool(u.get("ok")), "done": done, "screen": {k: u.get(k) for k in ("awake", "locked", "focus")}, "step": u.get("step", "")}


if __name__ == "__main__":
    cmd = (sys.argv[1] if len(sys.argv) > 1 else "status")
    fn = {"status": status, "ensure": ensure, "wake": wake, "unlock": unlock, "channels": lambda: json.load(open(SPEC, encoding="utf-8")), "calibrate": calibrate, "shizuku": shizuku, "termux": termux_up,
          "tap": lambda: tap_text(sys.argv[2]), "nav": lambda: nav(*(sys.argv[2:4])), "notifications": notifications, "extra": lambda: extra(*(sys.argv[2:4]))}.get(cmd)
    if not fn:
        print(__doc__)
        sys.exit(2)
    print(json.dumps(fn(), ensure_ascii=False))
