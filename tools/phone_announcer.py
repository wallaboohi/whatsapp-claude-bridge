"""המריע הקולי של הגשר בטלפון (יקיר 28.11: "שהיא תהיה המריעה שלי בפלאפון ותגיד לי מה קורה: יקיר, יש לך X מיילים בג'ימייל הפרטי, X בעבודה, X הודעות ווצאפ חשובות ממתינות").
קוד בלבד, בלי בינה לקביעת מה להכריז; הקול מגיע משרת ההקראה (tools/tts_server.py: גמיני עם מעבר בין דגמים, אחריו Edge, אחריו Piper מקומי) והשמעה בטלפון דרך Termux.

מקורות ההכרזה (כולם כבר קיימים בגשר, לא נבנה מחדש): agent/inbox.db (יומן ההודעות הנכנסות: מייל פרטי, מייל עבודה, ווצאפ, SMS, שיחות),
רשימת האנשים החשובים (tools/identity.py, אחת לכל ההתראות), התראות מהקלטות (tools/phone_packs.py). "חשוב" בווצאפ = מאדם מהרשימה הזו.
כללים: רק מה שחדש מאז ההכרזה הקודמת; שעות שקט (push_quiet בהגדרות); לא בזמן שיחה; לא יותר מפעם בכמה דקות; עוצמה מוגדרת; אין מה להכריז: שקט.
ההגדרות ב-agent/narration.json ונערכות בעורף הכלים (לשונית קריינות).

    python tools/pyenv.py run tools/phone_announcer.py status          מה חדש עכשיו ומה הייתי מכריז
    python tools/pyenv.py run tools/phone_announcer.py announce        מכריז אם יש מה ובתנאים (שעות שקט, שיחה, מרווח)
    python tools/pyenv.py run tools/phone_announcer.py announce --force  מכריז עכשיו בלי תנאים
    python tools/pyenv.py run tools/phone_announcer.py test "<טקסט>"    משמיע טקסט חופשי בטלפון
    python tools/pyenv.py run tools/phone_announcer.py loop            בודק כל כמה דקות (להרצה ברקע)"""
import datetime as dt
import json
import os
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
CFG = ROOT + "/agent/narration.json"
INBOX = ROOT + "/agent/inbox.db"
DEFAULT = {"enabled": True, "volume": 7, "min_interval_min": 20, "check_every_min": 5, "quiet": "23:00-07:00",
           "announce": {"mail_personal": True, "mail_work": True, "whatsapp_important": True, "alerts": True, "sms": False},
           "engine": "", "last_ts": "", "last_at": "", "template_open": "יקיר, "}


def conf():
    c = dict(DEFAULT)
    try:
        c.update(json.load(open(CFG, encoding="utf-8")))
    except (OSError, ValueError):
        pass
    c["announce"] = {**DEFAULT["announce"], **c.get("announce", {})}
    return c


