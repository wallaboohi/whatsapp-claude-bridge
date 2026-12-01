"""מעקב יציבות ערוצי הטלפון (יקיר 1.12.2026): כל 5 דקות בודק ומתעד בקובץ אחד:
  - ssh דרך Portwarp (phone-pw): הצליח/נכשל והשהיה
  - tailscale ping לטלפון: הצליח/נכשל והשהיה
  - אירועי המנהרה החדשים שהטלפון שולח ל-ntfy (webhook של pwrp, נושא <topic>-pw)
יומן: agent/portwarp_monitor.jsonl (שורה לכל בדיקה). סיכום: python tools/portwarp_monitor.py summary [שעות]
אין שליחה לאף אחד; רק יומן מקומי. אם 3 בדיקות רצופות של Portwarp נכשלו, נרשמת שורת alert (ולא יותר מפעם בשעה).
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
LOG = ROOT + "/agent/portwarp_monitor.jsonl"
STATE = ROOT + "/agent/portwarp_monitor_state.json"
TOPIC_FILE = ROOT + "/secrets/phone_ntfy.topic"
TS_IP = "100.115.100.33"
NOWIN = 0x08000000


def _run(args, timeout):
    t0 = time.time()
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, creationflags=NOWIN)
        return r.returncode, (r.stdout or "") + (r.stderr or ""), round(time.time() - t0, 2)
    except Exception as e:  # noqa: BLE001
        return -1, str(e)[:80], round(time.time() - t0, 2)


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


PATHS_FILE = ROOT + "/agent/portwarp_paths.json"
# Each Portwarp path: the public host:port of the tunnel, and the ssh alias that goes through it. The laptop's (work account) tunnel is added
# when it exists: write {"laptop": {"host": "...", "port": N, "ssh": "lap-pw", "ts_ip": "100.121.35.22"}} in agent/portwarp_paths.json.
# 1.12 evening: the old phone tunnel (fkqeimpu) was deleted; the app now reaches the bridge through the desktop's tunnel (kind "http": any HTTP answer, even
# 403, means the whole chain internet -> Portwarp -> desktop forwarder -> app server is alive). ts_ip = the phone's tailnet address (is the phone itself up).
DEFAULT_PATHS = {"app_desktop": {"host": "jqkuzxrn.free.tryportwarp.cc", "port": 10017, "kind": "http", "ts_ip": TS_IP}}


def paths():
    p = dict(DEFAULT_PATHS)
    try:
        for k, v in json.load(open(PATHS_FILE, encoding="utf-8")).items():
            if v.get("host") and v.get("port"):
                p[k] = v
    except (OSError, ValueError):
        pass
    return p


def tcp_ok(host, port, timeout=4):
    import socket
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def probe(name, cfg):
    """Three layers for one path. cause: '' (works) | 'edge' (Portwarp's address does not answer: the PC's internet or Portwarp) |
    'endpoint' (the edge answers but ssh does not: the device behind the tunnel, i.e. its daemon / Termux / sshd) ."""
    r = {"edge": tcp_ok(cfg["host"], cfg["port"])}
    if cfg.get("kind") == "http":
        t0 = time.time()
        try:
            urllib.request.urlopen(f"http://{cfg['host']}:{cfg['port']}/api/ping", timeout=12)
            ok = True
        except urllib.error.HTTPError:
            ok = True  # the app server answered (403 without the token)
        except Exception:  # noqa: BLE001
            ok = False
        r["ssh"], r["ssh_s"] = ok, round(time.time() - t0, 2)
    else:
        rc, out, dt = _run(["ssh", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", cfg["ssh"], "echo ok"], 30)
        r["ssh"] = rc == 0 and "ok" in out
        r["ssh_s"] = dt
    if cfg.get("ts_ip"):
        rc, out, _ = _run(["tailscale", "ping", "-c", "1", "--timeout", "4s", cfg["ts_ip"]], 15)
        r["ts"] = "pong" in out
    r["cause"] = "" if r["ssh"] else ("edge" if not r["edge"] else "endpoint")
    return r


def check():
    st = _state()
    rec = {"t": time.strftime("%F %T")}
    rec["paths"] = {n: probe(n, c) for n, c in paths().items()}
    ph = rec["paths"].get("app_desktop") or next(iter(rec["paths"].values()))
    rec["pw_ok"], rec["pw_s"], rec["ts_ok"] = ph["ssh"], ph["ssh_s"], bool(ph.get("ts"))  # the old keys stay for the summary and history
    # webhook events (the phone's pwrp reports reconnects) since the previous check
    try:
        topic = open(TOPIC_FILE, encoding="utf-8").read().strip()
        raw = urllib.request.urlopen(f"https://ntfy.sh/{topic}-pw/json?poll=1&since=10m", timeout=15).read().decode().splitlines()
        evs, seen = [], st.get("seen", [])
        for ln in raw:
            j = json.loads(ln)
            if j.get("event") == "message" and j.get("id") not in seen:
                try:
                    body = json.loads(j.get("message", "{}"))
                except ValueError:
                    body = {}
                if body.get("event") and "test" not in str(body.get("tunnel", "")).lower():
                    evs.append(body.get("event"))
                seen.append(j.get("id"))
        rec["pw_events"] = evs
        st["seen"] = seen[-200:]
    except Exception as e:  # noqa: BLE001
        rec["pw_events_err"] = str(e)[:60]
    st["fails"] = 0 if rec["pw_ok"] else st.get("fails", 0) + 1
    if st["fails"] >= 3 and time.time() - st.get("alert_t", 0) > 3600:
        rec["alert"] = "Portwarp לא עונה 3 בדיקות ברצף: " + ph["cause"]
        st["alert_t"] = time.time()
    json.dump(st, open(STATE, "w", encoding="utf-8"))
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def attribution(hours=24):
    """Who is at fault, per path: ok / edge failures / endpoint failures, and whether both Portwarp paths fell together (= the PC's internet)."""
    cut = time.time() - hours * 3600
    rows = [json.loads(x) for x in open(LOG, encoding="utf-8")]
    rows = [r for r in rows if time.mktime(time.strptime(r["t"], "%Y-%m-%d %H:%M:%S")) >= cut and r.get("paths")]
    out = {}
    for n in {k for r in rows for k in r["paths"]}:
        pr = [r["paths"][n] for r in rows if n in r["paths"]]
        out[n] = {"checks": len(pr), "ok": sum(1 for x in pr if x["ssh"]), "edge_fail": sum(1 for x in pr if x["cause"] == "edge"),
                  "endpoint_fail": sum(1 for x in pr if x["cause"] == "endpoint"), "tailscale_ok": sum(1 for x in pr if x.get("ts"))}
    both = sum(1 for r in rows if len(r["paths"]) > 1 and all(p["cause"] == "edge" for p in r["paths"].values()))
    return {"paths": out, "both_edge_down_together": both, "rows": len(rows)}


def summary(hours=24):
    cut = time.time() - hours * 3600
    rows = []
    for ln in open(LOG, encoding="utf-8"):
        r = json.loads(ln)
        if time.mktime(time.strptime(r["t"], "%Y-%m-%d %H:%M:%S")) >= cut:
            rows.append(r)
    n = len(rows)
    if not n:
        return "אין נתונים"
    pw = sum(1 for r in rows if r.get("pw_ok"))
    ts = sum(1 for r in rows if r.get("ts_ok"))
    ev = [e for r in rows for e in r.get("pw_events", [])]
    lat = sorted(r["pw_s"] for r in rows if r.get("pw_ok"))
    p50 = lat[len(lat) // 2] if lat else None
    try:
        a = attribution(hours)
        extra = " | ייחוס: " + "; ".join(f"{k}: תקין {v['ok']}/{v['checks']}, כשל כניסה {v['edge_fail']}, כשל במכשיר {v['endpoint_fail']}" for k, v in a["paths"].items())
        extra += f" | שתי המנהרות נפלו יחד (אינטרנט הנייח): {a['both_edge_down_together']}"
    except Exception:  # noqa: BLE001
        extra = ""
    return (f"{n} בדיקות ב-{hours} שעות | Portwarp עובד {pw}/{n} ({100 * pw // n}%), חציון שניות: {p50} | "
            f"Tailscale עובד {ts}/{n} ({100 * ts // n}%) | אירועי מנהרה: {len(ev)} {sorted(set(ev))}")


def report(hours=48):
    """סיכום מעקב שנשלח ליקיר בטלגרם ובקבוצת הלוג בווצאפ (מופעל במשימה מתוזמנת חד-פעמית)."""
    sys.path.insert(0, ROOT + "/tools")
    text = "📊 *סיכום מעקב יציבות הטלפון (Portwarp ו-Tailscale)*\n" + summary(hours)
    sent = []
    try:
        import telegram_channel as tc
        tc.send(text.replace("*", ""))
        sent.append("טלגרם")
    except Exception as e:  # noqa: BLE001
        sent.append("טלגרם נכשל: " + str(e)[:50])
    try:
        import phone_packs
        phone_packs.post(text)
        sent.append("ווצאפ")
    except Exception as e:  # noqa: BLE001
        sent.append("ווצאפ נכשל: " + str(e)[:50])
    return sent


if __name__ == "__main__":
    if sys.stdout:  # pythonw (משימה מתוזמנת ללא חלון): אין stdout
        sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:2] == ["report"]:
        res = report(int(sys.argv[2]) if len(sys.argv) > 2 else 48)
    elif sys.argv[1:2] == ["summary"]:
        res = summary(int(sys.argv[2]) if len(sys.argv) > 2 else 24)
    else:
        res = check()
    if sys.stdout:
        print(res)
