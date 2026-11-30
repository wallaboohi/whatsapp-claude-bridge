"""ה"ווקמן" של הגשר (יקיר 29.11: "נגן קטנטן לפלאפון: תור הודעות, שם שלהן ומאיזו שעה, סטופ/פליי, מרובע לאיפוס תור, הרצה קדימה, סרגל, שליטה").

ליבת הנתונים: כל הקראה שהגשר מפיק נכנסת לתור (agent/walkman/queue.json + קובץ שמע ליד), גם כשההשמעה בפועל נעשית ב-ADB: כך התור הוא גם היסטוריה
שאפשר לשמוע שוב. שרת הנגן (tools/walkman_server.py) מגיש את התור לדפדפן בטלפון.

מצבי מסירה (agent/narration.json, "player": {"mode": ...}):
  adb     ההשמעה בטלפון כמו קודם (Termux דרך ADB); התור נשמר להיסטוריה וההקראה מסומנת "הושמעה" כשהצליחה. ברירת מחדל.
  player  אין השמעה דרך ADB: ההקראה מחכה בתור והנגן בטלפון משמיע (שליטה מלאה, בלי ADB).
פריטים ישנים מ-RETAIN_DAYS ימים נמחקים (קבצי שמע בלבד מועברים לסל בתיקיית הנגן)."""
import datetime as dt
import json
import os
import re
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
DIR = ROOT + "/agent/walkman"
AUDIO = DIR + "/audio"
RECYCLE = DIR + "/_recycle"
QUEUE = DIR + "/queue.json"
RETAIN_DAYS = 7
MAX_ITEMS = 300

LABELS = {"announcer": "מריע ההודעות", "hourly-time": "השעה", "push": "תשובת הגשר", "push-notify": "התראות הטלפון", "wake-ack": "אישור", "date-time": "תאריך ושעה",
          "test": "בדיקה", "free": "הקראה"}


def _load():
    try:
        with open(QUEUE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def _save(items):
    os.makedirs(DIR, exist_ok=True)
    tmp = QUEUE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    os.replace(tmp, QUEUE)


class _Lock:
    """נעילת קובץ בין-תהליכית קצרה: המריע והשרת כותבים לאותו קובץ."""

    def __enter__(self):
        import msvcrt
        os.makedirs(DIR, exist_ok=True)
        self.f = open(DIR + "/.lock", "a+")
        end = time.time() + 15
        while True:
            try:
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
                return self
            except OSError:
                if time.time() > end:
                    break
                time.sleep(0.05)
        return self

    def __exit__(self, *a):
        import msvcrt
        try:
            self.f.seek(0)
            msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        self.f.close()


def title_for(nid, text):
    """שם קצר להקראה: לתשובת הגשר השאלה (הקטע שאחרי "שאלה:"), לשאר שם הסוג."""
    m = re.match(r"\s*שאלה:\s*(.+?)\.\s*תשובה:", text or "", re.S)
    if m:
        q = m.group(1).strip()
        return (q[:60] + "…") if len(q) > 60 else q
    base = LABELS.get(nid, str(nid))
    if nid in ("push-notify",):
        return base
    return base


def duration_of(path):
    try:
        import av
        with av.open(path) as c:
            return round(float(c.duration) / 1_000_000, 1) if c.duration else 0.0
    except Exception:  # noqa: BLE001
        return 0.0


def enqueue(audio_path, nid, text, status="new"):
    """מעתיק את הקובץ לתיקיית הנגן ורושם בתור. מחזיר את מזהה הפריט."""
    os.makedirs(AUDIO, exist_ok=True)
    iid = dt.datetime.now().strftime("%Y%m%d%H%M%S") + f"{int(time.time() * 1000) % 1000:03d}"
    dst = f"{AUDIO}/{iid}.ogg"
    shutil.copyfile(audio_path, dst)
    item = {"id": iid, "at": dt.datetime.now().isoformat(timespec="seconds"), "kind": nid, "title": title_for(nid, text), "source": LABELS.get(nid, nid),
            "text": text, "seconds": duration_of(dst), "status": status}
    with _Lock():
        items = _load()
        items.append(item)
        _save(prune(items))
    return iid


def set_status(iid, status):
    with _Lock():
        items = _load()
        for it in items:
            if it["id"] == iid:
                it["status"] = status
        _save(items)


def reset_queue():
    """ריבוע (איפוס): כל מה שממתין מסומן "בוטל" ונשאר בהיסטוריה."""
    with _Lock():
        items = _load()
        n = 0
        for it in items:
            if it["status"] == "new":
                it["status"] = "dismissed"
                n += 1
        _save(items)
    return n


def mode():
    try:
        with open(ROOT + "/agent/narration.json", encoding="utf-8") as f:
            return (json.load(f).get("player") or {}).get("mode", "adb")
    except (OSError, ValueError):
        return "adb"


def prune(items):
    cut = (dt.datetime.now() - dt.timedelta(days=RETAIN_DAYS)).isoformat(timespec="seconds")
    keep, drop = [], []
    for it in items:
        (drop if it["at"] < cut else keep).append(it)
    if len(keep) > MAX_ITEMS:
        drop += keep[:-MAX_ITEMS]
        keep = keep[-MAX_ITEMS:]
    if drop:
        os.makedirs(RECYCLE, exist_ok=True)
        for it in drop:
            p = f"{AUDIO}/{it['id']}.ogg"
            if os.path.exists(p):
                try:
                    shutil.move(p, f"{RECYCLE}/{it['id']}.ogg")
                except OSError:
                    pass
    return keep


def items():
    return _load()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:] or ["list"]
    if a[0] == "list":
        for it in _load()[-20:]:
            print(it["id"], it["status"], it["at"][11:16], f"{it['seconds']}s", it["title"])
    elif a[0] == "reset":
        print(reset_queue())
