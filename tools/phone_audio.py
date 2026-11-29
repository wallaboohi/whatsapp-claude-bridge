"""The phone as the bridge's ears (owner 28.11: "SCRCPY יכול לשמש גם מקליט שיחות וגם רשמקול עם תמלול וחיבור הקשר לגשר... לעקוב אחר השיחות כל היום, בסוף יום להסיר
רעשי רקע ולתמצת חלקים חשובים עם תמלול הכל ותזכורות, התראות, משימות פתוחות").

No app on the phone: scrcpy (installed on this PC) pulls the phone's audio over adb, the PC saves it, cleans it, transcribes it in Hebrew (faster-whisper, the
bridge's own model) and writes the day's digest. Pure code; the AI only comes in at the end, for the summary, and only on text.

    python tools/pyenv.py run tools/phone_audio.py start [name] [--source mic|output|voice-call]   a recording (dictaphone) until `stop`
    python tools/pyenv.py run tools/phone_audio.py stop [id|all]
    python tools/pyenv.py run tools/phone_audio.py watch                    a loop: when a call starts (cellular or WhatsApp/VoIP) it records both sides; stops when it ends
    python tools/pyenv.py run tools/phone_audio.py listen [--hours 07-23]   continuous speech capture in 2-minute chunks: noise is deleted at once, speech kept + transcribed
    python tools/pyenv.py run tools/phone_audio.py purge [days]             audio older than 14 days is deleted (transcripts stay)
    python tools/pyenv.py run tools/phone_audio.py transcribe [id|pending]  clean the noise (ffmpeg) and transcribe; the transcript is saved next to the audio
    python tools/pyenv.py run tools/phone_audio.py digest [YYYY-MM-DD]      the day's file: every recording with its full transcript, candidate tasks / reminders
    python tools/pyenv.py run tools/phone_audio.py status                   what is recording now, what is waiting for a transcript

What a call is: Android's audio mode. MODE_IN_CALL (cellular) -> sources voice-call + mic; MODE_IN_COMMUNICATION (WhatsApp and other VoIP) -> mic (the owner)
+ output (the other side, as the phone plays it). Two files per call, merged side by side in the digest.
Files: Y:/YB-bridge-memory/phone-audio/<day>/<HHMMSS>-<kind>-<source>.opus (+ .txt, .json); index: phone_audio.db in the same folder.
The recording of a conversation you take part in is legal in Israel; the owner decides when the watcher runs (config phone_audio.enabled, off until he says so).
"""
import datetime as dt
import glob
import json
import os
import re
import signal
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phone_access as pa  # noqa: E402

ROOT = pa.ROOT.replace("\\", "/")
STORE = os.environ.get("PHONE_AUDIO_DIR", "Y:/YB-bridge-memory/phone-audio")
HOME_DOC = ROOT + "/agent/home/phone-audio"
DB = STORE + "/phone_audio.db"
FFMPEG = os.path.expanduser("~/tools/bin/ffmpeg.exe")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SOURCES = {"IN_CALL": ["voice-call-uplink", "voice-call-downlink"], "IN_COMMUNICATION": ["mic", "output"], "MANUAL": ["mic"]}
TASK_WORDS = re.compile(r"תזכיר|תזכורת|לא לשכוח|צריך ל|צריכה ל|חייב ל|חייבת ל|מחר|עד יום|עד סוף|בשבוע הבא|לשלוח|להתקשר|תתקשר|לקבוע|פגישה|לבדוק|תעשה|תטפל|דחוף|חשוב")


def scrcpy_exe():
    c = glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Genymobile.scrcpy_*\scrcpy-win64-*\scrcpy.exe"))
    return c[0] if c else "scrcpy"


def db():
    os.makedirs(STORE, exist_ok=True)
    d = sqlite3.connect(DB, timeout=30)
    d.execute("CREATE TABLE IF NOT EXISTS rec (id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT, started TEXT, ended TEXT, kind TEXT, source TEXT, file TEXT, "
              "pid INTEGER, seconds REAL, status TEXT DEFAULT 'recording', transcript TEXT, call_id TEXT, note TEXT)")
    return d


