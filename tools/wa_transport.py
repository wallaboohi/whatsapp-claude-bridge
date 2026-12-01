"""הקראה דרך ווצאפ (יקיר 30.11): ההקראה נשלחת כהודעה קולית לקבוצת "גשר ויוי", ו-ntfy מעיר את הטלפון בפקודה "playwa <גודל> <מזהה>".
הסקריפט בטלפון (tools/phone/play-wa.sh) מוצא בתיקיית ההודעות הקוליות רק את הקובץ שהוכרז, משמיע ועונה "played <מזהה>".
בלי ADB ובלי Tailscale: הכל דרך האינטרנט. מצב מסירה "wa" ב-agent/narration.json ("player": {"mode": "wa"}).
    python tools/wa_transport.py <קובץ ogg>     שולח ובודק מקצה לקצה"""
import json
import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
GROUP = "120363412177199876@g.us"  # גשר ויוי
ACK_WAIT_S = 75


NARR = ROOT + "/agent/narration.json"
SPEED_STATE = ROOT + "/agent/wa_speed_state.json"
SPEED_MIN, SPEED_MAX, SPEED_STEP = 0.8, 1.8, 0.15


def speed():
    try:
        return float(json.load(open(NARR, encoding="utf-8")).get("speech_speed", 1.0))
    except (OSError, ValueError):
        return 1.0


