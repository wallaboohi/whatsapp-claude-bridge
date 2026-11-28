"""שרת הקראה עם שרשרת מנועים, בלי תלות במכסה של ספק אחד (יקיר 28.11: "תקים שרת להחלפת ספקים; הגשר שלי לא יהיה תלוי בגמיני"). הקראה בעברית לגשר, לגלגל 🛞
ולמריע הקולי בטלפון ("יקיר, יש לך X הודעות במייל...").

סדר המנועים (הראשון שמצליח):
  1. gemini   איכות מצוינת, אבל מכסה יומית חינמית נמוכה: מוגבל בתקרה יומית שלנו (config gemini_daily_cap, ברירת מחדל 30) ובחסימה מקומית אחרי 429.
  2. edge     קולות עצביים עבריים חינמיים בלי מפתח (he-IL-HilaNeural / he-IL-AvriNeural), אונליין, בלי מכסה מוכרת. config edge_voice_he.
  3. piper    מקומי לגמרי, בלי אינטרנט (חלש יותר, שטוח ומהיר; עם ניקוד של הגשר). רק אם הותקן (agent/models/piper-he).
מטמון: טקסט שחוזר (למשל "יש לך X הודעות") לא מוקרא שוב (Y:/YB-bridge-memory/tts-cache). מדד שימוש: agent/tts_usage.json.

    py -3 tools/tts_server.py            http://127.0.0.1:8804   POST /speak {"text","engine"?,"voice"?} -> audio/ogg (כותרת X-Engine)   GET /status
    python tools/tts_server.py say "<טקסט>" [engine]            שולח לשרת ושומר tts_out.ogg"""
import asyncio
import hashlib
import http.server
import json
import os
import sys
import threading
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
PORT = 8804
CACHE = "Y:/YB-bridge-memory/tts-cache"
USAGE = ROOT + "/agent/tts_usage.json"
CFG = ROOT + "/agent/config.json"
_lock = threading.Lock()


