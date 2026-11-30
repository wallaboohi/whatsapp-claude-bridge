"""הקלטת רקע רציפה מהטלפון (יקיר 29.11: "הקלטת רקע פשוט צריכה להניח לרמקול להמשיך לעבוד ולהקליט בו זמנית").

במקום קבצים קצרים של scrcpy (קובץ נכתב רק בסופו, ובין קובץ לקובץ יש פער של הפעלה), שרת scrcpy בטלפון שולח זרם שמע גולמי ורציף (raw_stream)
אל המחשב דרך adb forward. המיקרופון וההשמעה בטלפון (playback עם audio_dup: הרמקול ממשיך לנגן) נקראים כל הזמן, גם בזמן הקראה של הגשר.
זיהוי דיבור (Silero VAD) מחלק את הזרם למשפטים לפי שקט; כל משפט מתומלל פעם אחת, לפי הסדר, בתהליכון אחד:
  1. סינון הד: משפט שחופף להקראה של הגשר (agent/phone_echo.json, נכתב ב-narration.play_on_phone) ומילותיו הן מילות ההקראה — נזרק.
  2. מילת ההפעלה "ויויאן" (tools/phone_wake.py): הפנייה נשלחת אחרי 4 שניות שקט, בלי תלות בגבולות קבצים.
  3. דיבור אמיתי (MIN_SPEECH_SECONDS ומעלה) נשמר כקובץ opus + תמלול, כמו קודם (טבלת rec, phone_packs).

    python tools/pyenv.py run tools/phone_audio.py listen      (מפעיל את זה; המפקח של הגשר שומר שירוץ)
    python tools/pyenv.py run tools/phone_live.py probe [שניות]  בדיקת זרם המיקרופון: כמה שניות שמע הגיעו ועוצמה"""
import datetime as dt
import glob
import json
import os
import queue
import random
import re
import socket
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phone_access as pa  # noqa: E402
import phone_sync  # noqa: E402

ROOT = pa.ROOT.replace("\\", "/")
ECHO = ROOT + "/agent/phone_echo.json"
SR = 16000
GAP = 1.2           # שניות שקט שסוגרות משפט
MAX_UTT = 30        # משפט ארוך מזה נחתך בשקט האחרון (או בכוח)
ECHO_MARGIN = 3     # שניות סביב חלון ההקראה
REMOTE_JAR = "/data/local/tmp/bridge-scrcpy.jar"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def server_jar():
    c = glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Genymobile.scrcpy_*\scrcpy-win64-*\scrcpy-server"))
    if not c:
        raise RuntimeError("scrcpy-server לא נמצא")
    m = re.search(r"scrcpy-win64-v([\d.]+)", c[0])
    return c[0], (m.group(1) if m else "")