def single(name):
    """One instance per mode: the bridge restarts, the old listener may still run. Exits with code 3 when another live one holds the lock."""
    os.makedirs(STORE, exist_ok=True)
    lock = f"{STORE}/.{name}.pid"
    try:
        pid = int(open(lock).read().strip())
        if pid != os.getpid() and _alive(pid):
            sys.exit(3)
    except (OSError, ValueError):
        pass
    open(lock, "w").write(str(os.getpid()))


def start(kind="MANUAL", source="mic", name="", call_id=""):
    """One scrcpy audio capture in the background. Returns the row id."""
    now = dt.datetime.now()
    d = f"{STORE}/{now:%Y-%m-%d}"
    os.makedirs(d, exist_ok=True)
    f = f"{d}/{now:%H%M%S}-{(name or kind).lower()}-{source}.opus"
    cmd = [scrcpy_exe(), "-s", pa.DEVICE, "--no-video", "--no-window", "--no-control", "--no-playback", *audio_source_args(source), f"--record={f}",
           "--time-limit=14400"]
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
    c = db()
    cur = c.execute("INSERT INTO rec (day, started, kind, source, file, pid, call_id) VALUES (?,?,?,?,?,?,?)",
                    (f"{now:%Y-%m-%d}", now.isoformat(timespec="seconds"), kind, source, f, p.pid, call_id))
    c.commit()
    return cur.lastrowid


def _alive(pid):
    r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, creationflags=NO_WINDOW)
    return str(pid) in r.stdout


def stop(which="all"):
    c = db()
    rows = c.execute("SELECT id, pid, file, started FROM rec WHERE status = 'recording'" + ("" if which == "all" else " AND id = ?"), () if which == "all" else (int(which),)).fetchall()
    out = []
    if rows:
        # the file of a scrcpy recording is only valid when scrcpy ends by itself: killing it (or Ctrl+Break) leaves an EMPTY file (measured 28.11).
        # Stopping the scrcpy SERVER on the phone makes it close the file properly; this stops every capture at once (a call ends all of its sources).
        pa.adb("shell", "pkill -f com.genymobile.scrcpy.Server", timeout=20)
    for rid, pid, f, started in rows:
        for _ in range(24):
            if not _alive(pid):
                break
            time.sleep(0.5)
        else:
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, creationflags=NO_WINDOW)
        secs = (dt.datetime.now() - dt.datetime.fromisoformat(started)).total_seconds()
        ok = os.path.exists(f) and os.path.getsize(f) > 2000
        c.execute("UPDATE rec SET status = ?, ended = ?, seconds = ? WHERE id = ?", ("recorded" if ok else "empty", dt.datetime.now().isoformat(timespec="seconds"), round(secs, 1), rid))
        out.append({"id": rid, "file": f, "seconds": round(secs, 1), "bytes": os.path.getsize(f) if os.path.exists(f) else 0})
    c.commit()
    return out


def audio_mode():
    """('IN_CALL' | 'IN_COMMUNICATION' | 'NORMAL' | '', call_state) — one adb call."""
    rc, o = pa.adb("shell", "dumpsys audio | grep -m1 'mode (internal)'; dumpsys telephony.registry | grep -m1 mCallState", timeout=25)
    if rc:
        return "", -1
    m = re.search(r"mode \(internal\) = (\w+)", o)
    cs = re.search(r"mCallState=(\d)", o)
    return (m.group(1) if m else ""), (int(cs.group(1)) if cs else -1)


