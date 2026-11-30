"""המריע הקולי של הגשר בטלפון (יקיר 28.11: "שהיא תהיה המריעה שלי בפלאפון: יקיר, יש לך X מיילים בג'ימייל הפרטי, X הודעות ווצאפ חשובות ממתינות").
קוד בלבד, בלי בינה: הקול משרת ההקראה (tools/tts_server.py, לפי סדר העדיפויות מלשונית קריינות), ההשמעה בטלפון דרך Termux (tools/narration.py).
כל ההגדרות ב-agent/narration.json ונערכות בדשבורד: הגדרות ← קריינות.

מה נספר ("חדש שלא נפתח ולא נראה על ידי", מאז ההכרזה הקודמת):
  מייל פרטי / עבודה   Gmail: is:unread בתיבה הראשית ממש עכשיו (מייל שנפתח לא נספר); אם החשבון לא מחובר: יומן ההודעות הנכנסות
  ווצאפ חשוב          הודעה מאדם מרשימת האנשים החשובים (tools/identity.py: מאגר הזהויות), או עם מילת מפתח, או שמזכירה את השם שלך; הודעה שכבר ענית בצ'אט שלה אחריה לא נספרת
  התראות הקלטות       packs עם alert (tools/phone_packs.py)
כללים: כל 20 דקות לכל היותר ורק אם יש חדש; בשעות שקט (23:00-07:00) שקט, והדחוף עובר דרך הצלצול הרגיל של הטלפון (push); לא בזמן שיחה.

    python tools/pyenv.py run tools/phone_announcer.py status             מה חדש עכשיו ומה היה נאמר
    python tools/pyenv.py run tools/phone_announcer.py announce [--force] מכריז אם יש חדש ובתנאים (--force: בלי תנאים)
    python tools/pyenv.py run tools/phone_announcer.py run <קריינות>       מפעיל קריינות לפי שם (טקסט מורכב מחדש מהנתונים של עכשיו)
    python tools/pyenv.py run tools/phone_announcer.py test "<טקסט>"       משמיע טקסט חופשי בטלפון"""
import datetime as dt
import json
import os
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
import narration as nr  # noqa: E402

INBOX = nr.INBOX
MSGDB = nr.MSGDB


def conf():
    return nr.load()


def _since(c):
    return c.get("last_ts") or (dt.datetime.now() - dt.timedelta(hours=3)).isoformat(timespec="seconds")


def _norm(ts):
    return str(ts)[:19].replace("T", " ")


def gmail_unread(account, since_iso):
    """כמה מיילים לא נפתחו בתיבה הראשית מאז הרגע הזה. None אם החשבון לא מחובר או שאי אפשר לשאול."""
    try:
        import gmail
        epoch = int(dt.datetime.fromisoformat(since_iso).timestamp())
        svc = gmail.service(account)
        r = svc.users().messages().list(userId="me", q=f"is:unread in:inbox category:primary after:{epoch}", maxResults=100).execute()
        return len(r.get("messages", []))
    except (Exception, SystemExit):  # noqa: BLE001
        return None


def whatsapp_matches(c, since):
    """הודעות ווצאפ חדשות שחשובות (אדם חשוב / מילת מפתח / אזכור) ועוד לא נראו: לא ענית בצ'אט שלהן אחריהן."""
    a = c["announce"]
    if not (a.get("whatsapp_important") or a.get("whatsapp_keywords")):
        return {"important": 0, "keywords": 0}
    people = []
    try:
        import identity
        people = identity.important()
    except Exception:  # noqa: BLE001
        identity = None
    words = [w.lower() for w in (c.get("keywords") or []) + (c.get("mention_names") or []) if w]
    db = sqlite3.connect(INBOX)
    rows = db.execute("SELECT ref, who, text, subject, ts FROM events WHERE channel = 'whatsapp' AND direction = 'in' AND ts > ?", (since,)).fetchall()
    try:
        md = sqlite3.connect("file:" + MSGDB + "?mode=ro", uri=True, timeout=10)
    except sqlite3.Error:
        md = None
    imp = kw = 0
    for ref, who, text, subject, ts in rows:
        chat = None
        if md:
            r = md.execute("SELECT chat_jid FROM messages WHERE id = ?", (ref,)).fetchone()
            chat = r[0] if r else None
            if chat and md.execute("SELECT 1 FROM messages WHERE chat_jid = ? AND is_from_me = 1 AND substr(timestamp, 1, 19) > ? LIMIT 1", (chat, _norm(ts))).fetchone():
                continue  # עניתי בצ'אט הזה אחרי ההודעה: נראתה
        low = f"{text or ''} {subject or ''}".lower()
        if a.get("whatsapp_important") and who and people and identity.is_important(who, people):
            imp += 1
        elif a.get("whatsapp_keywords") and words and any(w in low for w in words):
            kw += 1
    return {"important": imp, "keywords": kw}


