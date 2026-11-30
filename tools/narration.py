"""ליבת הקריינות של הגשר (יקיר 28.11): הגדרות אחת (agent/narration.json), סדר עדיפויות של מנועי הקראה, קריינויות (תבניות עם משתנים), יומן שימוש,
והשמעה בטלפון. הדשבורד (לשונית "קריינות"), המריע (phone_announcer.py), שרת ההקראה (tts_server.py) והארגז (runbooks) משתמשים כולם בקובץ הזה: מקור אחד.

עיקרון: כל קריינות היא כלי. אחרי השימוש הראשון נרשמת לה פעולה בארגז ("הקראה-<שם>"), והיא מרכיבה את הטקסט מחדש בכל הפעלה
מהנתונים של אותו רגע (תאריך, שעה, מספרים), ולכן לא משמיעה טקסט ישן. ביומן (narration_log.jsonl) נשמרים הטקסט, המנוע והקול של כל הקראה;
האודיו עצמו במטמון (Y:/YB-bridge-memory/tts-cache) ולכן טקסט שחוזר לא מוקרא שוב ולא צורך מכסה.

בזמן הקראה בטלפון (יקיר 29.11): ווליום-למעלה מוחזק ~1 שנ' = ביטול ההקראה והתור; ווליום-למטה = עצירה, ולחיצה נוספת = המשך (האזנה ל-getevent דרך ADB).

    python tools/pyenv.py run tools/narration.py state         הגדרות, סדר מנועים והקראות אחרונות (JSON)
    python tools/pyenv.py run tools/narration.py render "<תבנית>"   מרכיב תבנית עם משתנים לטקסט של עכשיו"""
import datetime as dt
import json
import os
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
CFG = ROOT + "/agent/narration.json"
LOG = ROOT + "/agent/home/context/narration_log.jsonl"
INBOX = ROOT + "/agent/inbox.db"
MSGDB = ROOT + "/whatsapp-bridge/store/messages.db"
SECRETS = ROOT + "/secrets"

# מנועי הקראה: מזהה, שם, איפה נרשמים, איזה קובץ מפתח נדרש (None = בלי מפתח), האם ענן. הסדר כאן הוא ברירת המחדל של סדר העדיפויות.
ENGINES = [
    {"id": "gemini", "label": "גמיני (4 דגמים, לכל אחד מכסה חינמית משלו)", "key": "gemini-tts.key", "cloud": True, "signup": ""},
    {"id": "edge", "label": "Edge: קול עצבי עברי חינמי (הילה / אברי)", "key": None, "cloud": True, "signup": ""},
    {"id": "piper", "label": "Piper: מקומי לגמרי (noa)", "key": None, "cloud": False, "signup": ""},
    {"id": "google", "label": "Google Cloud WaveNet (מיליון תווים חינם בחודש)", "key": "google-tts.key", "cloud": True,
     "signup": "https://console.cloud.google.com/apis/library/texttospeech.googleapis.com"},
    {"id": "azure", "label": "Azure Speech (חצי מיליון תווים חינם בחודש)", "key": "azure-speech.key", "cloud": True,
     "signup": "https://portal.azure.com/#create/Microsoft.CognitiveServicesSpeechServices"},
    {"id": "elevenlabs", "label": "ElevenLabs (10,000 תווים חינם בחודש)", "key": "elevenlabs.key", "cloud": True, "signup": "https://elevenlabs.io/sign-up"},
]
DEFAULT_ORDER = ["gemini", "edge", "piper", "google", "azure", "elevenlabs"]
ENABLED_BY_DEFAULT = {"gemini", "edge", "piper"}  # השאר מופעלים אוטומטית רק כשיש להם מפתח