def cfg():
    try:
        return json.load(open(CFG, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def usage(engine=None, add=0):
    day = time.strftime("%Y-%m-%d")
    try:
        u = json.load(open(USAGE, encoding="utf-8"))
    except (OSError, ValueError):
        u = {}
    if u.get("day") != day:
        u = {"day": day}
    if add:
        u[engine] = u.get(engine, 0) + add
        json.dump(u, open(USAGE, "w", encoding="utf-8"))
    return u.get(engine, 0) if engine else u


def to_ogg(src, dst):
    import av
    inp, out = av.open(src), av.open(dst, "w", format="ogg")
    st = out.add_stream("libopus", rate=48000)
    st.layout = "mono"
    rs = av.AudioResampler(format="s16", layout="mono", rate=48000)
    for fr in inp.decode(audio=0):
        for r in rs.resample(fr):
            for pkt in st.encode(r):
                out.mux(pkt)
    for pkt in st.encode(None):
        out.mux(pkt)
    out.close()
    inp.close()


def eng_gemini(text, base, c):
    import tts_engines as te
    cap = int(c.get("gemini_daily_cap", 60))  # לכל המודלים יחד; לכל דגם מכסה משלו אצל גוגל והחסימה שלו ב-tts_engines
    if usage("gemini") >= cap:
        raise RuntimeError(f"gemini: daily cap {cap} of ours reached (keeps the free quota for the wheel)")
    p = te.gemini(text, base, c)
    usage("gemini", 1)
    return p


def eng_edge(text, base, c):
    import edge_tts
    v = c.get("edge_voice_he", "he-IL-HilaNeural")
    p = base + ".mp3"
    asyncio.run(edge_tts.Communicate(text, v, rate="+0%").save(p))
    usage("edge", 1)
    return p


def eng_piper(text, base, c):
    model = ROOT + "/agent/models/piper-he/he_IL-noa-medium.onnx"
    if not os.path.exists(model):
        raise RuntimeError("piper: model not installed")
    import wave
    from piper import PiperVoice
    if "_piper" not in globals():
        globals()["_piper"] = PiperVoice.load(model)  # נטען פעם אחת בשרת
    p = base + ".wav"
    with wave.open(p, "wb") as w:
        globals()["_piper"].synthesize_wav(text, w)
    usage("piper", 1)
    return p


ENGINES = {"gemini": eng_gemini, "edge": eng_edge, "piper": eng_piper}
ORDER = ["gemini", "edge", "piper"]


def speak(text, engine=None):
    """(נתיב ogg, שם המנוע שהצליח). מטמון לפי טקסט ומנוע מועדף; כשל מנוע עובר לבא אחריו."""
    c = cfg()
    text = (text or "").strip()
    if not text:
        raise ValueError("טקסט ריק")
    os.makedirs(CACHE, exist_ok=True)
    key = hashlib.sha1((text + "|" + (engine or "") + "|" + c.get("edge_voice_he", "") + c.get("gemini_tts_voice", "")).encode("utf-8")).hexdigest()[:20]
    cached = f"{CACHE}/{key}.ogg"
    if os.path.exists(cached):
        return cached, "cache"
    order = [engine] + [e for e in ORDER if e != engine] if engine in ENGINES else ORDER
    errs = []
    for name in order:
        base = f"{CACHE}/{key}.{name}"
        try:
            src = ENGINES[name](text, base, c)
            to_ogg(src, cached)
            for x in (src, ):
                try:
                    os.remove(x)
                except OSError:
                    pass
            return cached, name
        except Exception as e:  # noqa: BLE001
            errs.append(f"{name}: {str(e)[:90]}")
    raise RuntimeError("כל המנועים נכשלו: " + " | ".join(errs))


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, code=200, ctype="application/json; charset=utf-8", extra=None):
        b = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith("/status"):
            c = cfg()
            return self._send({"engines": ORDER, "usage_today": usage(), "gemini_cap": int(c.get("gemini_daily_cap", 30)), "edge_voice": c.get("edge_voice_he", "he-IL-HilaNeural"),
                               "gemini_blocked": os.path.exists(ROOT + "/agent/tts_gemini_block.json"), "piper_installed": os.path.exists(ROOT + "/agent/models/piper-he/he_IL-noa-medium.onnx")})
        return self._send({}, 404)

    def do_POST(self):
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8"))
            with _lock:
                path, eng = speak(d.get("text", ""), d.get("engine"))
            return self._send(open(path, "rb").read(), ctype="audio/ogg", extra={"X-Engine": eng})
        except Exception as e:  # noqa: BLE001
            return self._send({"error": str(e)}, 500)


def say(text, engine=None, out="tts_out.ogg"):
    """לקוח: שולח לשרת (מפעיל אותו אם לא רץ) ושומר את הקובץ."""
    import subprocess
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/status", timeout=1.5)
    except Exception:  # noqa: BLE001
        venv = ROOT + "/agent/.venv/Scripts/python.exe"
        subprocess.Popen([venv if os.path.exists(venv) else sys.executable, "-X", "utf8", ROOT + "/tools/tts_server.py"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
        for _ in range(30):
            time.sleep(0.5)
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{PORT}/status", timeout=1.5)
                break
            except Exception:  # noqa: BLE001
                pass
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/speak", json.dumps({"text": text, "engine": engine}).encode("utf-8"), {"Content-Type": "application/json"})
    r = urllib.request.urlopen(req, timeout=120)
    open(out, "wb").write(r.read())
    return r.headers.get("X-Engine")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if a and a[0] == "say":
        print("מנוע:", say(a[1], a[2] if len(a) > 2 else None))
    else:
        http.server.ThreadingHTTPServer.allow_reuse_address = False
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H)
        print("tts server on", PORT, flush=True)
        srv.serve_forever()