def apply_speed_requests():
    """כפתורי ההתראה בטלפון (מהר/לאט) מפרסמים "speed up|down" בערוץ האישורים; כאן הם נספרים פעם אחת ומעדכנים את מהירות הדיבור להקראות הבאות."""
    import phone_net as pn
    try:
        st = json.load(open(SPEED_STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    since = st.get("since") or int(time.time()) - 600
    now = int(time.time())
    delta, reset = 0, False
    for a in pn._acks(since):
        if a == "speed up":
            delta += 1
        elif a == "speed down":
            delta -= 1
        elif a == "speed reset":  # כפתור "מהירות רגילה": מבטל את מה שלפניו ומחזיר ל-1.0
            delta, reset = 0, True
    sp = speed()
    if delta or reset:
        sp = 1.0 if reset and not delta else round(min(SPEED_MAX, max(SPEED_MIN, (1.0 if reset else sp) + delta * SPEED_STEP)), 2)
        try:
            cfg = json.load(open(NARR, encoding="utf-8"))
        except (OSError, ValueError):
            cfg = {}
        cfg["speech_speed"] = sp
        json.dump(cfg, open(NARR, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    st["since"] = now + 1
    json.dump(st, open(SPEED_STATE, "w", encoding="utf-8"))
    return sp


def stretch(src, dst, sp):
    """מאיץ/מאט את הדיבור בלי לשנות גובה צליל (atempo), ogg/opus. מחזיר dst."""
    import av
    import numpy as np
    import tts_server as ts
    a = ts._pcm(src)
    g = av.filter.Graph()
    buf = g.add_abuffer(format="s16", sample_rate=48000, layout="mono", time_base="1/48000")
    at = g.add("atempo", str(sp))
    sink = g.add("abuffersink")
    buf.link_to(at)
    at.link_to(sink)
    g.configure()
    out = av.open(dst, "w", format="ogg")
    st = out.add_stream("libopus", rate=48000)
    st.layout = "mono"
    rs = av.AudioResampler(format="s16", layout="mono", rate=48000)
    pts = [0]

    def drain():
        while True:
            try:
                fr = sink.pull()
            except (av.error.BlockingIOError, av.error.EOFError):
                return
            for r in rs.resample(fr):
                r.pts = pts[0]
                pts[0] += r.samples
                for pkt in st.encode(r):
                    out.mux(pkt)

    n = 0
    for k in range(0, len(a), 4800):
        blk = a[k:k + 4800]
        fr = av.AudioFrame.from_ndarray(blk.reshape(1, -1), format="s16", layout="mono")
        fr.sample_rate = 48000
        fr.pts = n
        fr.time_base = __import__("fractions").Fraction(1, 48000)
        n += len(blk)
        buf.push(fr)
        drain()
    buf.push(None)
    drain()
    for pkt in st.encode(None):
        out.mux(pkt)
    out.close()
    return dst


def send_voice(path):
    tok = open(ROOT + "/whatsapp-bridge/store/api_token", encoding="utf-8").read().strip()
    body = json.dumps({"recipient": GROUP, "media_path": os.path.abspath(path)}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/send", data=body, headers={"Content-Type": "application/json", "Authorization": "Bearer " + tok})
    r = json.loads(urllib.request.urlopen(req, timeout=120).read().decode() or "{}")
    return bool(r.get("success", True)), r


def _play_direct(pn, size, iid, sp):
    """Start play-wa.sh on the phone over ssh and read the result from the phone's own log. None = ssh unavailable (use ntfy)."""
    rc, _ = pn.ssh_run(f"nohup sh ~/bin/play-wa.sh {int(size)} {iid} {sp} > /dev/null 2>&1 &", 25)
    if rc != 0:
        return None
    end = time.time() + ACK_WAIT_S + size / 5000.0  # download wait + playing time (opus ~8 KB/s)
    while time.time() < end:
        time.sleep(3)
        rc, out = pn.ssh_run(f"grep -E 'playwa (played|nofile) {iid}' ~/bridge-phone.log | tail -n 1", 15)
        if rc == 0 and out.strip():
            return "played" in out, out.strip()[-80:]
    return False, "no answer from the phone (ssh)"


def deliver(path, iid):
    """שולח לקבוצה, מעיר את הטלפון וממתין לאישור השמעה. מחזיר (הצלחה, סיבה)."""
    import phone_net as pn
    try:  # יקיר 1.12: לא מקריאים באמצע שיחה (בדיקה ב-ADB; אם הטלפון לא נגיש ב-ADB ממשיכים כרגיל)
        import phone_access
        if phone_access.in_call():
            return False, "הטלפון בשיחה: ההקראה נדחתה"
    except Exception:  # noqa: BLE001
        pass
    sp = apply_speed_requests()
    tmp = None
    if abs(sp - 1.0) > 0.01:
        try:
            tmp = stretch(path, path + f".x{int(sp * 100)}.ogg", sp)
            path = tmp
        except Exception as e:  # noqa: BLE001
            print("speed stretch failed:", str(e)[:100], flush=True)
            sp = 1.0
    try:
        ok, r = send_voice(path)
        if not ok:
            return False, "שליחה לקבוצה נכשלה: " + str(r)[:120]
        size = os.path.getsize(path)
    finally:
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass
    direct = _play_direct(pn, size, iid, sp)  # owner 01.12: the file is already on the phone - start it over ssh at once, ntfy only as a fallback
    if direct is not None:
        return direct
    at = pn._post(f"playwa {size} {iid} {sp}")
    end = time.time() + ACK_WAIT_S
    while time.time() < end:
        time.sleep(2)
        for a in pn._acks(at):
            if a.startswith(f"stopped {iid}"):  # יקיר עצר בטלפון: נחשב טופל, בלי חזרה להשמעה ב-ADB
                return True, a
            if a.endswith(iid) or f" {iid} " in a + " " or a.startswith((f"played {iid}", f"nofile {iid}")):
                return a.startswith("played"), a
    return False, "אין אישור מהטלפון"


def stop():
    """עוצר את כל ההקראות בטלפון (השמעה ותור)."""
    import phone_net as pn
    rc, _ = pn.ssh_run("sh ~/bin/stopwa.sh", 20)  # direct first (owner 01.12)
    if rc != 0:
        pn._post("stopwa")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["stop"]:
        stop()
        sys.exit(0)
    p = sys.argv[1]
    t0 = time.time()
    print(deliver(p, "t" + str(int(t0))), round(time.time() - t0, 1), "s")
