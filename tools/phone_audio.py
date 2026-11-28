"""The phone as the bridge's ears (owner 28.11: "SCRCPY יכול לשמש גם מקליט שיחות וגם רשמקול עם תמלול וחיבור הקשר לגשר... לעקוב אחר השיחות כל היום, בסוף יום להסיר
רעשי רקע ולתמצת חלקים חשובים עם תמלול הכל ותזכורות, התראות, משימות פתוחות").

No app on the phone: scrcpy (installed on this PC) pulls the phone's audio over adb, the PC saves it, cleans it, transcribes it in Hebrew (faster-whisper, the
bridge's own model) and writes the day's digest. Pure code; the AI only comes in at the end, for the summary, and only on text.

    python tools/pyenv.py run tools/phone_audio.py start [name] [--source mic|output|voice-call]   a recording (dictaphone) until `stop`
    python tools/pyenv.py run tools/phone_audio.py stop [id|all]
    python tools/pyenv.py run tools/phone_audio.py watch                    a loop: when a call starts (cellular or WhatsApp/VoIP) it records both sides; stops when it ends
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
SOURCES = {"IN_CALL": ["voice-call", "mic"], "IN_COMMUNICATION": ["mic", "output"], "MANUAL": ["mic"]}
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


def start(kind="MANUAL", source="mic", name="", call_id=""):
    """One scrcpy audio capture in the background. Returns the row id."""
    now = dt.datetime.now()
    d = f"{STORE}/{now:%Y-%m-%d}"
    os.makedirs(d, exist_ok=True)
    f = f"{d}/{now:%H%M%S}-{(name or kind).lower()}-{source}.opus"
    cmd = [scrcpy_exe(), "-s", pa.DEVICE, "--no-video", "--no-window", "--no-control", "--no-playback", f"--audio-source={source}", f"--record={f}",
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
        res.append({"id": rid, "chars": len(text)})
    return res


def digest(day=None):
    day = day or dt.date.today().isoformat()
    transcribe("pending")
    c = db()
    rows = c.execute("SELECT id, started, kind, source, seconds, transcript, call_id FROM rec WHERE day = ? AND status IN ('transcribed','recorded') ORDER BY started", (day,)).fetchall()
    L = [f"# ההקלטות של {day} (נוצר אוטומטית ע\"י `tools/phone_audio.py digest`; הרעש הוסר לפני התמלול, האודיו המקורי נשמר ב-`{STORE}/{day}`)", "",
         f"{len(rows)} הקלטות. סיכום מחשבה (בינה) נכתב מעל התמלול כשיקיר מבקש; כאן רק מה שהקוד מחלץ.", "", "## משימות ותזכורות שהקוד זיהה (לבדיקה, לא סופי)"]
    cands = []
    for rid, st, kind, src, secs, tr, cid in rows:
        for sent in re.split(r"(?<=[.!?])\s+", tr or ""):
            if TASK_WORDS.search(sent) and 12 < len(sent) < 300:
                cands.append(f"- [{st[11:16]} #{rid}] {sent.strip()}")
    L += cands or ["- לא זוהו"]
    L += ["", "## כל התמלולים"]
    for rid, st, kind, src, secs, tr, cid in rows:
        L += ["", f"### #{rid} · {st[11:16]} · {kind} · מקור {src} · {int(secs or 0)} שניות" + (f" · שיחה {cid}" if cid else ""), tr or "(אין טקסט)"]
    os.makedirs(HOME_DOC, exist_ok=True)
    p = f"{HOME_DOC}/{day}.md"
    open(p, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    return {"day": day, "recordings": len(rows), "candidates": len(cands), "file": p}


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
        watch()
    elif cmd == "transcribe":
        print(json.dumps(transcribe(a[1] if len(a) > 1 else "pending"), ensure_ascii=False))
    elif cmd == "digest":
        print(json.dumps(digest(a[1] if len(a) > 1 else None), ensure_ascii=False))
    else:
        print(json.dumps(status(), ensure_ascii=False))