DEFAULT = {
    "order": DEFAULT_ORDER, "disabled": [],
    "voices": {"gemini": "Kore", "edge": "he-IL-HilaNeural", "google": "he-IL-Wavenet-A", "azure": "he-IL-HilaNeural", "elevenlabs": "21m00Tcm4TlvDq8ikWAM"},
    # המריע: ברירות המחדל של יקיר 28.11 (כל 20 דקות רק אם יש חדש שלא נפתח, עוצמה 10, בשעות שקט שקט וההתראות הדחופות בצלצול הרגיל)
    "enabled": True, "volume": 10, "min_interval_min": 20, "check_every_min": 5, "quiet": "23:00-07:00",
    "announce": {"mail_personal": True, "mail_work": True, "whatsapp_important": True, "whatsapp_keywords": True, "alerts": True, "sms": False},
    "player": {"mode": "adb"},  # adb = השמעה ב-ADB (היסטוריה בווקמן); player = הנגן בטלפון משמיע (tools/walkman.py)
    "hourly": {"enabled": True, "from": 5, "to": 17},  # השעה העגולה בקול, כל יום (יקיר 28.11)
    "keywords": [], "mention_names": ["יקיר"], "template_open": "יקיר, ", "last_ts": "", "last_at": "",
    "narrations": {
        "announcer": {"title": "מריע ההודעות החדשות", "kind": "dynamic", "template": "", "engine": "", "voice": "", "volume": None, "enabled": True},
        "hourly-time": {"title": "השעה העגולה", "kind": "template", "template": "השעה {hour}.", "engine": "", "voice": "", "volume": None, "enabled": True},
        "date-time": {"title": "מה התאריך והשעה", "kind": "template", "template": "היום יום {weekday}, {date}, והשעה {time}.", "engine": "", "voice": "", "volume": None, "enabled": True},
    },
}


