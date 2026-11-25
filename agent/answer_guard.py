"""The bridge's guard over a provider's answer (owner 25.11, the day's report). Pure software, no AI, imports nothing of the bridge.

What happened on 25.11 and what each check stops:
  promise   - Gemini wrote "מתחיל במימוש, אעדכן בדקות הקרובות" for three hours; nothing runs after an answer ("3 שעות בלופ הזה")
  fake_done - "[קובץ: PENDING_TASKS.json] ... הכרטיס נשלח לקבוצה" with no file and no draft
  denial    - "אין לי גישה / אין חיבור" without looking in the legend of capabilities
  repeat    - NVIDIA Ising-Calibration gave one answer, word for word, to five different questions
  summary   - the session summary NVIDIA wrote was 40 lines of "ai_enable_hr_custom_divider_..." and went to the next AI as memory
check() returns "" or the sentence the bridge sends the AI back with (once)."""
import difflib
import re

ACTION_TOOLS = {"draft_message", "send_file", "send_message", "send_audio_message", "write_file", "edit_file", "run_command", "save_tool",
                "browser_open", "browser_click", "browser_type", "browser_screenshot", "set_group_name", "react_to_message"}
CHECK_TOOLS = {"capabilities", "index_search", "bridge_tools"}

PROMISE_RE = re.compile(
    r"(אעדכן אותך|אחזור אליך|אחזור עם|אשלח (לך |אותו |אותה )?(בקרוב|מיד|בהמשך|תוך)|בדקות הקרובות|תוך (רגע|מספר דקות|\d+ דקות)|"
    r"ב-?\d+ (ה)?דקות הקרובות|ברגע שאסיים|ברגע שהמנגנון|(?:אני )?מתחיל (?:כעת|עכשיו|במימוש|בבנייה|בבדיקה|בעבודה|לבנות|לעבוד|לממש)|"
    r"אני (?:מפיק|מכין|בונה|מתקן|אוסף|מריץ|מייצר|מסיים|יוצר)[^.\n]{0,30}(?:כעת|עכשיו)|מסיים כעת)")
FAKE_RE = re.compile(r"(\[קובץ: ?[^\]]+\]|הכרטיס(?:ים)? נשלח|כרטיסי האישור[^.\n]{0,20}נשלחו|אני מצרף את הקובץ|הנה (?:ה)?קובץ)")
DENIAL_RE = re.compile(r"(אין לי (?:גישה|יכולת|אפשרות|כלי)|אין ביכולתי|אני לא (?:יכול|מסוגל) (?:לגשת|לקרוא|לבדוק|לראות|לחפש|להתחבר)|"
                       r"לא ניתן לי (?:לגשת|לקרוא)|אין (?:לי )?חיבור (?:פעיל )?לטלפון)")

PROMISE_FIX = ("עצור: התשובה שכתבת מבטיחה פעולה ('{0}'), אבל לא הפעלת אף כלי שמבצע אותה. אחרי התשובה שלך שום דבר לא ממשיך לרוץ — "
               "אין 'מתחיל' ואין 'אעדכן בהמשך'. בצע עכשיו בכלים (draft_message, write_file, run_command...) ורק אז ענה מה בוצע; "
               "אם אינך יכול — כתוב במפורש 'לא ביצעתי' ולמה.")
FAKE_FIX = ("עצור: כתבת שקובץ או כרטיס נשלח ('{0}'), אבל לא הפעלת כלי ששולח (draft_message / send_file). צור אותו עכשיו בכלי, "
            "או כתוב במפורש שלא נשלח.")
DENIAL_FIX = ("עצור: כתבת '{0}' בלי לבדוק. הפעל capabilities עם מילות הבקשה, ואם יש כלי — השתמש בו וענה על התוצאה שלו. "
              "רק אם אין כלי, כתוב מה בדקת.")
REPEAT_FIX = ("עצור: זו אותה תשובה, מילה במילה, שכבר נתת להודעה אחרת. ענה על ההודעה הנוכחית של יקיר, שמופיעה בסוף ההקשר, ורק עליה.")


