"""מארח המודלים המקומיים של סוכן הגשר, עם מעבר אוטומטי (יקיר 28.11: "הלפטופ כמעט נייח; אם כרטיס המסך נותן יתרון נממש אותו, עם גיבוי בסלון — תמיד יהיה מי שמחזיק את סוכן הגשר").

סדר ההעדפה לפי מדידות 28.11 (אותה בקשה, 100 מילים):
  לפטופ (i7-11370H + GTX 1650 4GB, דרך מנהרת ssh 4-MINE):  qwen3:4b-instruct 25 מילים בשנייה · gpt-oss:20b 11 · qwen3:30b 4.6 (כמעט כולו על המעבד)
  סלון (i5-3570K בלי כרטיס מסך, ישירות ב-11434):           qwen3:4b 5.4 · qwen3:30b-a3b 5.4 · gpt-oss:20b 3.9
תפקידים: "fast" תשובות קצרות · "agent" ליווי והצעות (ברירת המחדל) · "deep" חשיבה עמוקה ואיטית (רק במקום שיש בו 30B: הסלון; בלפטופ הוא איטי כמו בסלון אבל תופס 19GB).
הסלון תמיד מחזיק את אותם הדגמים כגיבוי, ולכן כשהלפטופ כבוי, ישן או מנותק הכל ממשיך (לאט יותר).

    python tools/pyenv.py run tools/local_llm.py status                  מי חי עכשיו ואיזה דגם בכל תפקיד
    python tools/pyenv.py run tools/local_llm.py ask <תפקיד> "<שאלה>"   שאלה אחת, מדפיס גם איזה מארח ענה
בקוד: import local_llm; local_llm.generate("agent", "שאלה", system="...") -> (טקסט, שם המארח)"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

NO_WINDOW = 0x08000000
HOSTS = [
    {"name": "לפטופ", "ssh": "4-MINE", "port": 11436, "url": "http://127.0.0.1:11436",
     "models": {"fast": "qwen3:4b-instruct", "agent": "gpt-oss:20b"}},
    {"name": "סלון", "url": "http://100.98.150.79:11434",
     "models": {"fast": "qwen3:4b-instruct-2507-q4_K_M", "agent": "gpt-oss:20b", "deep": "qwen3:30b-a3b-instruct-2507-q4_K_M"}},
]
_tags = {}


def _get(url, timeout=4):
    return json.loads(urllib.request.urlopen(url, timeout=timeout).read().decode())


def _port_open(port):
    s = socket.socket()
    s.settimeout(1.5)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()


def _tunnel(h):
    """מנהרת ssh אל ה-Ollama של הלפטופ (הוא מאזין רק ל-localhost שם); נפתחת לפי הצורך ונשארת."""
    if _port_open(h["port"]):
        return True
    subprocess.Popen(["ssh", "-N", "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=20", "-o", "ConnectTimeout=8", "-o", "BatchMode=yes",
                      "-L", f"{h['port']}:127.0.0.1:11434", h["ssh"]], creationflags=NO_WINDOW, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(12):
        time.sleep(1)
        if _port_open(h["port"]):
            return True
    return False


def alive(h):
    try:
        if h.get("ssh") and not _tunnel(h):
            return False
        _get(h["url"] + "/api/version", 3)
        return True
    except Exception:  # noqa: BLE001
        return False


def models(h):
    got = _tags.get(h["name"])
    if not got or time.time() - got[0] > 60:
        got = (time.time(), {m["name"] for m in _get(h["url"] + "/api/tags", 6)["models"]})
        _tags[h["name"]] = got
    return got[1]


def pick(role="agent"):
    """(מארח, דגם) הראשון שחי ויש בו דגם לתפקיד; None אם אין."""
    for h in HOSTS:
        m = h["models"].get(role)
        if m and alive(h):
            try:
                if m in models(h):
                    return h, m
            except Exception:  # noqa: BLE001
                continue
    return None


def generate(role, prompt, system="", num_predict=400, timeout=600):
    p = pick(role)
    if not p:
        raise RuntimeError("אין מארח מודלים זמין לתפקיד " + role)
    h, m = p
    body = {"model": m, "prompt": prompt, "stream": False, "options": {"num_predict": num_predict, "num_ctx": 4096}, "keep_alive": "2m"}
    if system:
        body["system"] = system
    r = json.loads(urllib.request.urlopen(urllib.request.Request(h["url"] + "/api/generate", json.dumps(body).encode(), {"Content-Type": "application/json"}),
                                          timeout=timeout).read().decode())
    return r.get("response", ""), h["name"]


def status():
    out = {}
    for h in HOSTS:
        up = alive(h)
        out[h["name"]] = {"חי": up, "דגמים": h["models"], "קיימים": sorted(m for m in h["models"].values() if up and m in models(h))}
    out["ברירת מחדל לסוכן"] = (lambda p: f"{p[0]['name']} · {p[1]}" if p else "אין")(pick("agent"))
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] == "status":
        print(json.dumps(status(), ensure_ascii=False, indent=1))
    elif a[0] == "ask":
        t, who = generate(a[1], a[2])
        print(f"[{who}] {t}")