def watch(poll=6, max_hours=24):
    """Records both sides of every call. The loop never raises; one reading per `poll` seconds."""
    active, kind, t_end = [], "", time.time() + max_hours * 3600
    quiet = 0
    while time.time() < t_end:
        try:
            mode, cs = audio_mode()
            in_call = mode in ("IN_CALL", "IN_COMMUNICATION") or cs == 2
            if in_call and not active:
                kind = "IN_CALL" if (mode == "IN_CALL" or cs == 2) else "IN_COMMUNICATION"
                cid = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
                active = [start(kind, s, name="call", call_id=cid) for s in SOURCES[kind]]
                print(f"call started ({kind}) -> recording {active}", flush=True)
                quiet = 0
            elif active and not in_call:
                quiet += 1
                if quiet >= 2:  # two quiet readings in a row: the call is over (a pause is not an end)
                    print("call ended:", stop("all"), flush=True)
                    active = []
        except Exception as e:  # never stops
            print("watch error", type(e).__name__, str(e)[:100], flush=True)
        time.sleep(poll)
    stop("all")


def clean(src):
    """Mono 16 kHz, rumble and background noise reduced (ffmpeg highpass + afftdn), loudness normalised — for the transcriber only; the original stays."""
    wav = src.rsplit(".", 1)[0] + ".clean.wav"
    if not os.path.exists(wav):
        subprocess.run([FFMPEG, "-y", "-i", src, "-ac", "1", "-ar", "16000", "-af", "highpass=f=80,afftdn=nf=-25,dynaudnorm", wav], capture_output=True, creationflags=NO_WINDOW, timeout=1800)
    return wav if os.path.exists(wav) else src


_WHISPER = None


def decode_audio(path):
    """16 kHz mono float32 samples. faster-whisper's own decoder breaks on PyAV >= 14 (the same workaround as agent.decode_audio)."""
    import av
    import numpy as np
    res = av.AudioResampler(format="s16", layout="mono", rate=16000)
    chunks = []
    with av.open(path) as c:
        for frame in c.decode(audio=0):
            for f in res.resample(frame):
                chunks.append(f.to_ndarray().reshape(-1))
        for f in res.resample(None):
            chunks.append(f.to_ndarray().reshape(-1))
    return (np.concatenate(chunks).astype(np.float32) / 32768.0) if chunks else np.zeros(0, np.float32)


def transcribe(which="pending"):
    global _WHISPER
    c = db()
    rows = (c.execute("SELECT id, file FROM rec WHERE status = 'recorded'").fetchall() if which == "pending"
            else c.execute("SELECT id, file FROM rec WHERE id = ?", (int(which),)).fetchall())
    cfg = json.load(open(ROOT + "/agent/config.json", encoding="utf-8"))
    res = []
    for rid, f in rows:
        if not os.path.exists(f):
            continue
        if _WHISPER is None:
            from faster_whisper import WhisperModel
            _WHISPER = WhisperModel(cfg.get("whisper_model", "large-v3"), device="cpu", compute_type="int8")
        segs, _ = _WHISPER.transcribe(decode_audio(clean(f)), language=cfg.get("whisper_language", "he"), vad_filter=True, beam_size=1)
        items = [{"start": round(s.start, 1), "end": round(s.end, 1), "text": s.text.strip()} for s in segs if s.text.strip()]
        text = " ".join(i["text"] for i in items)
        base = f.rsplit(".", 1)[0]
        open(base + ".txt", "w", encoding="utf-8").write(text + "\n")
        json.dump(items, open(base + ".json", "w", encoding="utf-8"), ensure_ascii=False)
        c.execute("UPDATE rec SET status = 'transcribed', transcript = ? WHERE id = ?", (text, rid))
        c.commit()
        try:
            import phone_packs
            phone_packs.on_transcribed(rid)
        except Exception as e:  # noqa: BLE001
            print("packs error", type(e).__name__, str(e)[:100], flush=True)
        res.append({"id": rid, "chars": len(text)})
    return res


SPEAKER = {"voice-call-uplink": "אני", "voice-call-downlink": "הצד השני", "mic": "אני", "output": "השמעה בטלפון", "voice-call": "השיחה"}


