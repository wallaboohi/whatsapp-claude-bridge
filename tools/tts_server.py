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
import re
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


def _pcm(src):
    """קובץ שמע ← מערך s16 מונו 48k, בלי שקט בתחילה ובסוף (יקיר 29.11: שקט בהתחלת ההקלטה)."""
    import av
    import numpy as np
    inp = av.open(src)
    rs = av.AudioResampler(format="s16", layout="mono", rate=48000)
    parts = []
    try:
        for fr in inp.decode(audio=0):
            for r in rs.resample(fr):
                parts.append(r.to_ndarray().reshape(-1))
        for r in rs.resample(None) or []:
            parts.append(r.to_ndarray().reshape(-1))
    finally:
        inp.close()
    a = np.concatenate(parts) if parts else np.zeros(0, dtype=np.int16)
    loud = np.nonzero(np.abs(a.astype(np.int32)) > 400)[0]
    if not len(loud):
        return a[:0]
    return a[max(0, loud[0] - 2400):loud[-1] + 4800]  # נשאר רווח של 50ms לפני ו-100ms אחרי


def to_ogg(src, dst):
    """src: קובץ או רשימת קבצים (מקטעים) ← ogg/opus אחד. נכתב לקובץ זמני ומוחלף בסוף: הקלטה חלקית לעולם לא נשארת במטמון. מחזיר אורך בשניות."""
    import av
    import numpy as np
    srcs = [src] if isinstance(src, str) else list(src)
    gap = np.zeros(7200, dtype=np.int16)  # 150ms בין מקטעים
    tmp = dst + ".part"
    out = av.open(tmp, "w", format="ogg")
    total = 0
    try:
        st = out.add_stream("libopus", rate=48000)
        st.layout = "mono"
        pts = 0
        for i, s in enumerate(srcs):
            a = _pcm(s)
            if i:
                a = np.concatenate([gap, a])
            for k in range(0, len(a), 48000):
                blk = a[k:k + 48000]
                fr = av.AudioFrame.from_ndarray(blk.reshape(1, -1), format="s16", layout="mono")
                fr.sample_rate = 48000
                fr.pts = pts
                pts += len(blk)
                for pkt in st.encode(fr):
                    out.mux(pkt)
            total += len(a)
        for pkt in st.encode(None):
            out.mux(pkt)
    except BaseException:
        out.close()
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    out.close()
    os.replace(tmp, dst)
    return total / 48000


def _chunks(text, n=380):
    """מקטעים לפי סוף משפט (יקיר 29.11: ב-Gemini טקסט ארוך מגיע חתוך או עם שקט, אז כל מקטע מוקרא בנפרד ומחוברים)."""
    out, cur = [], ""
    for sent in re.split(r"(?<=[.!?])\s+", text):
        while len(sent) > n:  # משפט ארוך במיוחד: חתך בפסיק או ברווח
            cut = max(sent.rfind(", ", 0, n), sent.rfind(" ", 0, n))
            cut = cut if cut > n // 2 else n
            if cur:
                out.append(cur)
                cur = ""
            out.append(sent[:cut + 1].strip())
            sent = sent[cut + 1:].strip()
        if cur and len(cur) + len(sent) + 1 > n:
            out.append(cur)
            cur = ""
        cur = (cur + " " + sent).strip()
    if cur:
        out.append(cur)
    return [c for c in out if re.search(r"\w", c)]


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


def _post_json(url, headers, body, timeout=60):
    req = urllib.request.Request(url, json.dumps(body).encode("utf-8"), headers)
    return urllib.request.urlopen(req, timeout=timeout).read()


def eng_google(text, base, c):
    """Google Cloud Text-to-Speech (WaveNet/Neural2) עם מפתח API; מיליון תווים חינם בחודש לקולות WaveNet. מפתח: secrets/google-tts.key"""
    import tts_engines as te
    key = te._key("google-tts.key")
    if not key:
        raise RuntimeError("no google-tts.key")
    voice = c.get("google_voice", "he-IL-Wavenet-A")
    raw = _post_json("https://texttospeech.googleapis.com/v1/text:synthesize?key=" + key, {"Content-Type": "application/json"},
                     {"input": {"text": text}, "voice": {"languageCode": "he-IL", "name": voice}, "audioConfig": {"audioEncoding": "MP3"}})
    p = base + ".mp3"
    open(p, "wb").write(__import__("base64").b64decode(json.loads(raw)["audioContent"]))
    usage("google", 1)
    return p


def eng_azure(text, base, c):
    """Azure Speech (קולות עצביים), F0 חינמי: חצי מיליון תווים בחודש. מפתח: secrets/azure-speech.key, אזור: secrets/azure-speech.region (למשל westeurope)."""
    import tts_engines as te
    key, region = te._key("azure-speech.key"), te._key("azure-speech.region") or "westeurope"
    if not key:
        raise RuntimeError("no azure-speech.key")
    voice = c.get("azure_voice", "he-IL-HilaNeural")
    esc = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    ssml = f'<speak version="1.0" xml:lang="he-IL"><voice name="{voice}">{esc}</voice></speak>'
    req = urllib.request.Request(f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1", ssml.encode("utf-8"),
                                 {"Ocp-Apim-Subscription-Key": key, "Content-Type": "application/ssml+xml", "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3", "User-Agent": "bridge"})
    p = base + ".mp3"
    open(p, "wb").write(urllib.request.urlopen(req, timeout=60).read())
    usage("azure", 1)
    return p


def eng_elevenlabs(text, base, c):
    import tts_engines as te
    p = te.elevenlabs(text, base, c)
    usage("elevenlabs", 1)
    return p