def save(c):
    tmp = CFG + ".tmp"
    json.dump(c, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    os.replace(tmp, CFG)


def _since(c):
    return c.get("last_ts") or (dt.datetime.now() - dt.timedelta(hours=3)).isoformat(timespec="seconds")


def gather(c=None):
    """מה חדש מאז ההכרזה הקודמת: מספרים בלבד (בלי תוכן הודעות)."""
    c = c or conf()
    a = c["announce"]
    since = _since(c)
    db = sqlite3.connect(INBOX)
    q = lambda ch: db.execute("SELECT COUNT(*) FROM events WHERE channel = ? AND direction = 'in' AND ts > ?", (ch, since)).fetchone()[0]
    out = {"mail_personal": q("mail:personal") if a["mail_personal"] else 0, "mail_work": q("mail:work") if a["mail_work"] else 0, "sms": q("sms") if a["sms"] else 0,
           "whatsapp_important": 0, "alerts": 0}
    if a["whatsapp_important"]:
        try:
            import identity
            people = identity.important()
            rows = db.execute("SELECT who FROM events WHERE channel = 'whatsapp' AND direction = 'in' AND ts > ?", (since,)).fetchall()
            out["whatsapp_important"] = sum(1 for (w,) in rows if w and identity.is_important(w, people))
        except Exception:  # noqa: BLE001
            pass
    if a["alerts"]:
        try:
            import phone_packs
            pc = phone_packs.con()
            out["alerts"] = pc.execute("SELECT COUNT(*) FROM pack WHERE alert = 1 AND alerted = 0 AND created > ?", (since,)).fetchone()[0]
        except Exception:  # noqa: BLE001
            pass
    out["_since"] = since
    return out


def _n(n, one, many):
    return one if n == 1 else f"{n} {many}"


def compose(g, c=None):
    c = c or conf()
    parts = []
    if g["mail_personal"]:
        parts.append(_n(g["mail_personal"], "מייל חדש אחד בג'ימייל הפרטי", "מיילים חדשים בג'ימייל הפרטי"))
    if g["mail_work"]:
        parts.append(_n(g["mail_work"], "מייל חדש אחד בג'ימייל של העבודה", "מיילים חדשים בג'ימייל של העבודה"))
    if g["whatsapp_important"]:
        parts.append(_n(g["whatsapp_important"], "הודעת ווצאפ חשובה אחת ממתינה", "הודעות ווצאפ חשובות ממתינות"))
    if g["sms"]:
        parts.append(_n(g["sms"], "הודעת SMS אחת", "הודעות SMS"))
    if g["alerts"]:
        parts.append(_n(g["alerts"], "התראה אחת מההקלטות", "התראות מההקלטות"))
    if not parts:
        return ""
    return c["template_open"] + "יש לך " + ", ".join(parts[:-1]) + (" ו" if len(parts) > 1 else "") + parts[-1] + "."


def _quiet(c, now=None):
    q = c.get("quiet") or ""
    if "-" not in q:
        return False
    a, b = q.split("-", 1)
    hm = (now or dt.datetime.now()).strftime("%H:%M")
    return (a <= hm < b) if a <= b else (hm >= a or hm < b)


def play(text, volume=None, engine=None):
    """קול משרת ההקראה, והשמעה בטלפון. מחזיר (מנוע, הצלחה)."""
    import subprocess
    import tempfile
    import tts_server
    import phone_access as pa
    out = os.path.join(tempfile.gettempdir(), "bridge-announce.ogg")
    eng = tts_server.say(text, engine or None, out)
    if volume is not None:
        pa.adb("shell", f"cmd audio set-volume 3 {int(volume)}", timeout=20)
    rc, _ = pa.adb("push", out, "/sdcard/Download/bridge-announce.ogg", timeout=60)
    rc2, o = pa.termux("termux-media-player play /sdcard/Download/bridge-announce.ogg")
    return eng, rc == 0 and rc2 == 0


def announce(force=False):
    c = conf()
    now = dt.datetime.now()
    if not force:
        if not c["enabled"]:
            return {"ok": False, "why": "כבוי בהגדרות"}
        if _quiet(c, now):
            return {"ok": False, "why": "שעות שקט"}
        if c["last_at"] and (now - dt.datetime.fromisoformat(c["last_at"])).total_seconds() < c["min_interval_min"] * 60:
            return {"ok": False, "why": "עוד לא עבר המרווח מההכרזה הקודמת"}
        try:
            import phone_audio
            mode, cs = phone_audio.audio_mode()
            if mode in ("IN_CALL", "IN_COMMUNICATION") or cs == 2:
                return {"ok": False, "why": "בשיחה"}
        except Exception:  # noqa: BLE001
            pass
    g = gather(c)
    text = compose(g, c)
    if not text:
        return {"ok": False, "why": "אין חדש להכריז", "counts": {k: v for k, v in g.items() if not k.startswith("_")}}
    eng, ok = play(text, c["volume"], c["engine"] or None)
    if ok:
        c["last_ts"], c["last_at"] = now.isoformat(timespec="seconds"), now.isoformat(timespec="seconds")
        save(c)
        try:  # התראות מההקלטות הוכרזו: לא מכריזים שוב
            import phone_packs
            pc = phone_packs.con()
            pc.execute("UPDATE pack SET alerted = 1 WHERE alert = 1")
            pc.commit()
        except Exception:  # noqa: BLE001
            pass
    return {"ok": ok, "engine": eng, "text": text}


def loop():
    while True:
        try:
            r = announce()
            if r.get("ok"):
                print(dt.datetime.now().strftime("%H:%M"), "הוכרז:", r["text"], "|", r["engine"], flush=True)
        except Exception as e:  # noqa: BLE001
            print("announcer error", type(e).__name__, str(e)[:100], flush=True)
        time.sleep(max(1, conf().get("check_every_min", 5)) * 60)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:] or ["status"]
    if a[0] == "status":
        c = conf()
        g = gather(c)
        print(json.dumps({"counts": {k: v for k, v in g.items() if not k.startswith("_")}, "since": g["_since"], "would_say": compose(g, c) or "(אין חדש)", "quiet_now": _quiet(c),
                          "enabled": c["enabled"]}, ensure_ascii=False, indent=1))
    elif a[0] == "announce":
        print(json.dumps(announce("--force" in a), ensure_ascii=False))
    elif a[0] == "test":
        print(play(a[1] if len(a) > 1 else "בדיקת מריע", conf()["volume"]))
    elif a[0] == "loop":
        loop()
