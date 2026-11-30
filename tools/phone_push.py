"""מנגנון דחיפת תשובות לטלפון (יקיר 29.11.2026): תשובה של הבינה אליו, וגם תקציר של ההתראות שקופצות בטלפון, מושמעות ברמקול הטלפון
גם כשהמסך כבוי. קוד בלבד, בלי בינה. ההפעלה והכיבוי בפקודה /📣 (agent.py), הקול משרת ההקראה (tools/narration.py).

כללים:
  שעות פעילות 05:00-22:00 (agent/phone_push.json, "hours"); מחוץ להן אין הקראה (לא נשמר להמשך).
  הטלפון לא מחובר (adb לא עונה): אין הקראה, וקבוצת לוג הגשר מקבלת התראה אחת (לא יותר מפעם ב-30 דקות).
  מה מוקרא: שאלה ותשובה בלבד (לא הודעת התהליך); התראות הטלפון: ווצאפ, SMS, שיחה שלא נענתה, מייל ואפליקציות אחרות (חוץ ממערכת).

    python tools/pyenv.py run tools/phone_push.py say "<טקסט>"     משמיע (מכבד שעות וחיבור)
    python tools/pyenv.py run tools/phone_push.py notify [--dry]    סורק התראות חדשות בטלפון ומשמיע תקציר (--dry: מדפיס בלבד)
    python tools/pyenv.py run tools/phone_push.py status"""
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
CONF = ROOT + "/agent/phone_push.json"
STATE = ROOT + "/agent/phone_push_state.json"
DEFAULTS = {"hours": "05:00-22:00", "volume": None, "down_notice_min": 30, "max_items": 5, "answer_limit": 600}
# חבילות שההתראות שלהן לא מוקראות (מערכת, כלי הגשר, התראות קבועות)
IGNORE_PKG = ("android", "com.android.systemui", "com.termux", "com.tailscale.ipn", "moe.shizuku.privileged.api", "com.android.vending",
              "com.google.android.gms", "com.android.providers.downloads", "com.samsung.android", "com.miui", "com.xiaomi")
WA_PKG = ("com.whatsapp", "com.whatsapp.w4b")
SMS_PKG = ("com.google.android.apps.messaging", "com.android.mms", "com.samsung.android.messaging")
CALL_PKG = ("com.google.android.dialer", "com.android.dialer", "com.android.server.telecom", "com.samsung.android.dialer", "com.android.phone")
MAIL_PKG = ("com.google.android.gm",)


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return {**default, **json.load(f)} if isinstance(default, dict) else json.load(f)
    except (OSError, ValueError):
        return dict(default) if isinstance(default, dict) else default


