"""מילת הפעלה בהקלטת הרקע (יקיר 29.11: "אני אומר ויויאן ואנחנו מתחילים שיחה, בלי לגעת בטלפון").

phone_audio.judge קורא לכאן אחרי כל תמלול של קטע מהמיקרופון. נמצאה המילה "ויויאן": מה שנאמר אחריה הוא פנייה ליקיר-הגשר.
הגשר מקריא מיד "קיבלתי, יקיר, המתן לתשובה" (מהמטמון, בלי מנוע הקראה), שולח את הפנייה כהודעה של יקיר בקבוצת הבקרה, והתשובה (עם שורת שאלה קצרה
ואז כל התשובה) מוקראת ברמקול הטלפון גם כשדחיפת התשובות כבויה (agent.run_command: הודעה שמזהה שלה מתחיל ב-voice-).
מאז 29.11 הזרם רציף (tools/phone_live.py): כל משפט מגיע ל-on_utterance לפי הסדר, והפנייה נשלחת ב-tick אחרי 4 שניות שקט. רק המיקרופון (יקיר), לא השמעת הטלפון;
הקראות הגשר עצמו (כולל אישור הקבלה, שמכיל את המילה) מסוננות כהד לפני שהן מגיעות לכאן.

    python tools/pyenv.py run tools/phone_wake.py test "<טקסט>"     מה היה מזוהה ומה הפנייה (בלי לשלוח)"""
import datetime as dt
import json
import os
import re
import sqlite3
import sys
import subprocess
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
import phone_audio  # noqa: E402
STATE = ROOT + "/agent/phone_wake.json"
AGENT_DB = ROOT + "/agent/agent.db"
CFG = ROOT + "/agent/config.json"
PENDING_SECONDS = 45
SILENCE = 4  # שניות שקט אחרי הפנייה = סיימתי לדבר (יקיר 29.11)
WAKE_GROUP = "120363412177199876@g.us"
ACK = "ויויאן קיבלה את ההודעה. אנא המתן, התשובה תגיע כשתהיה מוכנה."
# נמדד 29.11 בהקלטות: Whisper מתמלל גם ויביאן / ויואין / ויוען / רוויביאם (15.11 29.11). התמלול של "ויויאן" משתנה: ויויאן / וויויאן / ויוויאן / ויויין / וִיוִיאן / Vivian / Vivienne
# יקיר 29.11: גם "ויוי ויוי" (פעמיים ברצף; "ויוי" לבד לא מפעיל) ו"וי וי וי וי" — מילה שלא אומרים ביום-יום
_VV = r"(?:ו{1,2}י{1,2}ו{1,2}י{1,2}|וי\s+וי)"
WAKE2 = re.compile(r"(?<![\w֐-׿])" + _VV + r"[\s,.\-]+" + _VV + r"(?![\w֐-׿])")
WAKE = re.compile(r"(?<![\w\u0590-\u05ff])(?:ר?ו{1,2}י{1,2}ו{1,2}י{1,2}[אע]?[ןנם]|ר?ו{1,2}[יו]{1,2}[בו]?[יו]?[אע][יו]?[ןנם])(?![\w\u0590-\u05ff])|vivi?e?nn?e?|vivian", re.I)


def _strip_marks(t):
    return re.sub(r"[\u0591-\u05c7]", "", t or "")


def detect(text):
    """(נמצאה מילת הפעלה, הפנייה שאחריה)."""
    t = _strip_marks(text)
    m = WAKE.search(t)
    m2 = WAKE2.search(t)
    if m2 and (not m or m2.start() < m.start()):
        m = m2
    if not m:
        return False, ""
    return True, t[m.end():].strip(" ,.:;!?-–\"'")


def _load():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(s):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False)


def enabled():
    try:
        with open(CFG, encoding="utf-8") as f:
            return bool((json.load(f).get("phone_audio") or {}).get("wake", True))
    except (OSError, ValueError):
        return True


def _ack():
    try:
        import phone_push
        r = phone_push.say(ACK, "wake-ack")
        print("wake ack", r, flush=True)
    except Exception as e:  # noqa: BLE001
        print("wake ack failed", type(e).__name__, str(e)[:100], flush=True)


def submit(text):
    """הפנייה נכנסת כהודעה של יקיר בקבוצת הבקרה (כמו הודעה מהלוח: נענית גם בווצאפ)."""
    cfg = json.load(open(CFG, encoding="utf-8"))
    # יקיר 29.11: כל פנייה לויויאן מתומללת ומעובדת בקבוצה של ויויאן ("גשר ויוי", הקבוצה היחידה עם השם בגשר); הגדרה: phone_audio.wake_group
    chat = (cfg.get("phone_audio") or {}).get("wake_group") or WAKE_GROUP
    now = dt.datetime.now()
    con = sqlite3.connect(AGENT_DB, timeout=30)
    try:
        con.execute("INSERT INTO local_messages (chat, at, role, text, files) VALUES (?, ?, 'me', ?, '[]')", (chat, now.isoformat(timespec="seconds"), "🎙️ " + text))
        con.execute("INSERT INTO commands (msg_id, text, at, chat_jid, source, sync) VALUES (?, ?, ?, ?, 'pc', 1)",
                    (f"voice-{int(now.timestamp() * 1000)}", text, now.strftime("%Y-%m-%d %H:%M"), chat))
        con.commit()
    finally:
        con.close()


