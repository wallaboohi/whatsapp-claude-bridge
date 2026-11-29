"""מילת הפעלה בהקלטת הרקע (יקיר 29.11: "אני אומר ויויאן ואנחנו מתחילים שיחה, בלי לגעת בטלפון").

phone_audio.judge קורא לכאן אחרי כל תמלול של קטע מהמיקרופון. נמצאה המילה "ויויאן": מה שנאמר אחריה הוא פנייה ליקיר-הגשר.
הגשר מקריא מיד "קיבלתי, יקיר, המתן לתשובה" (מהמטמון, בלי מנוע הקראה), שולח את הפנייה כהודעה של יקיר בקבוצת הבקרה, והתשובה (עם שורת שאלה קצרה
ואז כל התשובה) מוקראת ברמקול הטלפון גם כשדחיפת התשובות כבויה (agent.run_command: הודעה שמזהה שלה מתחיל ב-voice-).
המילה נאמרה בסוף הקטע בלי המשך: הקטע הבא של המיקרופון (עד 45 שניות) הוא הפנייה. רק המיקרופון (יקיר), לא השמעת הטלפון.

    python tools/pyenv.py run tools/phone_wake.py test "<טקסט>"     מה היה מזוהה ומה הפנייה (בלי לשלוח)"""
import datetime as dt
import json
import os
import re
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
STATE = ROOT + "/agent/phone_wake.json"
AGENT_DB = ROOT + "/agent/agent.db"
CFG = ROOT + "/agent/config.json"
PENDING_SECONDS = 45
SILENCE = 4  # שניות שקט אחרי הפנייה = סיימתי לדבר (יקיר 29.11)
ACK = "ויויאן קיבלה את ההודעה. אנא המתן, התשובה תגיע כשתהיה מוכנה."
# נמדד 29.11 בהקלטות: Whisper מתמלל גם ויביאן / ויואין / ויוען. התמלול של "ויויאן" משתנה: ויויאן / וויויאן / ויוויאן / ויויין / וִיוִיאן / Vivian / Vivienne
WAKE = re.compile(r"(?<![\w\u0590-\u05ff])(?:ו{1,2}י{1,2}ו{1,2}י{1,2}[אע]?[ןנ]|ו{1,2}[יו]{1,2}[בו]?[יו]?[אע][יו]?[ןנ])(?![\w\u0590-\u05ff])|vivi?e?nn?e?|vivian", re.I)


def _strip_marks(t):
    return re.sub(r"[\u0591-\u05c7]", "", t or "")


def detect(text):
    """(נמצאה מילת הפעלה, הפנייה שאחריה)."""
    t = _strip_marks(text)
    m = WAKE.search(t)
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
    chat = cfg["claude_group"]
    now = dt.datetime.now()
    con = sqlite3.connect(AGENT_DB, timeout=30)
    try:
        con.execute("INSERT INTO local_messages (chat, at, role, text, files) VALUES (?, ?, 'me', ?, '[]')", (chat, now.isoformat(timespec="seconds"), "🎙️ " + text))
        con.execute("INSERT INTO commands (msg_id, text, at, chat_jid, source, sync) VALUES (?, ?, ?, ?, 'pc', 1)",
                    (f"voice-{int(now.timestamp() * 1000)}", text, now.strftime("%Y-%m-%d %H:%M"), chat))
        con.commit()
    finally:
        con.close()


def on_transcript(text, source, started, tail=0):
    """נקרא מ-phone_audio.judge אחרי כל קטע מיקרופון (עשר שניות). tail = שניות השקט בסוף הקטע (99 = קטע שקט כולו).
    הפנייה נשלחת כשיש אחרי המילה לפחות שתי מילים וגם SILENCE שניות של שקט אחריהן; עד אז היא ממתינה (עד PENDING_SECONDS).
    מחזיר: None / 'pending' / 'sent'."""
    if source != "mic" or not enabled():
        return None
    st = _load()
    now = time.time()
    pend = st.get("pending_until", 0) > now
    text = _strip_marks(text).strip()
    if not text:
        if pend and len(st.get("cmd", "").split()) >= 2:  # קטע שקט אחרי הפנייה: סיימת לדבר
            return _send(st["cmd"])
        return None
    found, cmd = detect(text)
    if pend:
        cmd = (st.get("cmd", "") + " " + (cmd if found else text)).strip()
        found = True
    if not found:
        return None
    if len(cmd.split()) >= 2 and tail >= SILENCE:
        return _send(cmd)
    _save({"pending_until": now + PENDING_SECONDS, "cmd": cmd})
    return "pending"


def _send(cmd):
    _save({})
    _ack()
    submit(cmd)
    return "sent"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 2 and sys.argv[1] == "test":
        print(detect(" ".join(sys.argv[2:])))
    else:
        print(__doc__)