# ---------- הגדרות ----------
def load():
    c = json.loads(json.dumps(DEFAULT))
    try:
        d = json.load(open(CFG, encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    for k, v in d.items():
        if isinstance(v, dict) and isinstance(c.get(k), dict):
            c[k] = {**c[k], **v}
        else:
            c[k] = v
    for e in DEFAULT_ORDER:  # מנוע חדש שנוסף בקוד מופיע בסוף הסדר
        if e not in c["order"]:
            c["order"].append(e)
    return c


def save(c):
    tmp = CFG + ".tmp"
    json.dump(c, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    os.replace(tmp, CFG)


def patch(changes):
    """שינוי חלקי מהממשק; רק מפתחות מוכרים. מחזיר את ההגדרות החדשות."""
    c = load()
    ok = {"order", "disabled", "voices", "enabled", "volume", "min_interval_min", "check_every_min", "quiet", "announce", "keywords", "mention_names", "template_open", "hourly", "player"}
    for k, v in (changes or {}).items():
        if k not in ok:
            continue
        if k == "order":
            v = [e for e in v if e in DEFAULT_ORDER] + [e for e in DEFAULT_ORDER if e not in v]
        if k == "volume":
            v = max(0, min(15, int(v)))
        if k in ("min_interval_min", "check_every_min"):
            v = max(1, int(v))
        c[k] = {**c[k], **v} if isinstance(v, dict) and isinstance(c.get(k), dict) else v
    save(c)
    return c


def has_key(eid):
    e = next((x for x in ENGINES if x["id"] == eid), None)
    if not e or not e["key"]:
        return True
    try:
        return bool(open(os.path.join(SECRETS, e["key"]), encoding="utf-8").read().strip())
    except OSError:
        return False


def engine_order(c=None):
    """הסדר בפועל: לפי העדיפויות שנבחרו, בלי מנועים כבויים ובלי כאלה שחסר להם מפתח."""
    c = c or load()
    return [e for e in c["order"] if e not in c["disabled"] and has_key(e)]


# ---------- משתנים בתבניות ----------
WEEKDAYS = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]


def variables():
    """הערכים של עכשיו; מחושבים מחדש בכל הפעלה (תאריך, שעה, ספירות)."""
    now = dt.datetime.now()
    from phone_announcer import gather  # נטען כאן כדי למנוע תלות מעגלית
    g = gather()
    v = {"date": now.strftime("%d.%m.%Y"), "time": now.strftime("%H:%M"), "weekday": WEEKDAYS[now.weekday()], "name": "יקיר",
         "hour": (now + dt.timedelta(minutes=30)).strftime("%H:00")}  # השעה העגולה הקרובה ביותר (גם אם ההפעלה התעכבה דקה)
    v.update({k: val for k, val in g.items() if not k.startswith("_")})
    return v


def render(template, v=None):
    v = v or variables()
    out = template
    for k, val in v.items():
        out = out.replace("{" + str(k) + "}", str(val))
    if "{" in out and "}" in out:
        import re
        missing = re.findall(r"\{(\w+)\}", out)
        if missing:
            raise ValueError("משתנה לא מוכר בתבנית: " + ", ".join(missing) + "; הזמינים: " + ", ".join(sorted(v)))
    return out


# ---------- הכרזת מייל: לכל היותר פעם ב-12 שעות (יקיר 29.11) ----------
MAIL_STATE = ROOT + "/agent/mail_voice_state.json"
MAIL_EVERY_H = 12


def mail_voice_allowed(now=None):
    """מייל מוכרז בקול לכל היותר פעם ב-MAIL_EVERY_H שעות, בכל הערוצים (המריע ותקציר ההתראות של הטלפון). ההתראה הרגילה של הטלפון ממשיכה לצלצל."""
    try:
        last = json.load(open(MAIL_STATE, encoding="utf-8")).get("last")
        return not last or ((now or dt.datetime.now()) - dt.datetime.fromisoformat(last)).total_seconds() >= MAIL_EVERY_H * 3600
    except (OSError, ValueError):
        return True


def mail_voice_mark(now=None):
    try:
        with open(MAIL_STATE, "w", encoding="utf-8") as f:
            json.dump({"last": (now or dt.datetime.now()).isoformat(timespec="seconds")}, f)
    except OSError:
        pass


# ---------- יומן וארגז ----------
def log_use(nid, text, engine, voice="", where="", ok=True):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": dt.datetime.now().isoformat(timespec="seconds"), "id": nid, "text": text, "engine": engine, "voice": voice, "where": where, "ok": ok}, ensure_ascii=False) + "\n")
    except OSError:
        pass
    ensure_runbook(nid)


def history(n=20):
    try:
        rows = [json.loads(x) for x in open(LOG, encoding="utf-8")]
    except (OSError, ValueError):
        rows = []
    return rows[-n:][::-1]


def ensure_runbook(nid):
    """הפעלה ראשונה של קריינות יוצרת לה פעולה בארגז (כמו אוטומציה): מריצה אותה מחדש ומרכיבה את הטקסט מהנתונים של עכשיו."""
    try:
        import re
        rid = "narration-" + re.sub(r"[^a-z0-9]+", "-", str(nid).lower()).strip("-")
        p = ROOT + "/agent/home/context/runbooks.json"
        rb = json.load(open(p, encoding="utf-8"))
        if rid == "narration-" or any(r["id"] == rid for r in rb["runbooks"]):
            return
        n = load()["narrations"].get(nid)
        if not n:  # ניסוי חופשי והגלגל אינם קריינות עם שם: אין להם פעולה בארגז
            return
        rb["runbooks"].append({"id": rid, "title": f"הקראה: {n.get('title', nid)}", "task": "להשמיע את הקריינות הזו עכשיו בטלפון; הטקסט מורכב מחדש מהנתונים של הרגע, לא מהקלטה ישנה",
                               "command": f"phone_announcer.py run {nid}", "where": "tools/phone_announcer.py run → tools/narration.py", "level": "act",
                               "notes": "נוצר אוטומטית אחרי ההקראה הראשונה. משמיע בטלפון בעוצמה שהוגדרה בלשונית קריינות. לשינוי תבנית, מנוע וקול: דשבורד ← הגדרות ← קריינות.",
                               "exec": {"argv": ["{python}", "{root}/tools/phone_announcer.py", "run", str(nid)], "timeout": 180}, "updated": dt.datetime.now().strftime("%Y-%m-%d %H:%M")})
        json.dump(rb, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    except Exception:  # noqa: BLE001
        pass


# ---------- הקראה והשמעה ----------
def synth(text, engine=None, voice=None, out=None):
    """(נתיב קובץ ogg, שם המנוע שהצליח). עובר דרך שרת ההקראה; voice רק למנוע הנבחר."""
    import tts_server
    return tts_server.say(text, engine or None, out or os.path.join(os.environ.get("TEMP", "/tmp"), "bridge-narration.ogg"), voice or None)


def _vol_get(pa):
    try:
        rc, o = pa.adb("shell", "media volume --stream 3 --get", timeout=15)
        import re
        m = re.search(r"volume is (\d+)", o or "")
        return int(m.group(1)) if m else None
    except Exception:  # noqa: BLE001
        return None


def _phone_lock(timeout=1200):
    """נעילה בין-תהליכית: הקראה אחת בכל רגע בטלפון (יקיר 29.11: הקראה שנייה דרסה את הקובץ והפסיקה את הראשונה באמצע מילה). מחזיר ידית או None."""
    import msvcrt
    f = open(os.path.join(os.environ.get("TEMP", "/tmp"), "bridge-phone-play.lock"), "a+")
    end = time.time() + timeout
    while True:
        try:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            return f
        except OSError:
            if time.time() > end:
                f.close()
                return None
            time.sleep(0.5)


SPEAK = os.path.join(os.environ.get("TEMP", "/tmp"), "bridge-phone-speaking.flag")


def _speaking(on):
    """סימון "מקריא עכשיו" (speaking_now). הקלטת הרקע כבר לא נעצרת בזמן הקראה (יקיר 29.11): היא מסננת את ההקראה כהד לפי _echo."""
    try:
        with open(SPEAK, "w") as f:
            f.write("1" if on else "0")
    except OSError:
        pass


def speaking_now():
    try:
        age = time.time() - os.path.getmtime(SPEAK)
        with open(SPEAK) as f:
            on = f.read().strip() == "1"
    except OSError:
        return False
    return (on and age < 600) or age < 8


def _phone_unlock(f):
    import msvcrt
    try:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        pass
    f.close()


def _wait_played(pa, est, limit=180, ctl=None):
    """מחכה שההשמעה בטלפון תיגמר (termux-media-player info). מחזיר True אם הנגן נצפה במצב Playing (יקיר 29.11: ההקראה נרשמה כהצלחה גם כשלא הושמעה
    כלום כשהטלפון נעול); False אם לא נצפה אף פעם; None אם אי אפשר לדעת (אין מענה), ואז מחכים לפי הערכת האורך."""
    end = time.time() + min(limit, est + 20)
    seen = False
    while time.time() < end:
        if ctl and ctl.get("cancel"):
            return True
        try:
            rc, o = pa.termux("termux-media-player info", timeout=20)
        except Exception:  # noqa: BLE001
            time.sleep(est)
            return True if seen else None
        if rc == 0 and o:
            if "Playing" in o or "Paused" in o:
                seen = True
                if "Paused" in o:
                    end += 1.3  # השהיה בכפתור הווליום לא נחשבת לזמן ההשמעה
            elif seen or "No track" in o:
                return seen if (seen or est > 6) else None  # קטע קצר נגמר לפני הדגימה הראשונה: אי אפשר להכריע
        time.sleep(1)
    return seen


PHONE_CACHE = "/sdcard/Download/bridge-tts-cache"  # מטמון הקראות בטלפון (יקיר 29.11): הקראה שחוזרת לא נדחפת שוב, רק מושמעת
PHONE_CACHE_DAYS = 30
STALE_WAIT = 90  # שניות המתנה מקסימליות בתור ההקראות לפני שההקראה נחשבת ישנה


def _phone_cached(pa, path):
    """הנתיב בטלפון של הקובץ, לפי תוכנו. קיים שם כבר: בלי דחיפה. אחרת נדחף פעם אחת ונשאר לפעם הבאה. מחזיר (נתיב, היה במטמון)."""
    import hashlib
    with open(path, "rb") as f:
        key = hashlib.sha1(f.read()).hexdigest()[:20]
    remote = f"{PHONE_CACHE}/{key}.ogg"
    rc, o = pa.adb("shell", f"test -s {remote} && touch {remote} && echo hit", timeout=20)
    if "hit" in (o or ""):
        return remote, True
    pa.adb("shell", f"mkdir -p {PHONE_CACHE}; find {PHONE_CACHE} -name '*.ogg' -mtime +{PHONE_CACHE_DAYS} -delete", timeout=30)
    rc, _ = pa.adb("push", path, remote, timeout=60)
    return (remote if rc == 0 else None), False


def _start_play(pa, path, remote, ctl=None):
    if remote is None:
        return False
    rc2, _ = pa.termux(f"termux-media-player play {remote}")
    if rc2 != 0:
        return False
    est = max(4, os.path.getsize(path) / 3000)
    t = time.time()
    res = _wait_played(pa, est, ctl=ctl)
    # יקיר 29.11: ההקראה יצאה פעמיים בהפרש ~2 דקות — הדגימה פספסה את ה-Playing (קריאות termux איטיות) והניסיון החוזר השמיע שוב.
    # נגן שלא נצפה, אבל הזמן שחלף מכסה את אורך הקטע, נחשב כמי שהושמע; ניסיון חוזר רק לכישלון מהיר.
    return res is not False or (time.time() - t) >= est * 0.6


ECHO = ROOT + "/agent/phone_echo.json"


def _echo(text, start, end=None):
    """חלון ההקראה לשירות הקלטת הרקע (tools/phone_live.py): מה שהמיקרופון קלט בזמן הזה ותואם את הטקסט הוא הגשר עצמו ולא יקיר."""
    if not text:
        return
    try:
        try:
            rows = json.load(open(ECHO, encoding="utf-8"))
        except (OSError, ValueError):
            rows = []
        rows = [r for r in rows if r.get("start", 0) != start and (r.get("end") or start) > time.time() - 900][-30:]
        rows.append({"text": text, "start": start, "end": end})
        tmp = ECHO + ".tmp"
        json.dump(rows, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
        os.replace(tmp, ECHO)
    except OSError:
        pass


CANCEL_FILE = ROOT + "/agent/narration_cancel.json"
HOLD_CANCEL = 0.8   # שניות החזקת ווליום-למעלה שמבטלות את ההקראה (ואת מה שממתין אחריה בתור)
MAX_PAUSED = 600    # השהיה ארוכה מזה מבטלת את ההקראה


def cancelled_since(ts):
    try:
        return float(json.load(open(CANCEL_FILE, encoding="utf-8")).get("ts", 0)) > ts
    except (OSError, ValueError):
        return False


def _keys_watch(pa, ctl, volume):
    """כפתורי הווליום בטלפון בזמן הקראה (יקיר 29.11): ווליום-למעלה מוחזק = ביטול ההקראה וההמשך שבתור; ווליום-למטה = עצירה, ולחיצה נוספת = המשך.
    האזנה ל-getevent דרך ADB (עובד גם כשהמסך כבוי). מחזיר כשההקראה נגמרת (ctl['done'])."""
    import subprocess
    import threading
    import phone_sync
    cmd = [phone_sync.adb_exe()] + (["-s", pa.DEVICE] if pa.DEVICE else []) + ["shell", "getevent", "-l"]
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=pa.NO_WINDOW)
    except OSError:
        return
    timer = {"t": None}
    last = {"toggle": 0.0, "paused_at": 0.0}

    def do_cancel():
        ctl["cancel"] = True
        try:
            json.dump({"ts": time.time()}, open(CANCEL_FILE, "w", encoding="utf-8"))
        except OSError:
            pass
        pa.termux("termux-media-player stop")
        print("phone play: cancelled by volume-up hold", flush=True)

    def toggle():
        now = time.time()
        if now - last["toggle"] < 0.4:
            return
        last["toggle"] = now
        if ctl.get("paused"):
            pa.termux("termux-media-player play")
            ctl["paused"] = False
            if volume is not None:
                pa.adb("shell", f"cmd audio set-volume 3 {int(volume)}", timeout=20)
        else:
            pa.termux("termux-media-player pause")
            ctl["paused"] = True
            last["paused_at"] = now
        print("phone play:", "paused" if ctl["paused"] else "resumed", flush=True)

    def watchdog():
        while not ctl.get("done"):
            time.sleep(1)
            if ctl.get("paused") and time.time() - last["paused_at"] > MAX_PAUSED:
                do_cancel()
        proc.kill()

    threading.Thread(target=watchdog, daemon=True).start()
    try:
        for raw in iter(proc.stdout.readline, b""):
            line = raw.decode("utf-8", "replace")
            if "KEY_VOLUMEUP" in line:
                if "DOWN" in line:
                    timer["t"] = threading.Timer(HOLD_CANCEL, do_cancel)
                    timer["t"].start()
                elif "UP" in line and timer["t"]:
                    timer["t"].cancel()
            # ווליום-למטה כבר לא עוצר (יקיר 29.11: הוא משמש אותו לכוונון עוצמה); עצירה והמשך יהיו בנגן
            if ctl.get("done"):
                break
    finally:
        if timer["t"]:
            timer["t"].cancel()
        proc.kill()


def play_on_phone(path, volume=None, text=""):
    """דוחף את הקובץ לטלפון ומשמיע דרך Termux; העוצמה הקודמת חוזרת אחרי ההשמעה. הקראות מסודרות בתור (נעילה), כל אחת בקובץ משלה,
    והנעילה נשמרת עד שההשמעה נגמרת, כדי שהקראה חדשה לא תקטע את הקודמת. הצלחה נקבעת רק אם הנגן באמת התחיל להשמיע; נגן שלא התחיל
    (טלפון נעול ב-Doze) ← הדלקת מסך (בלי פתיחה) וניסיון נוסף."""
    import phone_access as pa
    t_wait = time.time()
    lk = _phone_lock()
    if lk is None:
        return False
    if cancelled_since(t_wait):  # בוטלה בכפתור הווליום בזמן שההקראה חיכתה בתור
        _phone_unlock(lk)
        print("phone play: dropped (cancelled while queued)", flush=True)
        return False
    if time.time() - t_wait > STALE_WAIT:  # יקיר 29.11: תור הקראות שהצטבר השמיע תשובות ישנות בזו אחר זו; הקראה שהתאחרה בתור נזרקת
        _phone_unlock(lk)
        print("phone play stale: dropped after", int(time.time() - t_wait), "s in queue", flush=True)
        return False
    try:  # בשיחת טלפון/ווצאפ ההקראה ממתינה בתור (יקיר 29.11) עד שהשיחה נגמרת, עד שעה
        import phone_audio
        end = time.time() + 3600
        while time.time() < end:
            mode, cs = phone_audio.audio_mode()
            if not (mode in ("IN_CALL", "IN_COMMUNICATION") or cs == 2):
                break
            time.sleep(10)
    except Exception:  # noqa: BLE001
        pass
    _speaking(True)
    ctl = {}
    raised = None  # (הווליום שהיה, הווליום שהוגדר): רק אם הוגבר בגלל ווליום נמוך
    try:
        # יקיר 29.11: הגשר לא משנה ווליום. רק אם הוא מתחת ל-MIN_VOLUME הוא מגביר להשמעה, אומר על זה משפט, ומחזיר למה שהיה (אלא אם יקיר שינה בינתיים)
        cur = _vol_get(pa)
        if cur is not None and cur < MIN_VOLUME:
            target = max(MIN_VOLUME, min(15, int(volume))) if volume is not None else MIN_VOLUME
            pa.adb("shell", f"cmd audio set-volume 3 {target}", timeout=20)
            raised = (cur, target)
        if raised:
            try:
                import tts_server
                low_path = os.path.join(os.environ.get("TEMP", "/tmp"), f"bridge-lowvol-{os.getpid()}.ogg")
                tts_server.say(LOW_VOLUME_TEXT, None, low_path)
                _play_file(pa, low_path, LOW_VOLUME_TEXT, ctl)
                try:
                    os.remove(low_path)
                except OSError:
                    pass
            except Exception as e:  # noqa: BLE001
                print("phone play: low-volume notice failed:", str(e)[:120], flush=True)
        ok = _play_file(pa, path, text, ctl)
        try:
            if raised and _vol_get(pa) == raised[1]:  # יקיר לא שינה בזמן ההשמעה: מחזירים
                pa.adb("shell", f"cmd audio set-volume 3 {raised[0]}", timeout=20)
        except Exception:  # noqa: BLE001
            pass
        return ok
    finally:
        ctl["done"] = True
        _speaking(False)
        _phone_unlock(lk)


MIN_VOLUME = 11
LOW_VOLUME_TEXT = "יקיר, הווליום של הטלפון נמוך. הגברתי אותו להודעה הזו, ואחזיר אותו אחריה."


def _play_file(pa, path, text, ctl):
    """דוחף (או לוקח מהמטמון בטלפון) ומשמיע; ניסיון נוסף אחרי הדלקת מסך אם הנגן לא התחיל. מחזיר הצלחה."""
    remote, hit = _phone_cached(pa, path)
    t0 = time.time()
    _echo(text, t0)
    import threading
    if not ctl.get("watching"):
        ctl["watching"] = True
        threading.Thread(target=_keys_watch, args=(pa, ctl, None), daemon=True).start()
    ok = _start_play(pa, path, remote, ctl)
    if ctl.get("cancel"):
        ok = True
    if not ok:
        pa.adb("shell", "input keyevent 224", timeout=20)
        pa.termux("termux-media-player stop")
        time.sleep(2)
        ok = _start_play(pa, path, remote, ctl)
    _echo(text, t0, time.time())
    print("phone play", "cache" if hit else "push", ok, flush=True)
    return ok


def state_summary():
    c = load()
    return {"order": engine_order(c), "config": {k: c[k] for k in ("order", "disabled", "voices", "volume", "quiet")}}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:] or ["state"]
    if a[0] == "state":
        print(json.dumps(state_summary(), ensure_ascii=False, indent=1))
    elif a[0] == "render":
        print(render(a[1]))