def _clip(audio, items, text, sr):
    """יקיר 29.11 (#59): הקטע שבו נאמרה מילת ההפעלה, כדי ללמוד איך בדיוק קוראים לה. הפריט שהמילה נמצאה בו ± חצי שנייה (ברירת מחדל: 4 השניות הראשונות)."""
    a, b = 0.0, 4.0
    for it in items or []:
        if detect(it.get("text", ""))[0]:
            a, b = max(0.0, it["start"] - 0.5), it["end"] + 0.5
            break
    return audio[int(a * sr):int(min(b, a + 8) * sr)]


def post_clip(audio, items, text, sr=16000):
    """שולח ללוג הגשר (ברקע, בלי טיוטה) הקלטה קצרה עם המילה שהפעילה את ויויאן, והתמלול שלה. כשל לא עוצר את הפנייה."""
    import tempfile
    import threading
    import phone_packs

    def _run():
        try:
            clip = _clip(audio, items, text, sr)
            pcm = (clip.clip(-1, 1) * 32767).astype("<i2").tobytes()
            d = tempfile.mkdtemp(prefix="wake-")
            ogg = os.path.join(d, "wake.ogg")
            subprocess.run([phone_audio.FFMPEG, "-v", "error", "-y", "-f", "s16le", "-ar", str(sr), "-ac", "1", "-i", "-", "-c:a", "libopus", "-b:a", "24k", ogg],
                           input=pcm, creationflags=0x08000000, timeout=60)
            jid = phone_packs._log_group()
            if not jid:
                return
            txt = os.path.join(d, "wake.txt")
            open(txt, "w", encoding="utf-8").write("🎙️ מילת הפעלה זוהתה: «" + text.strip()[:200] + "»")
            venv = ROOT + "/agent/.venv/Scripts/python.exe"
            subprocess.run([venv if os.path.exists(venv) else sys.executable, "-X", "utf8", ROOT + "/tools/wa_send.py", jid, txt, ogg],
                           capture_output=True, timeout=120, creationflags=0x08000000)
        except Exception as e:  # noqa: BLE001
            print("wake clip failed", type(e).__name__, str(e)[:100], flush=True)
    threading.Thread(target=_run, daemon=True).start()


def on_utterance(text, audio=None, items=None):
    """נקרא מ-phone_live אחרי כל משפט מהמיקרופון, לפי הסדר (תהליכון אחד, בלי מרוץ בין קטעים). מילת ההפעלה פותחת פנייה;
    משפטים שאחריה נצברים אליה עד PENDING_SECONDS. מחזיר None / 'pending'. השליחה עצמה ב-tick, אחרי SILENCE שניות שקט."""
    if not enabled():
        return None
    st = _load()
    now = time.time()
    text = _strip_marks(text).strip()
    if not text:
        return None
    if st.get("pending_until", 0) > now:
        cmd = (st.get("cmd", "") + " " + text).strip()
    else:
        found, cmd = detect(text)
        if not found:
            return None
    fresh = st.get("pending_until", 0) <= now
    _save({"pending_until": now + PENDING_SECONDS, "cmd": cmd})
    if fresh and audio is not None:
        post_clip(audio, items, text)
    return "pending"


def tick(silence):
    """נקרא מ-phone_live כשאין משפט שממתין לתמלול. silence = שניות מאז סוף הדיבור האחרון. פנייה עם שתי מילים לפחות ו-SILENCE שניות
    שקט נשלחת; פנייה שפג זמנה בלי תוכן נמחקת. מחזיר None / 'sent' / 'expired'."""
    st = _load()
    if not st:
        return None
    if len(st.get("cmd", "").split()) >= 2 and silence >= SILENCE:
        return _send(st["cmd"])
    if st.get("pending_until", 0) <= time.time():
        _save({})
        return "expired"
    return None


def _send(cmd):
    _save({})
    _ack()
    submit(cmd)
    return "sent"


def latency(limit=10):
    """יקיר 29.11: כמה זמן עבר מהרגע שהפנייה נשלחה (מזהה voice-<ms>) ועד שהתשובה נרשמה (commands.answered)."""
    con = sqlite3.connect("file:" + AGENT_DB + "?mode=ro", uri=True)
    for mid, text, ans, st in con.execute("SELECT msg_id, text, answered, status FROM commands WHERE msg_id LIKE 'voice-%' ORDER BY id DESC LIMIT ?", (limit,)):
        sent = dt.datetime.fromtimestamp(int(mid.split("-")[1]) / 1000)
        took = (dt.datetime.fromisoformat(ans) - sent).total_seconds() if ans else None
        print(sent.strftime("%d.%m %H:%M:%S"), st, f"{took:.0f}s" if took is not None else "עדיין בלי תשובה", "|", text[:60])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1 and sys.argv[1] == "latency":
        latency()
    elif len(sys.argv) > 2 and sys.argv[1] == "test":
        print(detect(" ".join(sys.argv[2:])))
    else:
        print(__doc__)
