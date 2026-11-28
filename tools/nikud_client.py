"""לקוח הניקוד האוטומטי להודעות יוצאות (גשר, בינה, טיוטות). עובד בכל גרסת Python: מדבר עם tools/nikud_daemon.py, מפעיל אותו בלי חלון אם הוא לא רץ,
וכשהוא לא זמין חוזר לכלי tools/nikud.py (איטי יותר). כשל תמיד מחזיר את הטקסט המקורי: הודעה לא נעצרת בגלל ניקוד.

ניקוד רק לרצפי מילים בעברית (כוכביות עיצוב, קישורים, מספרים, אימוג'י והאזכורים נשארים כמו שהם), ורצף שכבר מנוקד לא נוגעים בו.

    from nikud_client import outgoing
    text = outgoing(text)          # ללא שינוי כשהניקוד כבוי (agent/config.json: outgoing_nikud=false)"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
URL = "http://127.0.0.1:8803"
NIQQUD = re.compile("[ְ-ׇ]")
HEB_WORD = r"[א-ת][א-ת\"'׳״\-]*"
RUN = re.compile(HEB_WORD + r"(?:[ ,.;:!?]" + HEB_WORD + r")*")
HEB = re.compile("[א-ת]")
NO_WINDOW = 0x08000000


def enabled():
    try:
        return json.load(open(ROOT + "/agent/config.json", encoding="utf-8")).get("outgoing_nikud", True)
    except (OSError, ValueError):
        return True


def _ping():
    try:
        return json.loads(urllib.request.urlopen(URL + "/ping", timeout=1.5).read().decode()).get("ok")
    except Exception:  # noqa: BLE001
        return False


def _start():
    py = shutil.which("py")
    tool = ROOT + "/tools/nikud_daemon.py"
    if not py or not os.path.exists(tool):
        return False
    subprocess.Popen([py, "-3.12", "-X", "utf8", tool], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=ROOT, creationflags=NO_WINDOW)
    for _ in range(40):  # טעינת המודל בפעם הראשונה: עד כ-20 שניות
        time.sleep(0.5)
        if _ping():
            return True
    return False


def _via_daemon(lines):
    if not _ping() and not _start():
        return None
    req = urllib.request.Request(URL + "/nikud", json.dumps({"lines": lines}).encode("utf-8"), {"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8")).get("lines")


def _via_tool(lines):
    py = shutil.which("py")
    if not py:
        return None
    out = []
    for ln in lines:
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
            fh.write(ln)
            tmp = fh.name
        r = subprocess.run([py, "-3.12", "-X", "utf8", ROOT + "/tools/nikud.py", tmp], capture_output=True, timeout=120, creationflags=NO_WINDOW)
        os.remove(tmp)
        out.append(r.stdout.decode("utf-8", "replace").strip() or ln)
    return out


def _strip(s):
    return NIQQUD.sub("", s)


def _cfg(key, default=True):
    try:
        return json.load(open(ROOT + "/agent/config.json", encoding="utf-8")).get(key, default)
    except (OSError, ValueError):
        return default


RULES = [re.compile(p) for p in (
    r"עד (?:יום )?(?:[א-ת]{2,10}|\d{1,2}[./]\d{1,2}(?:[./]\d{2,4})?)(?: בשעה \d{1,2}(?::\d{2})?)?",  # מועד: "עד יום חמישי", "עד 5.12"
    r"\d[\d,.]*\s?(?:₪|ש\"ח|שקלים|שקל|דולר|אירו)",  # סכום
    r"(?:בשעה |ב-?)\d{1,2}:\d{2}",  # שעה
)]


def _rule_picks(text, n):
    out = []
    for rx in RULES:
        for m in rx.finditer(text):
            s = m.group(0).strip()
            if 2 <= len(s) <= 40 and s not in out:
                out.append(s)
    return out[:n]


def _wrap(text, picks):
    done = 0
    for s in picks:
        i = text.find(s)
        if i < 0 or text[max(0, i - 1):i] == "*" or "://" in text[max(0, i - 12):i + len(s) + 12]:
            continue
        text = text[:i] + "*" + s + "*" + text[i + len(s):]
        done += 1
    return text


def emphasize(text):
    """בולד על המילים החשובות שחותמות את המסר (יקיר 28.11): מועד, סכום, פעולה נדרשת או מסקנה. מעט ובלבד: עד 1 להודעה קצרה, 2 לבינונית, 3 לארוכה.
    הבחירה במודל מקומי קטן (tools/local_llm.py, ללא ספק ענן) והאימות בקוד: כל ביטוי חייב להיות תת-מחרוזת מדויקת, קצר, לא בתוך קישור או בולד קיים.
    הודעה שכבר מודגשת, או קצרה מ-60 תווים, או כשל במודל: ללא שינוי."""
    if not text or not _cfg("outgoing_bold") or len(text) < 25 or text.count("*") >= 2 or not HEB.search(text):
        return text
    n = 1 if len(text) < 140 else 2 if len(text) < 380 else 3
    ruled = _rule_picks(text, n)
    if ruled:  # מועד, סכום או שעה: כלל בקוד (יציב ומהיר); המודל רק כשאין כאלה
        return _wrap(text, ruled)
    try:
        sys.path.insert(0, ROOT + "/tools")
        import local_llm
        nl = chr(10)
        prompt = (f"בחר מהטקסט עד {n} ביטויים קצרים (עד ארבע מילים כל אחד) שהם החשובים ביותר ושחותמים את המסר: מועד, סכום, פעולה נדרשת או מסקנה. "
                  "אל תבחר מילים רגילות. כל ביטוי חייב להיות העתק מדויק מהטקסט. החזר רק רשימת JSON של מחרוזות, למשל [\"מחר ב-9:30\"]." + nl + nl + "טקסט:" + nl + text[:1500])
        out, _who = local_llm.generate("fast", prompt, num_predict=80, timeout=25)
        m = re.search(r"\[.*?\]", out, re.S)
        picks = json.loads(m.group(0)) if m else []
    except Exception:  # noqa: BLE001
        return text
    done = 0
    for s in picks[:n]:
        s = str(s).strip().strip("*.,;:!?\"'()")
        if not (2 <= len(s) <= 40) or text.count(s) < 1 or "http" in s or "*" in s:
            continue
        i = text.index(s)
        if text[max(0, i - 1):i] == "*" or "://" in text[max(0, i - 12):i + len(s) + 12]:
            continue
        text = text[:i] + "*" + s + "*" + text[i + len(s):]
        done += 1
    return text


def outgoing(text):
    """הטקסט עם בולד על המשמעותי וניקוד; הטקסט המקורי בכל כשל. כל שורה נשלחת שלמה (הקשר שלם נותן ניקוד מדויק יותר), ותוצאה שמשנה אות או תו אחר נפסלת ונעשה ניקוד לרצפי עברית בלבד."""
    if not text or not HEB.search(text):
        return text
    text = emphasize(text)  # קודם הבולד (לפני הניקוד, כדי שהביטוי יתאים לטקסט המקורי)
    if not enabled() or NIQQUD.search(text):
        return text
    nl = chr(10)
    lines = text.split(nl)
    todo = [i for i, ln in enumerate(lines) if HEB.search(ln)]
    try:
        got = None
        try:
            got = _via_daemon([lines[i] for i in todo])
        except Exception:  # noqa: BLE001
            got = None
        if got is None or len(got) != len(todo):
            got = _via_tool([lines[i] for i in todo])
        if not got or len(got) != len(todo):
            return text
        out = list(lines)
        for i, new in zip(todo, got):
            if new and _strip(new) == lines[i]:
                out[i] = new
            else:  # הניקוד שינה משהו שאינו ניקוד: רצפי עברית בלבד בשורה הזו
                ln = lines[i]
                runs = [(m.start(), m.end()) for m in RUN.finditer(ln)]
                parts = _via_daemon([ln[a:b] for a, b in runs]) if runs else []
                if parts and len(parts) == len(runs):
                    buf, pos = [], 0
                    for (a, b), n2 in zip(runs, parts):
                        buf += [ln[pos:a], n2 if _strip(n2) == ln[a:b] else ln[a:b]]
                        pos = b
                    out[i] = "".join(buf + [ln[pos:]])
        return nl.join(out)
    except Exception:  # noqa: BLE001
        return text


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    t = sys.argv[1] if len(sys.argv) > 1 else sys.stdin.read()
    t0 = time.time()
    print(outgoing(t))
    print(f"({time.time() - t0:.1f} שניות)", file=sys.stderr)