def gather(c=None, since=None):
    """מה חדש מאז ההכרזה הקודמת: מספרים בלבד (בלי תוכן הודעות)."""
    c = c or conf()
    a = c["announce"]
    since = since or _since(c)
    db = sqlite3.connect(INBOX)
    cnt = lambda ch: db.execute("SELECT COUNT(*) FROM events WHERE channel = ? AND direction = 'in' AND ts > ?", (ch, since)).fetchone()[0]
    out = {"mail_personal": 0, "mail_work": 0, "sms": cnt("sms") if a.get("sms") else 0, "whatsapp_important": 0, "whatsapp_keywords": 0, "alerts": 0}
    for key, acc in (("mail_personal", "personal"), ("mail_work", "work")):
        if a.get(key):
            n = gmail_unread(acc, since)
            out[key] = n if n is not None else cnt("mail:" + acc)
    w = whatsapp_matches(c, since)
    out["whatsapp_important"], out["whatsapp_keywords"] = w["important"], w["keywords"]
    if a.get("alerts"):
        try:
            import phone_packs
            out["alerts"] = phone_packs.con().execute("SELECT COUNT(*) FROM pack WHERE alert = 1 AND alerted = 0").fetchone()[0]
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
        parts.append(_n(g["mail_personal"], "מייל חדש אחד שלא נפתח בג'ימייל הפרטי", "מיילים חדשים שלא נפתחו בג'ימייל הפרטי"))
    if g["mail_work"]:
        parts.append(_n(g["mail_work"], "מייל חדש אחד שלא נפתח בג'ימייל של העבודה", "מיילים חדשים שלא נפתחו בג'ימייל של העבודה"))
    if g["whatsapp_important"]:
        parts.append(_n(g["whatsapp_important"], "הודעת ווצאפ חשובה אחת ממתינה", "הודעות ווצאפ חשובות ממתינות"))
    if g.get("whatsapp_keywords"):
        parts.append(_n(g["whatsapp_keywords"], "הודעה אחת עם מילת מפתח או אזכור", "הודעות עם מילת מפתח או אזכור"))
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


def play(text, volume=None, engine=None, voice=None, nid="free"):
    """הקול משרת ההקראה, השמעה בטלפון, ורישום ביומן (שיוצר פעולה בארגז בשימוש הראשון). מחזיר (מנוע, הצלחה)."""
    import tempfile
    out = os.path.join(tempfile.gettempdir(), f"bridge-announce-{os.getpid()}-{int(time.time() * 1000)}.ogg")  # קובץ משלו לכל הקראה: בתור לא דורסים זה את זה
    eng = nr.synth(text, engine, voice, out)
    iid, where = None, "phone"
    try:  # הווקמן (tools/walkman.py): כל הקראה נכנסת לתור, גם כשההשמעה ב-ADB (היסטוריה); במצב "player" הנגן בטלפון משמיע ואין ADB
        import walkman
        iid = walkman.enqueue(out, nid, text)
        if walkman.mode() in ("player", "wa"):
            where = walkman.mode()
    except Exception as e:  # noqa: BLE001
        print("walkman enqueue failed:", str(e)[:120], flush=True)
    if where == "wa":  # יקיר 30.11: ווצאפ כערוץ מסירה; אם הטלפון לא אישר, חוזרים להשמעה ב-ADB כדי לא לאבד הקראה
        import wa_transport
        ok, why = wa_transport.deliver(out, iid)
        if not ok:
            print("wa transport failed:", why, flush=True)
            where = "phone"
            ok = nr.play_on_phone(out, volume, text)
        if ok and iid:
            walkman.set_status(iid, "played")
    elif where == "player":
        ok = True
    else:
        ok = nr.play_on_phone(out, volume, text)
        if ok and iid:
            walkman.set_status(iid, "played")
    nr.log_use(nid, text, eng, voice or "", where, ok)
    try:
        os.remove(out)
    except OSError:
        pass
    return eng, ok


def urgent_push(c, now):
    """שעות שקט (יקיר 28.11): אין הכרזה קולית. הדחוף (הודעה מאדם חשוב, מילת מפתח או אזכור, התראת הקלטה) עובר בצלצול הרגיל של הטלפון דרך מנגנון ה-push של הגשר
    (שורה מסוג fault: המנגנון היחיד שעובר בשעות שקט). לא יותר מפעם בכמה דקות, וכל הודעה מדווחת פעם אחת."""
    g = gather(c, c.get("last_urgent_at") or _since(c))  # מצביע נפרד לדחוף: כל דחוף מדווח פעם אחת בלילה
    n = g["whatsapp_important"] + g.get("whatsapp_keywords", 0) + g["alerts"]
    if not n:
        return {"ok": False, "why": "שעות שקט, ואין דחוף"}
    if c.get("last_urgent_at") and (now - dt.datetime.fromisoformat(c["last_urgent_at"])).total_seconds() < c["min_interval_min"] * 60:
        return {"ok": False, "why": "שעות שקט, דחוף כבר דווח לאחרונה"}
    parts = []
    if g["whatsapp_important"]:
        parts.append(f"{g['whatsapp_important']} מאנשים חשובים")
    if g.get("whatsapp_keywords"):
        parts.append(f"{g['whatsapp_keywords']} עם מילת מפתח או אזכור")
    if g["alerts"]:
        parts.append(f"{g['alerts']} התראות מההקלטות")
    text = "🔔 דחוף בלילה: " + ", ".join(parts)
    db = sqlite3.connect(ROOT + "/agent/agent.db", timeout=30)
    db.execute("INSERT INTO push_queue (created, chat, kind, text) VALUES (?, NULL, 'fault', ?)", (now.isoformat(timespec="seconds"), text))
    db.commit()
    db.close()
    c = conf()
    c["last_urgent_at"] = now.isoformat(timespec="seconds")  # בבוקר ההכרזה הרגילה תסכם הכל מאז ההכרזה הקודמת, כולל הדחוף
    nr.save(c)
    return {"ok": True, "pushed": text}