ENGINES = {"gemini": eng_gemini, "edge": eng_edge, "piper": eng_piper, "google": eng_google, "azure": eng_azure, "elevenlabs": eng_elevenlabs}
CHUNKED = {"gemini", "google", "azure", "elevenlabs"}  # מנועים שמוקראים במקטעי משפטים
ORDER = ["gemini", "edge", "piper"]  # ברירת מחדל כשאין narration.json; בפועל הסדר נקבע בלשונית קריינות (narration.engine_order)
VOICE_KEY = {"gemini": "gemini_tts_voice", "edge": "edge_voice_he", "google": "google_voice", "azure": "azure_voice", "elevenlabs": "elevenlabs_voice_id"}


def _order():
    try:
        import narration
        o = narration.engine_order()
        return o or ORDER
    except Exception:  # noqa: BLE001
        return ORDER


FIXED = CACHE + "/gemini-fixed"


def fixed_path(text, c):
    """הנתיב של הקלטה קבועה בגמיני לטקסט הזה ולקול הנוכחי (שינוי קול = הקלטה חדשה)."""
    k = hashlib.sha1((text.strip() + "|" + str(c.get("gemini_tts_voice", "Kore"))).encode("utf-8")).hexdigest()[:20]
    return f"{FIXED}/{k}.ogg"


def speak(text, engine=None, voice=None):
    """(נתיב ogg, שם המנוע שהצליח). מטמון לפי טקסט, מנוע מועדף וקול; כשל מנוע עובר לבא אחריו, לפי סדר העדיפויות מלשונית קריינות."""
    c = cfg()
    try:  # הקולות שנבחרו בלשונית קריינות; voice מפורש גובר ורק על המנוע שנבחר
        import narration
        for e, v in narration.load().get("voices", {}).items():
            if VOICE_KEY.get(e) and v:
                c[VOICE_KEY[e]] = v
    except Exception:  # noqa: BLE001
        pass
    if voice and engine in VOICE_KEY:
        c[VOICE_KEY[engine]] = voice
    text = (text or "").strip()
    if not text:
        raise ValueError("טקסט ריק")
    os.makedirs(CACHE, exist_ok=True)
    if engine in (None, "", "gemini"):  # יקיר 29.11: הקראות קבועות שהוקלטו מראש בגמיני (tools/narration_prerecord.py) גוברות על הקלטת Edge שנשמרה במטמון
        fx = fixed_path(text, c)
        if os.path.exists(fx):
            _index(os.path.basename(fx)[:-4], text, "gemini-fixed")
            return fx, "gemini-fixed"
    key = hashlib.sha1((text + "|" + (engine or "") + "|" + "|".join(str(c.get(k, "")) for k in VOICE_KEY.values())).encode("utf-8")).hexdigest()[:20]
    cached = f"{CACHE}/{key}.ogg"
    if os.path.exists(cached):
        _index(key, text, None)
        return cached, "cache"
    base_order = _order()
    order = [engine] + [e for e in base_order if e != engine] if engine in ENGINES else base_order
    errs = []
    for name in order:
        base = f"{CACHE}/{key}.{name}"
        try:
            parts = _chunks(text) if name in CHUNKED and len(text) > 420 else [text]
            srcs = [ENGINES[name](t, f"{base}.{i}", c) for i, t in enumerate(parts)]
            secs = to_ogg(srcs, cached)
            for x in srcs:
                try:
                    os.remove(x)
                except OSError:
                    pass
            if secs < len(text) / 14 * 0.4:  # קצר מדי לטקסט (נחתך): מנוע אחר, ולא נשארת הקלטה חלקית במטמון
                os.remove(cached)
                raise RuntimeError(f"audio too short ({secs:.0f}s for {len(text)} chars)")
            _index(key, text, name)
            return cached, name
        except Exception as e:  # noqa: BLE001
            errs.append(f"{name}: {str(e)[:90]}")
    raise RuntimeError("כל המנועים נכשלו: " + " | ".join(errs))


def _index(key, text, engine):
    """אינדוק קריא של תיקיית ההקראות החוזרות (index.json בתוך המטמון): מפתח ← טקסט, מנוע, כמה פעמים הושמע (יקיר 29.11: הקלטות שחוזרות נשמרות ולא מבקשים שוב)."""
    p = f"{CACHE}/index.json"
    try:
        try:
            with open(p, encoding="utf-8") as f:
                idx = json.load(f)
        except (OSError, ValueError):
            idx = {}
        e = idx.setdefault(key, {"text": text[:200], "engine": engine or "", "created": time.strftime("%Y-%m-%d %H:%M"), "uses": 0})
        e["uses"] += 1
        e["last"] = time.strftime("%Y-%m-%d %H:%M")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(idx, f, ensure_ascii=False, indent=1)
    except OSError:
        pass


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
            return self._send({"engines": _order(), "usage_today": usage(), "gemini_cap": int(c.get("gemini_daily_cap", 30)), "edge_voice": c.get("edge_voice_he", "he-IL-HilaNeural"),
                               "gemini_blocked": os.path.exists(ROOT + "/agent/tts_gemini_block.json"), "piper_installed": os.path.exists(ROOT + "/agent/models/piper-he/he_IL-noa-medium.onnx")})
        return self._send({}, 404)

    def do_POST(self):
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8"))
            with _lock:
                path, eng = speak(d.get("text", ""), d.get("engine"), d.get("voice"))
            return self._send(open(path, "rb").read(), ctype="audio/ogg", extra={"X-Engine": eng})
        except Exception as e:  # noqa: BLE001
            return self._send({"error": str(e)}, 500)


def say(text, engine=None, out="tts_out.ogg", voice=None):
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
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/speak", json.dumps({"text": text, "engine": engine, "voice": voice}).encode("utf-8"), {"Content-Type": "application/json"})
    r = urllib.request.urlopen(req, timeout=900)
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