def _save(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def conf():
    return _load(CONF, DEFAULTS)


def in_hours(now=None, c=None):
    a, b = (c or conf())["hours"].split("-", 1)
    hm = (now or dt.datetime.now()).strftime("%H:%M")
    return (a <= hm < b) if a <= b else (hm >= a or hm < b)


def phone_up():
    import phone_access as pa
    try:
        rc, o = pa.adb("shell", "echo ok", timeout=15)
        return rc == 0 and "ok" in (o or "")
    except Exception:  # noqa: BLE001
        return False


def _down_notice(c):
    """התראה אחת בלוג הגשר (הכלל מ-25.11: תקלת טלפון רק שם), לא יותר מפעם ב-down_notice_min דקות."""
    st = _load(STATE, {"seen": [], "last_down": ""})
    now = dt.datetime.now()
    if st.get("last_down") and (now - dt.datetime.fromisoformat(st["last_down"])).total_seconds() < c["down_notice_min"] * 60:
        return False
    import phone_packs
    ok = phone_packs.post("📱⚠️ *דחיפת תשובות:* הטלפון לא מחובר לגשר, ולכן לא בוצעה הקראה. חיבור לטלפון מנותק. הדלק Tailscale (או /טלפון בקבוצה).")
    if ok:
        st["last_down"] = now.isoformat(timespec="seconds")
        _save(STATE, st)
    return ok


def say(text, nid="push"):
    """משמיע בטלפון אם בשעות הפעילות והטלפון מחובר. מחזיר מילון עם ok ו-why."""
    c = conf()
    text = (text or "").strip()
    if not text:
        return {"ok": False, "why": "אין טקסט"}
    if not in_hours(c=c):
        return {"ok": False, "why": "מחוץ לשעות הפעילות " + c["hours"]}
    import walkman
    if walkman.mode() not in ("player", "wa") and not phone_up():  # במצב נגן אין צורך ב-ADB: הטלפון מושך מהשרת
        return {"ok": False, "why": "הטלפון לא מחובר", "notified": _down_notice(c)}
    import phone_announcer as pan
    import narration as nr
    vol = c["volume"] if c["volume"] is not None else nr.load().get("volume")
    eng, ok = pan.play(text, vol, None, None, nid)
    return {"ok": ok, "engine": eng}


# ---------- תקציר התראות הטלפון ----------
def _label(n):
    pkg, title, text = n.get("pkg", ""), (n.get("title") or "").strip(), (n.get("text") or "").strip()
    if pkg.startswith(IGNORE_PKG) and pkg not in CALL_PKG:
        return ""
    low = f"{title} {text}".lower()
    if pkg in CALL_PKG or "שיחה שלא נענתה" in low or "missed call" in low:
        who = text if title and ("שלא נענתה" in title or "issed" in title) else title
        return f"שיחת טלפון שלא ענית ממי ש{who}" if who else "שיחת טלפון שלא נענתה"
    if pkg in WA_PKG:
        if re.search(r"^\d+ (הודעות|messages)", title + " " + text) or title in ("WhatsApp", "ווצאפ", "וואטסאפ"):
            return ""  # שורת סיכום של ווצאפ: ההודעות עצמן כבר נספרות
        if "calling" in low or "שיחת ווידאו" in low or "שיחה נכנסת" in low:
            return f"שיחת ווצאפ מ{title}"
        return f"הודעה בווצאפ מ{title}"
    if pkg in SMS_PKG:
        return f"הודעת SMS מ{title}" if title else "הודעת SMS"
    if pkg in MAIL_PKG:
        return f"מייל חדש מ{title}" if title else "מייל חדש"
    app = pkg.rsplit(".", 1)[-1]
    return f"התראה מ{app}: {title}"[:120] if title else ""


def new_notifications(dry=False):
    """התראות שעוד לא הוקראו (לפי טביעת אצבע); ההרצה הראשונה רק קובעת קו בסיס ולא מקריאה את מה שכבר קיים."""
    import phone_access as pa
    st = _load(STATE, {"seen": [], "last_down": ""})
    first = "baseline" not in st
    r = pa.notifications(40)
    if not r.get("ok"):
        return None
    out = []
    seen = set(st.get("seen", []))
    mail_slot = True  # מייל אחד לכל היותר בהרצה (ובסך הכל פעם ב-12 שעות)
    for n in r["notifications"]:
        h = hashlib.sha1(f"{n.get('pkg')}|{n.get('title')}|{n.get('text')}".encode("utf-8")).hexdigest()[:16]
        if h in seen:
            continue
        seen.add(h)
        lab = _label(n)
        if lab and n.get("pkg") in MAIL_PKG:  # יקיר 29.11: מייל בקול לכל היותר פעם ב-12 שעות (משותף למריע); ההתראה הרגילה של הטלפון ממשיכה
            import narration as nr
            if mail_slot and nr.mail_voice_allowed():
                mail_slot = False
                if not dry and not first:
                    nr.mail_voice_mark()
            else:
                lab = ""
        if lab and not first:
            out.append(lab)
    if not dry:
        st["seen"] = list(seen)[-400:]
        st["baseline"] = True
        _save(STATE, st)
    return out


def notify(dry=False):
    c = conf()
    if not dry and not in_hours(c=c):
        return {"ok": False, "why": "מחוץ לשעות הפעילות"}
    if not phone_up():
        return {"ok": False, "why": "הטלפון לא מחובר", "notified": False if dry else _down_notice(c)}
    items = new_notifications(dry)
    if not items:
        return {"ok": False, "why": "אין התראות חדשות"}
    uniq = list(dict.fromkeys(items))
    more = len(uniq) - c["max_items"]
    text = "קיבלת: " + ", ".join(uniq[:c["max_items"]]) + (f" ועוד {more} התראות." if more > 0 else ".")
    if dry:
        return {"ok": True, "text": text}
    return {**say(text, "push-notify"), "text": text}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:] or ["status"]
    if a[0] == "say":
        print(json.dumps(say(" ".join(a[1:])), ensure_ascii=False))
    elif a[0] == "notify":
        print(json.dumps(notify("--dry" in a), ensure_ascii=False))
    else:
        print(json.dumps({"hours": conf()["hours"], "in_hours": in_hours(), "phone_up": phone_up()}, ensure_ascii=False))