class Stream:
    """זרם שמע גולמי אחד מהטלפון (48k סטריאו s16) ← 16k מונו float32, עם שעון קיר לכל דגימה."""
    pushed = False

    def __init__(self, source):
        self.source = source
        self.proc = self.sock = None
        self.scid = ""
        self.port = 0
        self.lock = threading.Lock()
        self.chunks = []
        self.total = 0          # דגימות שהתקבלו מאז ההתחברות
        self.last_wall = 0.0    # שעון הקיר של הדגימה האחרונה
        self.alive = False

    def start(self):
        jar, ver = server_jar()
        if not Stream.pushed:  # פעם אחת לכל ריצה: הגרסה בטלפון חייבת להתאים לגרסת scrcpy במחשב
            rc, _ = pa.adb("push", jar, REMOTE_JAR, timeout=60)
            Stream.pushed = rc == 0
        self.scid = "%08x" % random.randint(0x10000000, 0x7FFFFFFF)
        rc, o = pa.adb("forward", "tcp:0", f"localabstract:scrcpy_{self.scid}", timeout=15)
        self.port = int((o or "0").strip().splitlines()[-1] or 0)
        src = "audio_source=playback audio_dup=true" if self.source == "output" else f"audio_source={self.source}"
        cmd = [phone_sync.adb_exe(), "-s", pa.DEVICE, "shell",
               f"CLASSPATH={REMOTE_JAR} app_process / com.genymobile.scrcpy.Server {ver} scid={self.scid} log_level=warn video=false audio=true "
               f"audio_codec=raw {src} control=false tunnel_forward=true raw_stream=true cleanup=false"]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
        end = time.time() + 15
        self.first = b""
        while time.time() < end:  # adb forward מקבל חיבור גם לפני שהשרת בטלפון מאזין, ואז נסגר מיד: מחכים לבתים ראשונים
            try:
                s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
                s.settimeout(5)
                b = s.recv(65536)
                if b:
                    s.settimeout(30)
                    self.sock, self.first = s, b
                    break
                s.close()
            except OSError:
                pass
            time.sleep(0.7)
        if not self.sock:
            self.stop()
            raise RuntimeError(f"אין חיבור לזרם {self.source}")
        self.alive = True
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        import numpy as np
        rest = b""
        try:
            while self.alive:
                b, self.first = (self.first or self.sock.recv(65536)), b""
                if not b:
                    break
                b = rest + b
                n = len(b) - len(b) % 12  # 3 מסגרות סטריאו (4 בתים) = דגימה אחת ב-16k
                rest = b[n:]
                if not n:
                    continue
                a = np.frombuffer(b[:n], dtype="<i2").astype(np.float32).reshape(-1, 3, 2).mean(axis=(1, 2)) / 32768.0
                with self.lock:
                    self.chunks.append(a)
                    self.total += len(a)
                    self.last_wall = time.time()
        except OSError:
            pass
        self.alive = False

    def take(self):
        """הדגימות החדשות מאז הקריאה הקודמת, ושעון הקיר של הדגימה האחרונה."""
        import numpy as np
        with self.lock:
            a = np.concatenate(self.chunks) if self.chunks else np.zeros(0, np.float32)
            self.chunks = []
            return a, self.last_wall

    def stop(self):
        self.alive = False
        for x in (self.sock,):
            try:
                x and x.close()
            except OSError:
                pass
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
        try:
            if self.scid:
                pa.adb("shell", f"pkill -f scid={self.scid}", timeout=15)
            if self.port:
                pa.adb("forward", "--remove", f"tcp:{self.port}", timeout=15)
        except Exception:  # noqa: BLE001
            pass
        self.sock = self.proc = None


# ---------- סינון הד: ההקראות של הגשר עצמו ----------
def _words(t):
    t = re.sub(r"[֑-ׇ]", "", t or "")
    return [w for w in re.findall(r"[\wא-ת]+", t.lower()) if len(w) > 1]