def _norm(s):
    return re.sub(r"[\W_]+", " ", str(s or "")).strip()


def is_repeat(text, previous):
    """The same long answer again (95% alike). Short answers ('בוצע') repeat by nature and do not count."""
    a = _norm(text)
    return len(a) >= 120 and any(len(_norm(b)) >= 120 and difflib.SequenceMatcher(None, a[:800], _norm(b)[:800]).ratio() > 0.95
                                 for b in previous or [])


def check(text, tools, previous=()):
    """(kind, sentence) of what is wrong with a final answer; ("", "") when nothing is. tools = every tool the run used."""
    used = set(tools or [])
    text = str(text or "")
    if is_repeat(text, previous):
        return "repeat", REPEAT_FIX
    acted = bool(used & ACTION_TOOLS) or any(str(t).startswith("tools/") for t in used)
    if not acted:
        m = FAKE_RE.search(text)
        if m:
            return "fake_done", FAKE_FIX.format(m.group(0)[:60])
        m = PROMISE_RE.search(text)
        if m:
            return "promise", PROMISE_FIX.format(m.group(0)[:60])
    if not used:
        m = DENIAL_RE.search(text)
        if m:
            return "denial", DENIAL_FIX.format(m.group(0)[:60])
    return "", ""


NOTE = {"promise": "⚙️ _הגשר: הבינה הבטיחה פעולה אך לא הפעילה כלי — לא בוצע דבר בריצה הזו._",
        "fake_done": "⚙️ _הגשר: לא נוצר קובץ או כרטיס בריצה הזו._"}


def note(kind):
    """What the bridge adds under an answer that stayed wrong after the second try."""
    return NOTE.get(kind, "")


# ---------------------------------------------------------------- the session summary

def summary_problem(text):
    """Why a session summary must not be kept: '' = fine."""
    t = str(text or "").strip()
    if len(t) < 40:
        return "קצר מדי"
    heb = len(re.findall(r"[א-ת]", t))
    if heb < 0.3 * max(1, len(re.findall(r"[A-Za-zא-ת]", t))):
        return "רוב הטקסט לא בעברית"
    words = re.findall(r"\w+", t)
    if len(words) > 80 and len(set(words)) < 0.25 * len(words):
        return "אותן מילים חוזרות שוב ושוב"
    if max((len(w) for w in words), default=0) > 120:
        return "מחרוזת ארוכה בלי משמעות"
    if len(t) > 9000:
        return "ארוך מדי"
    return ""


def software_summary(entries, open_asks=()):
    """A summary without any AI, from the conversation's own words: the owner's last requests (exact), the last answers in short, what
    is still open. entries = the pack's '[hh:mm] הבעלים: ...' / '[hh:mm] הבינה: ...' blocks, oldest first."""
    owner, done = [], []
    for e in entries:
        for line in str(e).splitlines():
            m = re.match(r"\[(\d\d:\d\d)\] (הבעלים|הבינה): (.*)", line)
            if not m:
                continue
            t = " ".join(m.group(3).split())
            if m.group(2) == "הבעלים" and len(t) > 12:
                owner.append(f"- {m.group(1)} _\"{t[:220]}{'…' if len(t) > 220 else ''}\"_")
            elif m.group(2) == "הבינה":
                done.append(f"- {m.group(1)} {t[:180]}{'…' if len(t) > 180 else ''}")
    L = ["(נבנה בתוכנה מהשיחה עצמה, בלי בינה)", "", "**מה יקיר ביקש (מילים שלו, מהישנה לחדשה):**"] + (owner[-8:] or ["- אין"])
    L += ["", "**מה ענתה הבינה (תחילת כל תשובה):**"] + (done[-6:] or ["- אין"])
    if open_asks:
        L += ["", "**פתוח:**"] + [f"- {a}" for a in list(open_asks)[:8]]
    return "\n".join(L)
