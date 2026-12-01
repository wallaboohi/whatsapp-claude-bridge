"""Phone network on demand (owner 18.11 23:16 / 23:58): the bridge turns the phone's Tailscale on when it needs the phone,
over ntfy (plain internet push, works while Tailscale is off). Simple and reliable on purpose: one private ntfy topic, a
listener in Termux on the phone (~/bin/bridge-phone.sh, started by Termux:Boot) that broadcasts Tailscale's own
CONNECT_VPN / DISCONNECT_VPN intents, and an answer on "<topic>-ack".

    uv run -q --no-project python -I -X utf8 tools/phone_net.py status        # Tailscale reachable? listener answers?
    uv run -q --no-project python -I -X utf8 tools/phone_net.py up [--wait 60] # Tailscale on, wait until the phone answers
    uv run -q --no-project python -I -X utf8 tools/phone_net.py down          # Tailscale off (only on the owner's request)
    uv run -q --no-project python -I -X utf8 tools/phone_net.py ping          # the listener answers over ntfy (no Tailscale)
    uv run -q --no-project python -I -X utf8 tools/phone_net.py idle <min>    # phone turns Tailscale off after <min> idle (0 = never)

The topic is a secret: secrets/phone_ntfy.topic (copied to every PC, not in git). Prints JSON.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOPIC_FILE = os.path.join(ROOT, "secrets", "phone_ntfy.topic")
SERVER = "https://ntfy.sh"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
PHONE = "poco-yakir"


def topic():
    try:
        return open(TOPIC_FILE, encoding="utf-8").read().strip()
    except OSError:
        return ""


BUDGET_FILE = os.path.join(ROOT, "agent", "ntfy_budget.json")
DAILY_BUDGET = 180  # ntfy.sh free plan: ~250 messages a day per sender; on 01.12 the quota ran out at ~08:36 and every ntfy command (narration, Tailscale on) died with HTTP 429


def _budget(kind="post", every_s=0):
    """Counts the messages sent today (one file); True = allowed. kind != 'post' with every_s: that kind at most once per every_s seconds."""
    day = time.strftime("%Y-%m-%d")
    try:
        st = json.load(open(BUDGET_FILE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != day:
        st = {"day": day, "n": 0, "last": st.get("last", {})}
    last = st.setdefault("last", {})
    if every_s and time.time() - last.get(kind, 0) < every_s:
        return False
    if st["n"] >= DAILY_BUDGET:
        return False
    st["n"] += 1
    if every_s:
        last[kind] = time.time()
    try:
        json.dump(st, open(BUDGET_FILE, "w", encoding="utf-8"))
    except OSError:
        pass
    return True


def _post(msg, suffix=""):
    t = topic()
    if not t:
        raise RuntimeError("no topic: secrets/phone_ntfy.topic is missing")
    if not _budget():
        raise RuntimeError("ntfy daily budget used up (%d messages); direct ssh paths keep working" % DAILY_BUDGET)
    req = urllib.request.Request(f"{SERVER}/{t}{suffix}", data=msg.encode(), method="POST")
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode() or "{}").get("time") or int(time.time())


def _acks(since):
    """Answers of the listener posted at or after the unix time `since`."""
    t = topic()
    try:
        with urllib.request.urlopen(f"{SERVER}/{t}-ack/json?poll=1&since={int(since) - 1}", timeout=15) as r:
            out = []
            for line in r.read().decode().splitlines():
                try:
                    m = json.loads(line)
                except ValueError:
                    continue
                if m.get("event") == "message":
                    out.append(m.get("message") or "")
            return out
    except OSError:
        return []


def _budget_renew():
    """True once per 30 minutes (and counts it as a message only when it is let through)."""
    try:
        st = json.load(open(BUDGET_FILE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    return time.time() - (st.get("last") or {}).get("renew", 0) >= 1800 and _mark_renew()


def _mark_renew():
    try:
        st = json.load(open(BUDGET_FILE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    st.setdefault("last", {})["renew"] = time.time()
    try:
        json.dump(st, open(BUDGET_FILE, "w", encoding="utf-8"))
    except OSError:
        pass
    return True


GIT_SSH = r"C:\Program Files\Git\usr\bin\ssh.exe"
FWD_PORT = 18022
PHONE_KEY = os.path.join(os.path.expanduser("~"), ".ssh", "boohdash_POCO-Yakir")
_fwd = {"at": 0.0, "ok": False}


def _adb_forward():
    """adb forward tcp:18022 -> the phone's Termux sshd (8022), over the home Wi-Fi or Tailscale. Cached 60 s. Owner 01.12: Windows' ssh.exe started to
    hang on this PC at ~17:30 (even `ssh -G`), and the relay (Portwarp) was dead - this path needs neither."""
    if time.time() - _fwd["at"] < 60:
        return _fwd["ok"]
    _fwd["at"], _fwd["ok"] = time.time(), False
    try:
        import phone_sync
        exe = phone_sync.adb_exe()
        try:
            lan = open(os.path.join(ROOT, "tools", "phone", "lan_serial.txt"), encoding="utf-8").read().strip()
        except OSError:
            lan = "192.168.0.176:5555"
        for dev in (lan, "100.115.100.33:5555"):
            r = subprocess.run([exe, "-s", dev, "forward", f"tcp:{FWD_PORT}", "tcp:8022"], capture_output=True, timeout=15, creationflags=NO_WINDOW)
            if r.returncode == 0:
                _fwd["ok"] = True
                break
    except Exception:  # noqa: BLE001
        pass
    return _fwd["ok"]


def ssh_argv(connect_timeout, *rest, stdin=False):
    """The command line that runs `rest` in Termux on the phone: Git's ssh through the adb forward when it works, else the old `ssh phone` (relay)."""
    if os.name == "nt" and os.path.exists(GIT_SSH) and _adb_forward():
        return [GIT_SSH, *([] if stdin else ["-n"]), "-o", "BatchMode=yes", "-o", f"ConnectTimeout={int(connect_timeout)}", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
                "-o", "LogLevel=ERROR", "-i", PHONE_KEY.replace(os.sep, "/"), "-p", str(FWD_PORT), "u0_a198@127.0.0.1", *rest]
    return ["ssh", "-o", "BatchMode=yes", "-o", f"ConnectTimeout={int(connect_timeout)}", "phone", *rest]