def echo_windows():
    try:
        with open(ECHO, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def strip_echo(text, t0, t1):
    """(הטקסט בלי מילות ההקראה, האם היה הד). משפט שחופף להקראה: מילים שמופיעות בטקסט ההקראה מוסרות; נשאר פחות משתי מילים = כולו הד."""
    hits = [e for e in echo_windows() if e.get("start", 0) - ECHO_MARGIN <= t1 and (e.get("end") or time.time()) + ECHO_MARGIN >= t0]
    if not hits:
        return text, False
    vocab = set()
    for e in hits:
        for w in _words(e.get("text", "")):
            vocab.add(w)
            vocab.add(w[1:] if len(w) > 3 and w[0] in "והבלמשכ" else w)  # תחיליות: "ויויאן"/"וויויאן", "בהודעה"/"הודעה"
    words = re.findall(r"\S+", re.sub(r"[֑-ׇ]", "", text))
    keep = [w for w in words if not (set(_words(w)) and all(x in vocab or (len(x) > 3 and x[1:] in vocab) for x in _words(w)))]
    if len(keep) < 2:
        return "", True
    return " ".join(keep), True


# ---------- תמלול ושמירה ----------
_MODEL = [None]


def _model():
    if _MODEL[0] is None:
        from faster_whisper import WhisperModel
        cfg = json.load(open(ROOT + "/agent/config.json", encoding="utf-8"))
        _MODEL[0] = (WhisperModel(cfg.get("whisper_model", "large-v3"), device="cpu", compute_type="int8"), cfg.get("whisper_language", "he"))
    return _MODEL[0]


def _save(source, audio, t0, t1, text, items, speech):
    import phone_audio
    st = dt.datetime.fromtimestamp(t0)
    d = f"{phone_audio.STORE}/{st:%Y-%m-%d}"
    os.makedirs(d, exist_ok=True)
    base = f"{d}/{st:%H%M%S}-listen-{source}"
    pcm = (audio.clip(-1, 1) * 32767).astype("<i2").tobytes()
    subprocess.run([phone_audio.FFMPEG, "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", "libopus", "-b:a", "24k", base + ".opus"],
                   input=pcm, creationflags=NO_WINDOW, timeout=120)
    open(base + ".txt", "w", encoding="utf-8").write(text + "\n")
    json.dump(items, open(base + ".json", "w", encoding="utf-8"), ensure_ascii=False)
    c = phone_audio.db()
    cur = c.execute("INSERT INTO rec (day, started, ended, kind, source, file, seconds, status, transcript) VALUES (?,?,?,?,?,?,?,?,?)",
                    (f"{st:%Y-%m-%d}", st.isoformat(timespec="seconds"), dt.datetime.fromtimestamp(t1).isoformat(timespec="seconds"), "LISTEN", source,
                     base + ".opus", round(speech, 1), "transcribed", text))
    c.commit()
    rid = cur.lastrowid
    try:
        import phone_packs
        phone_packs.on_transcribed(rid)
    except Exception as e:  # noqa: BLE001
        print("packs error", type(e).__name__, str(e)[:100], flush=True)
    return rid


def handle(source, audio, t0, t1, speech):
    """משפט אחד: תמלול ← סינון הד ← מילת הפעלה ← שמירה. רץ בתהליכון התמלול בלבד, לפי סדר ההגעה."""
    import phone_audio
    model, lang = _model()
    segs, _ = model.transcribe(audio, language=lang, vad_filter=False, beam_size=1, condition_on_previous_text=False)
    items = [{"start": round(s.start, 1), "end": round(s.end, 1), "text": s.text.strip(), "p": round(s.avg_logprob, 2)} for s in segs if s.text.strip()]
    text = " ".join(i["text"] for i in items).strip()
    if not text:
        return "empty"
    clean, echo = strip_echo(text, t0, t1)
    if echo and not clean:
        print("echo", dt.datetime.fromtimestamp(t0).strftime("%H:%M:%S"), source, text[:80], flush=True)
        return "echo"
    if source == "mic":
        try:
            import phone_wake
            w = phone_wake.on_utterance(clean, audio, items)
            if w:
                print("wake", w, clean[:80], flush=True)
        except Exception as e:  # noqa: BLE001
            print("wake error", type(e).__name__, str(e)[:100], flush=True)
    if speech < phone_audio.MIN_SPEECH_SECONDS:
        return "short"
    rid = _save(source, audio, t0, t1, clean, items, speech)
    return f"kept {rid}"


# ---------- חלוקה למשפטים ----------
class Segmenter:
    """מחזיק את הזרם שלא עובד עדיין; מוציא משפט כשאחריו GAP שניות שקט, או כשהוא ארוך מ-MAX_UTT."""

    def __init__(self, source, out):
        import numpy as np
        self.np = np
        self.source = source
        self.out = out
        self.buf = np.zeros(0, np.float32)
        self.buf_wall = 0.0           # שעון הקיר של הדגימה האחרונה במאגר
        self.last_speech = time.time()

    def reset(self):
        self.buf = self.np.zeros(0, self.np.float32)

    def feed(self, a, wall):
        if len(a):
            self.buf = self.np.concatenate([self.buf, a])
            self.buf_wall = wall
        if len(self.buf) < SR // 2:
            return
        from faster_whisper.vad import VadOptions, get_speech_timestamps
        ts = get_speech_timestamps(self.buf, VadOptions(min_silence_duration_ms=500, speech_pad_ms=150, min_speech_duration_ms=200))
        n = len(self.buf)
        wall0 = self.buf_wall - n / SR
        if not ts:
            self.buf = self.buf[-SR:]  # שקט: שומרים שנייה אחרונה בלבד
            return
        self.last_speech = wall0 + ts[-1]["end"] / SR
        groups, cur = [], [ts[0]]
        for t in ts[1:]:
            if t["start"] - cur[-1]["end"] < GAP * SR:
                cur.append(t)
            else:
                groups.append(cur)
                cur = [t]
        groups.append(cur)
        cut = 0
        for g in groups:
            s, e = g[0]["start"], g[-1]["end"]
            closed = n - e >= GAP * SR
            if not closed and e - s < MAX_UTT * SR:
                break
            speech = sum(t["end"] - t["start"] for t in g) / SR
            self.out.put((self.source, self.buf[s:e].copy(), wall0 + s / SR, wall0 + e / SR, speech))
            cut = e
        if cut:
            self.buf = self.buf[cut:]
        elif ts[0]["start"] > SR:
            self.buf = self.buf[ts[0]["start"] - SR // 2:]


def _worker(q, busy):
    while True:
        item = q.get()
        busy.set()
        try:
            print("utt", item[0], dt.datetime.fromtimestamp(item[2]).strftime("%H:%M:%S"), round(item[3] - item[2], 1), handle(*item), flush=True)
        except Exception as e:  # noqa: BLE001
            print("utt error", type(e).__name__, str(e)[:120], flush=True)
        finally:
            busy.clear()
            q.task_done()


def run(sources=("mic", "output"), hours="00-24", max_hours=24):
    """הלולאה הראשית. עוצר את המיקרופון בשיחה (מקליט השיחות מחזיק אותה), מחוץ לשעות, כשהמקלדת פתוחה (הקלדה בקול של Gboard)
    וכש-agent/phone_audio.pause קיים. הקראה של הגשר לא עוצרת כלום: היא מסוננת כהד."""
    import phone_audio
    import phone_wake
    h0, h1 = [int(x) for x in hours.split("-")]
    t_end = time.time() + max_hours * 3600
    q, busy = queue.Queue(), threading.Event()
    threading.Thread(target=_worker, args=(q, busy), daemon=True).start()
    streams, segs, backoff = {}, {s: Segmenter(s, q) for s in sources}, {}
    last_check, last_ime, blocked = 0.0, 0.0, set()
    while time.time() < t_end:
        try:
            now = time.time()
            if now - last_check > 2:  # מצב הטלפון: אחת לשתי שניות (יקיר 29.11, היה 5)
                last_check = now
                hour = dt.datetime.now().hour
                mode, cs = phone_audio.audio_mode()
                in_call = mode in ("IN_CALL", "IN_COMMUNICATION") or cs == 2
                off = os.path.exists(phone_audio.PAUSE) or not (h0 <= hour < h1 or (h1 == 24 and hour >= h0))
                ime = "mic" in sources and phone_audio.ime_shown()
                last_ime = time.time()
                blocked = set(sources) if (off or in_call) else ({"mic"} if ime else set())
            elif "mic" in sources and "mic" not in blocked and now - last_ime > 1.5:  # פתיחת Gboard: בדיקה מהירה, כדי שהמיקרופון ישוחרר לפני הלחיצה על המיקרופון במקלדת (יקיר 29.11)
                last_ime = now
                if phone_audio.ime_shown():
                    blocked = blocked | {"mic"}
            for s in sources:
                st = streams.get(s)
                if s in blocked or (st and not st.alive):
                    if st:
                        st.stop()
                        streams.pop(s, None)
                        segs[s].reset()
                        print("stream stop", s, "blocked" if s in blocked else "eof", flush=True)
                    continue
                if not st and now >= backoff.get(s, 0):
                    try:
                        st = Stream(s)
                        st.start()
                        streams[s] = st
                        print("stream start", s, flush=True)
                    except Exception as e:  # noqa: BLE001
                        backoff[s] = now + 20
                        print("stream error", s, type(e).__name__, str(e)[:100], flush=True)
                        continue
                if st:
                    a, wall = st.take()
                    segs[s].feed(a, wall)
            if "mic" in segs and q.unfinished_tasks == 0 and not busy.is_set():  # כל המשפטים כבר תומללו: השקט קובע אם הפנייה הסתיימה
                w = phone_wake.tick(time.time() - segs["mic"].last_speech)
                if w:
                    print("wake", w, flush=True)
            time.sleep(0.5)
        except Exception as e:  # noqa: BLE001
            print("listen error", type(e).__name__, str(e)[:100], flush=True)
            time.sleep(5)
    for st in streams.values():
        st.stop()


def probe(seconds=8):
    import numpy as np
    st = Stream("mic")
    st.start()
    time.sleep(seconds)
    a, _ = st.take()
    st.stop()
    return {"seconds": round(len(a) / SR, 1), "rms_db": round(20 * np.log10(float(np.sqrt((a ** 2).mean())) + 1e-9), 1) if len(a) else None}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1 and sys.argv[1] == "probe":
        print(json.dumps(probe(int(sys.argv[2]) if len(sys.argv) > 2 else 8)))
    else:
        print(__doc__)