def dialogue(rows):
    """The two sides of one call as one dialogue, ordered by the time inside the call (each side is its own file; the start offsets are approximate: both files start together)."""
    segs = []
    for rid, started, kind, source, secs, tr, cid, f in rows:
        try:
            items = json.load(open(f.rsplit(".", 1)[0] + ".json", encoding="utf-8"))
        except (OSError, ValueError):
            items = [{"start": 0, "text": tr}] if tr else []
        segs += [(it.get("start", 0), SPEAKER.get(source, source), it.get("text", "")) for it in items]
    segs.sort(key=lambda x: x[0])
    return [f"{who}: {text}" for _, who, text in segs if text]


def digest(day=None):
    day = day or dt.date.today().isoformat()
    transcribe("pending")
    c = db()
    rows = c.execute("SELECT id, started, kind, source, seconds, transcript, call_id, file FROM rec WHERE day = ? AND status IN ('transcribed','recorded') ORDER BY started", (day,)).fetchall()
    L = [f"# ההקלטות של {day} (נוצר אוטומטית ע\"י `tools/phone_audio.py digest`; הרעש הוסר לפני התמלול, האודיו המקורי נשמר ב-`{STORE}/{day}`)", "",
         f"{len(rows)} הקלטות. סיכום מחשבה (בינה) נכתב מעל התמלול כשיקיר מבקש; כאן רק מה שהקוד מחלץ.", "", "## משימות ותזכורות שהקוד זיהה (לבדיקה, לא סופי)"]
    cands = []
    for rid, st, kind, src, secs, tr, cid, _f in rows:
        for sent in re.split(r"(?<=[.!?])\s+", tr or ""):
            if TASK_WORDS.search(sent) and 12 < len(sent) < 300:
                cands.append(f"- [{st[11:16]} #{rid}] {sent.strip()}")
    L += cands or ["- לא זוהו"]
    L += ["", "## כל התמלולים"]
    calls = {}
    for r in rows:
        if r[6]:
            calls.setdefault(r[6], []).append(r)
    for cid, grp in calls.items():
        L += ["", f"### שיחה {cid} · {grp[0][1][11:16]} · {len(grp)} צדדים"] + (dialogue(grp) or ["(אין טקסט)"])
    for rid, st, kind, src, secs, tr, cid, _f in rows:
        if cid:
            continue
        L += ["", f"### #{rid} · {st[11:16]} · {kind} · מקור {src} · {int(secs or 0)} שניות" + (f" · שיחה {cid}" if cid else ""), tr or "(אין טקסט)"]
    os.makedirs(HOME_DOC, exist_ok=True)
    p = f"{HOME_DOC}/{day}.md"
    open(p, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    return {"day": day, "recordings": len(rows), "candidates": len(cands), "file": p}


RETENTION_DAYS = 14   # owner 28.11: the audio of the 24h background recorder is deleted after 14 days; the transcript stays and is indexed
CALL_RETENTION_DAYS = 30  # owner 28.11 (later): the audio of calls (cellular and WhatsApp) stays 30 days
MIN_SPEECH_SECONDS = 2.0


def audio_source_args(source):
    """scrcpy "output" משתיק את הרמקול של הטלפון כל עוד הקטע מוקלט (יקיר 29.11: ההקראה נקטעת ויש חלון בלי קול בזמן שההשמעה ממשיכה). לכן ההשמעה נלכדת
    כ-playback עם --audio-dup: ההקלטה נשמרת והרמקול ממשיך להשמיע. מקורות אחרים (mic ושיחות) ללא שינוי."""
    if source == "output":
        return ["--audio-source=playback", "--audio-dup"]
    return [f"--audio-source={source}"]


def _chunk(source, seconds, kind="LISTEN"):
    """One self-closing capture of `seconds` (scrcpy ends by itself, so the file is always valid). Returns (row id, process)."""
    now = dt.datetime.now()
    d = f"{STORE}/{now:%Y-%m-%d}"
    os.makedirs(d, exist_ok=True)
    f = f"{d}/{now:%H%M%S}-listen-{source}.opus"
    cmd = [scrcpy_exe(), "-s", pa.DEVICE, "--no-video", "--no-window", "--no-control", "--no-playback", *audio_source_args(source), f"--record={f}", f"--time-limit={int(seconds)}"]
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
    c = db()
    cur = c.execute("INSERT INTO rec (day, started, kind, source, file, pid) VALUES (?,?,?,?,?,?)", (f"{now:%Y-%m-%d}", now.isoformat(timespec="seconds"), kind, source, f, p.pid))
    c.commit()
    return cur.lastrowid, p


_WHISPER_LOCK = __import__("threading").Lock()
MIC_OVERLAP = 3
MIC_CHUNK = 10  # שניות לקטע מיקרופון: מילת ההפעלה "ויויאן" נענית תוך שניות ולא אחרי שתי דקות (יקיר 29.11)


def judge(rid):
    """Transcribes a finished chunk with the voice-activity filter. Speech under MIN_SPEECH_SECONDS or an empty text = noise: the audio is deleted at once
    (owner 28.11: "להקליט רק מילים ושיחות ולא סתם"). Real speech stays with its transcript."""
    global _WHISPER
    c = db()
    row = c.execute("SELECT file, source FROM rec WHERE id = ?", (rid,)).fetchone()
    if not row or not os.path.exists(row[0]) or os.path.getsize(row[0]) < 2000:
        c.execute("UPDATE rec SET status = 'empty' WHERE id = ?", (rid,))
        c.commit()
        if row and row[1] == "mic":  # קטע שקט: סוגר פנייה ממתינה למילת ההפעלה (tools/phone_wake.py)
            try:
                import phone_wake
                print("wake", phone_wake.on_transcript("", "mic", None, 99), flush=True)
            except Exception as e:  # noqa: BLE001
                print("wake error", type(e).__name__, str(e)[:100], flush=True)
        return "empty"
    f = row[0]
    cfg = json.load(open(ROOT + "/agent/config.json", encoding="utf-8"))
    if _WHISPER is None:
        from faster_whisper import WhisperModel
        _WHISPER = WhisperModel(cfg.get("whisper_model", "large-v3"), device="cpu", compute_type="int8")
    with _WHISPER_LOCK:  # קטעי המיקרופון קצרים (עשר שניות): תמלול אחד בכל פעם, כדי שלא יצטברו תהליכונים
        segs, info = _WHISPER.transcribe(decode_audio(clean(f)), language=cfg.get("whisper_language", "he"), vad_filter=True, beam_size=1)
        items = [{"start": round(s.start, 1), "end": round(s.end, 1), "text": s.text.strip(), "p": round(s.avg_logprob, 2)} for s in segs if s.text.strip()]
    tail = float(getattr(info, "duration", 0) or 0) - (items[-1]["end"] if items else 0)  # שניות השקט בסוף הקטע
    speech = float(getattr(info, "duration_after_vad", 0) or 0)
    text = " ".join(i["text"] for i in items)
    wav = f.rsplit(".", 1)[0] + ".clean.wav"
    try:  # מילת הפעלה "ויויאן" (tools/phone_wake.py): גם משפט קצר מתחת לסף הדיבור נבדק, לפני המחיקה
        import phone_wake
        w = phone_wake.on_transcript(text, row[1], None, tail)
        if w:
            print("wake", w, flush=True)
    except Exception as e:  # noqa: BLE001
        print("wake error", type(e).__name__, str(e)[:100], flush=True)
    if speech < MIN_SPEECH_SECONDS or not text:
        for x in (f, wav):
            if os.path.exists(x):
                os.remove(x)
        c.execute("UPDATE rec SET status = 'discarded', seconds = ? WHERE id = ?", (round(speech, 1), rid))
        c.commit()
        return "discarded"
    base = f.rsplit(".", 1)[0]
    open(base + ".txt", "w", encoding="utf-8").write(text + "\n")
    json.dump(items, open(base + ".json", "w", encoding="utf-8"), ensure_ascii=False)
    if os.path.exists(wav):
        os.remove(wav)  # the cleaned copy was only for the transcriber
    c.execute("UPDATE rec SET status = 'transcribed', transcript = ?, seconds = ? WHERE id = ?", (text, round(speech, 1), rid))
    c.commit()
    try:  # אינדוקס לחיפוש, אריזות הקשר והתראות (tools/phone_packs.py); כשל שם לא פוגע בתמלול
        import phone_packs
        phone_packs.on_transcribed(rid)
    except Exception as e:  # noqa: BLE001
        print("packs error", type(e).__name__, str(e)[:100], flush=True)
    return "kept"


PAUSE = ROOT + "/agent/phone_audio.pause"  # קובץ ריק = השהיית ההאזנה (למשל לפני שיחה שאסור להקליט)


def ime_shown():
    """האם המקלדת פתוחה כרגע בטלפון. ההאזנה הרציפה מחזיקה את המיקרופון, וההקלדה בקול של Gboard נכשלה בשגיאה "אין אפשרות להקליט" (יקיר 28.11):
    כשהמקלדת נפתחת ההאזנה משחררת את המיקרופון מיד וחוזרת אחרי שהיא נסגרת."""
    rc, o = pa.adb("shell", "dumpsys input_method | grep -m1 mInputShown", timeout=15)
    return "mInputShown=true" in (o or "")


def _tts_on():
    """בזמן הקראה בטלפון ההקלטה לא עובדת (יקיר 29.11): אחרת המיקרופון תופס את הרמקול ומעלים את ההקראה."""
    try:
        import narration
        return narration.speaking_now()
    except Exception:  # noqa: BLE001
        return False


_IME = [0.0, False]


def ime_shown_cached():
    """בדיקת המקלדת רק אחת ל-6 שניות (הלולאה בודקת כל שנייה, ו-adb איטי)."""
    if time.time() - _IME[0] > 6:
        _IME[0], _IME[1] = time.time(), ime_shown()
    return _IME[1]


def _release_mic():
    pa.adb("shell", "pkill -f com.genymobile.scrcpy.Server", timeout=15)  # כך הקובץ נסגר תקין (הרג של תהליך המחשב משאיר קובץ ריק)


def _reap(job):
    rid, proc = job
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.terminate()
    import threading
    threading.Thread(target=lambda: print("chunk", rid, judge(rid), flush=True), daemon=True).start()


def listen(chunk=120, sources=("mic", "output"), hours="00-24", max_hours=24):
    """Continuous speech capture, all processing on the PC: every `chunk` seconds each source is a closed file on Y: (written there in real time, nothing
    stays on the phone), judged by speech detection; noise is deleted. Pauses during a call (the call watcher owns those), outside `hours` (HH-HH),
    while the keyboard is open (the microphone is released for voice typing) and while agent/phone_audio.pause exists."""
    import threading
    h0, h1 = [int(x) for x in hours.split("-")]
    t_end = time.time() + max_hours * 3600
    prev = None
    out_job = None  # קטע ההשמעה (output) נשאר באורך המקורי; רק המיקרופון בקטעים קצרים
    while time.time() < t_end:
        try:
            hour = dt.datetime.now().hour
            mode, cs = audio_mode()
            if mode in ("IN_CALL", "IN_COMMUNICATION") or cs == 2 or not (h0 <= hour < h1 or (h1 == 24 and hour >= h0)):
                time.sleep(15)
                continue
            if os.path.exists(PAUSE) or ime_shown() or _tts_on():
                time.sleep(3)
                continue
            if "output" in sources and out_job and out_job[1].poll() is not None:  # קטע ההשמעה הארוך הסתיים: נשפט, וחדש מתחיל
                threading.Thread(target=lambda r=out_job[0]: print("chunk", r, judge(r), flush=True), daemon=True).start()
                out_job = None
            if "output" in sources and not out_job:
                out_job = _chunk("output", chunk)
            cur = _chunk("mic", MIC_CHUNK) if "mic" in sources else None
            t0 = time.time()
            if prev:  # הקטע הקודם נגמר בערך עכשיו (חפיפה, ראו למטה): ממתינים לסגירת הקובץ ושופטים
                _reap(prev)
            prev = cur
            while time.time() - t0 < MIC_CHUNK - MIC_OVERLAP:  # הקטע הבא מתחיל לפני שהנוכחי נגמר: שמירה על הפער של הפעלת scrcpy (3-4 שניות) מבלי לאבד דיבור
                time.sleep(1)
                if os.path.exists(PAUSE) or ime_shown_cached() or _tts_on():  # הקלדה בקול או השהיה: משחררים את המיקרופון מיד
                    _release_mic()
                    if prev:
                        _reap(prev)
                        prev = None
                    break
        except Exception as e:
            print("listen error", type(e).__name__, str(e)[:100], flush=True)
            time.sleep(10)


def purge(days=RETENTION_DAYS):
    """Audio older than `days` is deleted (the transcript and the index row stay); unjudged leftovers of a stopped listener are judged first."""
    c = db()
    for rid, in c.execute("SELECT id FROM rec WHERE status IN ('recorded','recording') AND kind = 'LISTEN'").fetchall():
        judge(rid)
    cutoff = (dt.datetime.now() - dt.timedelta(days=days)).isoformat(timespec="seconds")
    cutoff_calls = (dt.datetime.now() - dt.timedelta(days=CALL_RETENTION_DAYS)).isoformat(timespec="seconds")
    n = 0
    for rid, f in c.execute("SELECT id, file FROM rec WHERE file != '' AND ((kind IN ('IN_CALL','IN_COMMUNICATION') AND started < ?) OR (kind NOT IN ('IN_CALL','IN_COMMUNICATION') AND started < ?))",
                            (cutoff_calls, cutoff)).fetchall():
        if f and os.path.exists(f):
            os.remove(f)
            n += 1
            c.execute("UPDATE rec SET note = coalesce(note, '') || ' audio deleted after retention' WHERE id = ?", (rid,))
    c.commit()
    return {"audio_deleted": n, "retention_days": days, "call_retention_days": CALL_RETENTION_DAYS}


def status():
    c = db()
    return {"recording": c.execute("SELECT id, kind, source, started FROM rec WHERE status = 'recording'").fetchall(),
            "waiting_for_transcript": c.execute("SELECT COUNT(*) FROM rec WHERE status = 'recorded'").fetchone()[0],
            "total": c.execute("SELECT COUNT(*) FROM rec").fetchone()[0], "store": STORE}


if __name__ == "__main__":
    a = sys.argv[1:] or ["status"]
    cmd = a[0]
    if cmd == "start":
        src = a[a.index("--source") + 1] if "--source" in a else "mic"
        name = a[1] if len(a) > 1 and not a[1].startswith("--") else "dictaphone"
        print(json.dumps({"id": start("MANUAL", src, name)}))
    elif cmd == "stop":
        print(json.dumps(stop(a[1] if len(a) > 1 else "all"), ensure_ascii=False))
    elif cmd == "watch":
        single("watch")
        watch()
    elif cmd == "listen":
        single("listen")
        listen(chunk=int(a[a.index("--chunk") + 1]) if "--chunk" in a else 120, hours=a[a.index("--hours") + 1] if "--hours" in a else "00-24")
    elif cmd == "purge":
        print(json.dumps(purge(int(a[1]) if len(a) > 1 else RETENTION_DAYS)))
    elif cmd == "transcribe":
        print(json.dumps(transcribe(a[1] if len(a) > 1 else "pending"), ensure_ascii=False))
    elif cmd == "digest":
        print(json.dumps(digest(a[1] if len(a) > 1 else None), ensure_ascii=False))
    else:
        print(json.dumps(status(), ensure_ascii=False))