def ssh_run(cmd, timeout=20):
    """A command in Termux on the phone over ssh - no ntfy, no quota. (rc, stdout); rc -1 = ssh did not work."""
    try:
        r = subprocess.run(ssh_argv(8, cmd), capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
        return r.returncode, (r.stdout or b"").decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired):
        return -1, ""


def ts_reachable(timeout_s=5):
    """The phone answers on Tailscale (tailscale ping works even when every TCP port is closed)."""
    try:
        r = subprocess.run(["tailscale", "ping", "--c", "1", "--timeout", f"{timeout_s}s", PHONE], capture_output=True,
                           timeout=timeout_s + 15, creationflags=NO_WINDOW)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def send(cmd, wait_ack=20):
    """Posts a command and waits for the listener's answer; returns the answer text or ''."""
    at = _post(cmd)
    end = time.time() + wait_ack
    while time.time() < end:
        time.sleep(2)
        for a in _acks(at):
            if a.split()[0].startswith(cmd.split()[0][:2]) or (cmd == "ping" and a.startswith("pong")):
                return a
    return ""


def up(wait=60):
    """Tailscale on (unless it already answers), then wait until the phone answers on Tailscale."""
    if ts_reachable(3):
        try:
            if _budget_renew():
                _post("up")  # renew the idle timer on the phone; no wait (owner 01.12: at most every 30 min - it was burning the daily quota)
        except Exception:
            pass
        return {"state": "ok", "action": "already_up"}
    ack = send("up", 20)
    end = time.time() + wait
    reup_at = time.time() + 20
    reupped = False
    while time.time() < end:
        if ts_reachable(4):
            return {"state": "ok", "action": "reconnected" if reupped else "turned_on", "ack": ack}
        if not reupped and time.time() > reup_at:  # owner 30.11: red triangle in Tailscale clears only after off and on, so do exactly that
            reupped = True
            ack = send("reup", 20) or ack
        time.sleep(3)
    return {"state": "no_answer", "ack": ack or "", "hint": "listener answered but Tailscale did not come up" if ack
            else "the phone's listener did not answer (phone off / no internet / Termux killed)"}


def main(a):
    cmd = a[0] if a else "status"
    if cmd == "status":
        out = {"tailscale": ts_reachable(4), "topic": bool(topic())}
        out["listener"] = bool(send("ping", 15)) if out["topic"] else False
    elif cmd == "up":
        w = int(a[a.index("--wait") + 1]) if "--wait" in a else 60
        out = up(w)
    elif cmd == "down":
        out = {"state": "ok" if send("down", 20) else "no_answer"}
    elif cmd == "ping":
        out = {"answer": send("ping", 20)}
    elif cmd == "idle" and len(a) > 1 and a[1].isdigit():
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "phone", f"echo {int(a[1])} > ~/.bridge_idle_min"],
                           capture_output=True, timeout=40, creationflags=NO_WINDOW)
        out = {"state": "ok" if r.returncode == 0 else "failed", "idle_min": int(a[1])}
    else:
        print(__doc__)
        return 2
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
