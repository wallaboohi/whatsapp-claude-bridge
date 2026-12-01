"""Receiving station for the phone, on the bridge side (owner 1.12.2026): the app "בוח בוט" is the station of the Portwarp tunnel.

Two directions, both over the app's own connection (the app calls out, so no Termux / ssh / Tailscale / ADB is needed for the channel itself):
  bridge -> phone : a queue of whitelisted commands. The app long-polls /api/phone/poll, runs each one on the phone (start Termux services, report
                    status) and answers on /api/phone/result.   enqueue:  python tools/phone_station.py enqueue heal
  phone -> bridge : /api/bridge {action}: only the fixed actions in BRIDGE_ACTIONS (start the reverse tunnel task, the tunnel forwarder, revive the
                    phone over local ADB, run the status check). No text from the phone ever reaches a shell.
The queue lives in the server's memory (a restart loses pending commands, by design: nothing here is worth replaying).
"""
import os
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
NOWIN = 0x08000000 if os.name == "nt" else 0

PHONE_ACTIONS = {
    "heal": "start Termux, sshd, the tunnel daemon and the listener (start-listener.sh)",
    "status": "report local sshd / VPN / battery",
}
PY = sys.executable if not sys.executable.lower().endswith("pythonw.exe") else sys.executable[:-5] + ".exe"
BRIDGE_ACTIONS = {
    "phone_tunnel": ["powershell", "-NoProfile", "-Command", "Start-ScheduledTask -TaskName 'YB phone tunnel'"],
    "tunnel_forward": ["powershell", "-NoProfile", "-Command", "Start-ScheduledTask -TaskName 'YB app tunnel forward'"],
    "phone_revive": [PY, "-X", "utf8", ROOT + "/tools/phone_adb_revive.py"],
    "app_status": [PY, "-X", "utf8", ROOT + "/tools/app_status.py"],
}

_cv = threading.Condition()
_queue = []  # {"id", "action", "t", "state": pending|sent|done, "ok", "detail"}
_seq = [0]
_seen = [0.0]  # last poll
_recent = []


def enqueue(action):
    if action not in PHONE_ACTIONS:
        raise ValueError("unknown phone action")
    with _cv:
        _seq[0] += 1
        item = {"id": _seq[0], "action": action, "t": time.time(), "state": "pending"}
        _queue.append(item)
        del _queue[:-50]
        _cv.notify_all()
        return item["id"]


def poll(wait=25):
    """Pending commands for the phone (marks them sent). Waits up to `wait` seconds for the first one; each call counts as the phone being alive."""
    end = time.time() + max(0, min(wait, 30))
    with _cv:
        _seen[0] = time.time()
        while True:
            cmds = [c for c in _queue if c["state"] == "pending"]
            if cmds or time.time() >= end:
                for c in cmds:
                    c["state"] = "sent"
                _seen[0] = time.time()
                return [{"id": c["id"], "action": c["action"]} for c in cmds]
            _cv.wait(timeout=max(0.1, end - time.time()))


def result(cid, ok, detail):
    with _cv:
        for c in _queue:
            if c["id"] == cid:
                c.update(state="done", ok=bool(ok), detail=str(detail)[:400])
                _recent.append({"id": cid, "action": c["action"], "ok": bool(ok), "detail": c["detail"], "t": time.strftime("%F %T")})
                del _recent[:-20]
                return True
    return False


def station():
    with _cv:
        age = time.time() - _seen[0] if _seen[0] else None
        return {"alive": age is not None and age < 70, "last_seen_s": None if age is None else round(age),
                "pending": sum(1 for c in _queue if c["state"] != "done"), "recent": list(_recent)}


def run_bridge(action):
    cmd = BRIDGE_ACTIONS.get(action)
    if not cmd:
        raise ValueError("unknown bridge action")
    try:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=90, creationflags=NOWIN)
        return {"ok": r.returncode == 0, "detail": ((r.stdout or "") + (r.stderr or "")).strip()[-500:]}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": str(e)[:200]}


if __name__ == "__main__":
    import json
    import urllib.request
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "enqueue":
        tok = open(ROOT + "/secrets/app_server.token", encoding="utf-8").read().strip()
        rq = urllib.request.Request("http://127.0.0.1:8807/api/phone/enqueue", data=json.dumps({"action": a[1]}).encode(),
                                    headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
        print(urllib.request.urlopen(rq, timeout=15).read().decode())
    elif a == ["station"]:
        tok = open(ROOT + "/secrets/app_server.token", encoding="utf-8").read().strip()
        rq = urllib.request.Request("http://127.0.0.1:8807/api/phone/station", headers={"Authorization": "Bearer " + tok})
        print(urllib.request.urlopen(rq, timeout=15).read().decode())
    else:
        print(__doc__)