def announce(force=False):
    c = conf()
    now = dt.datetime.now()
    n = c["narrations"]["announcer"]
    if not force:
        if not c["enabled"] or not n.get("enabled", True):
            return {"ok": False, "why": "כבוי בהגדרות"}
        if _quiet(c, now):
            return urgent_push(c, now)
        # המרווח נמדד גם מניסיון שנכשל (יקיר 29.11: השמעה שנכשלה לא עודכנה, והמייל הוכרז שוב כל 5 דקות)
        last = max([x for x in (c.get("last_at"), c.get("last_try_at")) if x] or [""])
        if last and (now - dt.datetime.fromisoformat(last)).total_seconds() < c["min_interval_min"] * 60:
            return {"ok": False, "why": "עוד לא עבר המרווח מההכרזה הקודמת"}
        try:
            import phone_audio
            mode, cs = phone_audio.audio_mode()
            if mode in ("IN_CALL", "IN_COMMUNICATION") or cs == 2:
                return {"ok": False, "why": "בשיחה"}
        except Exception:  # noqa: BLE001
            pass
    g = gather(c)
    mail_said = False
    if g["mail_personal"] or g["mail_work"]:
        if force or nr.mail_voice_allowed(now):
            mail_said = True
        else:  # יקיר 29.11: מייל בקול פעם ב-12 שעות; בשאר הזמן לא נספר (ההתראה הרגילה של הטלפון מספיקה)
            g["mail_personal"] = g["mail_work"] = 0
    text = compose(g, c)
    if not text:
        return {"ok": False, "why": "אין חדש שלא נפתח", "counts": {k: v for k, v in g.items() if not k.startswith("_")}}
    vol = n.get("volume") if n.get("volume") is not None else c["volume"]
    c = conf()
    c["last_try_at"] = now.isoformat(timespec="seconds")
    nr.save(c)
    eng, ok = play(text, vol, n.get("engine") or None, n.get("voice") or None, "announcer")
    if ok:
        if mail_said:
            nr.mail_voice_mark(now)
        c = conf()
        c["last_ts"] = c["last_at"] = now.isoformat(timespec="seconds")
        nr.save(c)
        try:  # התראות מההקלטות הוכרזו: לא מכריזים שוב
            import phone_packs
            pc = phone_packs.con()
            pc.execute("UPDATE pack SET alerted = 1 WHERE alert = 1")
            pc.commit()
        except Exception:  # noqa: BLE001
            pass
    return {"ok": ok, "engine": eng, "text": text}


def run_narration(nid):
    """מפעיל קריינות לפי שם. דינמית (המריע): כמו announce --force. תבנית: מרכיבה מחדש מהמשתנים של עכשיו."""
    c = conf()
    n = c["narrations"].get(nid)
    if not n:
        return {"ok": False, "why": "אין קריינות בשם הזה: " + nid}
    if n.get("kind") == "dynamic":
        return announce(True)
    text = nr.render(n["template"])
    vol = n.get("volume") if n.get("volume") is not None else c["volume"]
    eng, ok = play(text, vol, n.get("engine") or None, n.get("voice") or None, nid)
    return {"ok": ok, "engine": eng, "text": text}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:] or ["status"]
    if a[0] == "status":
        c = conf()
        g = gather(c)
        print(json.dumps({"counts": {k: v for k, v in g.items() if not k.startswith("_")}, "since": g["_since"], "would_say": compose(g, c) or "(אין חדש שלא נפתח)",
                          "quiet_now": _quiet(c), "enabled": c["enabled"]}, ensure_ascii=False, indent=1))
    elif a[0] == "announce":
        print(json.dumps(announce("--force" in a), ensure_ascii=False))
    elif a[0] == "run" and len(a) > 1:
        print(json.dumps(run_narration(a[1]), ensure_ascii=False))
    elif a[0] == "test":
        c = conf()
        print(play(a[1] if len(a) > 1 else "בדיקת מריע", c["volume"], nid="test"))
