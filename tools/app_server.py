"""שרת האפליקציה "בוח בוט" (יקיר 1.12.2026): ממשק שיחה בין האפליקציה בטלפון לגשר, בלי ווצאפ.
מזריק הודעות לתור הפקודות של הסוכן בדיוק כמו הדשבורד (dash/server.py, kind "say_pc"): שיחת "local", source="pc", sync=0, כך
שהתשובה נכתבת רק לטבלת local_messages ולא נשלחת לווצאפ. אין צורך לשנות או להפעיל מחדש את agent.py.
האפליקציה מגיעה אליו דרך מנהרת ה-SSH הקבועה (tools/phone_tunnel.py, -R 8807): בטלפון http://localhost:8807.

אבטחה: מאזין רק ל-127.0.0.1; כל בקשה (גם מ-localhost) דורשת Authorization: Bearer <secrets/app_server.token>; גודל גוף מוגבל;
הגבלת קצב; רשימה סגורה של פעולות (שליחת טקסט, שליחת הקלטה, קריאת שיחה וציר זמן, הפקת קול לתשובה). אין פעולה שמריצה כלים או מוחקת.

נתיבים:
    GET  /api/ping                  תקינות + האם הסוכן חי
    POST /api/msg {"text"}          שולח הודעה לגשר, מחזיר {id, local_id}
    POST /api/voice (גוף: אודיו)    שולח הקלטה (ogg/opus/m4a/wav/mp3/webm); הסוכן מתמלל כמו הקלטה מהדשבורד
    GET  /api/messages?after=N      הודעות השיחה (id גדול מ-N); ?tail=N: N ההודעות האחרונות. לכל תשובה meta (שורת "🗣️ מדבר") ו-body
    GET  /api/events?after=N        זרם SSE של הודעות חדשות (+ דופק כל 15 שניות)
    GET  /api/status?id=app-...     מצב פקודה (pending/running/done/failed)
    GET  /api/timeline?day=YYYY-MM-DD   ציר זמן מאוחד לפי יום: שיחה עם הגשר + ווצאפ, עם מקור ונושאים לכל פריט
    GET  /api/tts/<local_id>.ogg    קול לתשובה (דרך tools/tts_server.py), נשמר במטמון
    python tools/app_server.py        מפעיל (אם הפורט תפוס, יוצא בשקט: מופע אחד)
    python tools/app_server.py token  מדפיס את הטוקן (סוד)
"""
import datetime as dt
import hashlib
import hmac
import http.server
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
import urllib.parse
import urllib.request

import phone_station as ps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
PORT = int(os.environ.get("APP_SERVER_PORT", "8807"))
CHAT = "local"  # שיחת "local" של הסוכן: תשובות נשארות במחשב ולא יוצאות לווצאפ (agent.py: pc_only)
TOKEN_FILE = os.environ.get("APP_SERVER_TOKEN_FILE", ROOT + "/secrets/app_server.token")
AGENT_DB = os.environ.get("WA_AGENT_DB") or ROOT + "/agent/agent.db"
MSG_DB = os.environ.get("APP_SERVER_MSG_DB", ROOT + "/whatsapp-bridge/store/messages.db")
INBOX = os.environ.get("APP_SERVER_INBOX", ROOT + "/agent/home/app_inbox")
TTS_DIR = os.environ.get("APP_SERVER_TTS_DIR", ROOT + "/agent/home/app_tts")
TTS_URL = os.environ.get("APP_SERVER_TTS_URL", "http://127.0.0.1:8804/speak")
MAX_TEXT = 8000
MAX_VOICE = 15 * 1024 * 1024
VOICE_EXT = {"audio/ogg": ".ogg", "audio/opus": ".opus", "audio/mp4": ".m4a", "audio/m4a": ".m4a", "audio/x-m4a": ".m4a",
             "audio/wav": ".wav", "audio/x-wav": ".wav", "audio/mpeg": ".mp3", "audio/webm": ".webm", "video/webm": ".webm"}
RATE_MAX = 30  # בקשות כתיבה לדקה
_rate = []
_rate_lock = threading.Lock()


def token():
    try:
        with open(TOKEN_FILE, encoding="utf-8") as f:
            t = f.read().strip()
        if t:
            return t
    except OSError:
        pass
    t = secrets.token_urlsafe(24)
    os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        f.write(t)
    return t


def rate_ok():
    now = time.time()
    with _rate_lock:
        _rate[:] = [x for x in _rate if now - x < 60]
        if len(_rate) >= RATE_MAX:
            return False
        _rate.append(now)
    return True


def adb(write=False):
    con = sqlite3.connect(AGENT_DB, timeout=30)
    con.row_factory = sqlite3.Row
    return con


def heartbeat_alive():
    try:
        con = adb()
        try:
            r = con.execute("SELECT v FROM kv WHERE k='heartbeat'").fetchone()
        finally:
            con.close()
        return bool(r) and (dt.datetime.now() - dt.datetime.fromisoformat(r["v"])).total_seconds() < 120
    except Exception:  # noqa: BLE001
        return False


def inject(text, files=None, show_files=True):
    """הודעה של יקיר לשיחת local: שורה ב-local_messages (role=me) ושורה בתור הפקודות. מחזיר (msg_id, local_id).
    show_files=False: שם הקובץ לא מוצג בבועה (הקלטה מוצגת רק כ"🎙️ הקלטה"), אבל הקובץ עדיין נשלח לסוכן ונשמר בעמודת files."""
    files = files or []
    now = dt.datetime.now()
    shown = text + ("".join(f"\n📎 {os.path.basename(f)}" for f in files) if show_files else "")
    sent = text + "".join(f"\n[קובץ מצורף: {f}]" for f in files)
    msg_id = f"app-{int(now.timestamp() * 1000)}"  # בלי הקידומת voice-: היא מפעילה רמקול בטלפון (agent.py)
    con = adb()
    try:
        cur = con.execute("INSERT INTO local_messages (chat, at, role, text, files) VALUES (?, ?, 'me', ?, ?)",
                          (CHAT, now.isoformat(timespec="seconds"), shown.strip(), json.dumps([os.path.basename(f) for f in files], ensure_ascii=False)))
        local_id = cur.lastrowid
        con.execute("INSERT INTO commands (msg_id, text, at, chat_jid, source, sync) VALUES (?, ?, ?, ?, 'pc', 0)",
                    (msg_id, sent.strip(), now.strftime("%Y-%m-%d %H:%M"), CHAT))
        con.commit()
    finally:
        con.close()
    return msg_id, local_id


def split_meta(text):
    """תשובות הגשר פותחות בשורת מטא ("🗣️ מדבר: ספק · מודל ..."): מפרידים אותה מהגוף (לתצוגה קטנה ולא להקראה)."""
    text = text or ""
    first, _, rest = text.partition("\n")
    if first.lstrip().startswith("🗣"):
        return first.strip(), rest.strip()
    return "", text.strip()


def messages_after(after, limit=200, tail=0):
    con = adb()
    try:
        if tail:
            rows = con.execute("SELECT id, at, role, text, files FROM (SELECT id, at, role, text, files FROM local_messages WHERE chat=? "
                               "ORDER BY id DESC LIMIT ?) ORDER BY id", (CHAT, int(tail))).fetchall()
        else:
            rows = con.execute("SELECT id, at, role, text, files FROM local_messages WHERE chat=? AND id>? ORDER BY id LIMIT ?",
                               (CHAT, int(after), limit)).fetchall()
    finally:
        con.close()
    out = []
    for r in rows:
        try:
            files = json.loads(r["files"] or "[]")
        except ValueError:
            files = []
        meta, body = split_meta(r["text"]) if r["role"] != "me" else ("", r["text"])
        out.append({"id": r["id"], "at": r["at"], "role": r["role"], "text": r["text"], "meta": meta, "body": body, "files": files})
    return out


def command_status(msg_id):
    con = adb()
    try:
        r = con.execute("SELECT status, at, answered FROM commands WHERE msg_id=? ORDER BY id DESC LIMIT 1", (msg_id,)).fetchone()
    finally:
        con.close()
    return {"status": r["status"], "at": r["at"], "answered": r["answered"]} if r else None


_TOPICS = None


def topics_for(text):
    """נושאים לפי agent/history.py (אם זמין); כשל = בלי נושאים."""
    global _TOPICS
    if _TOPICS is None:
        try:
            sys.path.insert(0, ROOT + "/agent")
            import history
            _TOPICS = history.topics_for
        except Exception:  # noqa: BLE001
            _TOPICS = lambda t: []  # noqa: E731
    try:
        return list(_TOPICS(text or ""))[:3]
    except Exception:  # noqa: BLE001
        return []


def timeline(day, limit=400):
    """פריטי היום (ישן לחדש): שיחה עם הגשר (kind=app) והודעות ווצאפ (kind=whatsapp) עם שם קבוצה/איש כמקור."""
    items = []
    con = adb()
    try:
        for r in con.execute("SELECT id, at, role, text FROM local_messages WHERE chat=? AND at LIKE ? ORDER BY id LIMIT ?",
                             (CHAT, day + "%", limit)):
            items.append({"ts": r["at"], "day": day, "kind": "app", "source": {"type": "app", "name": "שיחה עם הגשר"},
                          "who": "אני" if r["role"] == "me" else "הגשר", "text": r["text"], "ref": f"local:{r['id']}",
                          "topics": topics_for(r["text"])})
    finally:
        con.close()
    try:
        m = sqlite3.connect(f"file:{MSG_DB}?mode=ro", uri=True, timeout=10)
        try:
            names = {j: n for j, n in m.execute("SELECT jid, name FROM chats")}
            for jid, sender, content, ts, mine, mtype in m.execute(
                    "SELECT chat_jid, sender, content, timestamp, is_from_me, media_type FROM messages WHERE timestamp LIKE ? "
                    "AND (content != '' OR media_type != '') ORDER BY timestamp LIMIT ?", (day + "%", limit)):
                text = content or f"[{mtype}]"
                gtype = "group" if str(jid).endswith("@g.us") else "person"
                items.append({"ts": str(ts)[:19].replace("T", " "), "day": day, "kind": "whatsapp",
                              "source": {"type": gtype, "name": names.get(jid) or str(jid).split("@")[0], "id": jid},
                              "who": "אני" if mine else str(sender).split("@")[0], "text": text[:400], "ref": f"wa:{jid}",
                              "topics": topics_for(text)})
        finally:
            m.close()
    except Exception as e:  # noqa: BLE001
        items.append({"ts": day + " 00:00:00", "day": day, "kind": "error", "source": {"type": "tool", "name": "ציר זמן"},
                      "who": "מערכת", "text": "קריאת הודעות ווצאפ נכשלה: " + str(e)[:80], "ref": "", "topics": []})
    items.sort(key=lambda x: x["ts"])
    return items[-limit:]


_CLEAN = [(re.compile(r"```.*?```", re.S), " "), (re.compile(r"`([^`]*)`"), r"\1"), (re.compile(r"https?://\S+"), " "),
          (re.compile(r"[*_#>|~]+"), " "), (re.compile(r"[\U0001F000-\U0001FAFF☀-➿⬀-⯿️‍]"), " "),
          (re.compile(r"\s+"), " ")]


def tts_clean(text, limit=1500):
    for rx, rep in _CLEAN:
        text = rx.sub(rep, text or "")
    return text.strip()[:limit]


def tts_file(local_id):
    """קובץ קול לתשובה (מטמון לפי תוכן הטקסט). מחזיר נתיב או None."""
    con = adb()
    try:
        r = con.execute("SELECT text FROM local_messages WHERE id=? AND chat=? AND role!='me'", (int(local_id), CHAT)).fetchone()
    finally:
        con.close()
    if not r:
        return None
    text = tts_clean(split_meta(r["text"])[1])
    if not text:
        return None
    os.makedirs(TTS_DIR, exist_ok=True)
    path = os.path.join(TTS_DIR, hashlib.sha1(text.encode("utf-8")).hexdigest()[:20] + ".ogg")
    if os.path.isfile(path) and os.path.getsize(path) > 200:
        return path
    req = urllib.request.Request(TTS_URL, json.dumps({"text": text}).encode("utf-8"), {"Content-Type": "application/json"})
    data = urllib.request.urlopen(req, timeout=180).read()
    if len(data) < 200:
        return None
    with open(path, "wb") as f:
        f.write(data)
    return path


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"  # חיבור לכל בקשה; מתאים גם ל-SSE בלי Content-Length

    def log_message(self, *a):
        pass

    def _authed(self):
        got = self.headers.get("Authorization", "")
        return got.startswith("Bearer ") and hmac.compare_digest(got[7:].strip(), token())

    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def _body(self, limit):
        n = int(self.headers.get("Content-Length") or 0)
        if n > limit:
            return None
        return self.rfile.read(n)

    def do_GET(self):
        if not self._authed():
            return self._json({"error": "no access"}, 403)
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        try:
            if u.path == "/api/ping":
                return self._json({"ok": True, "agent_alive": heartbeat_alive(), "time": dt.datetime.now().isoformat(timespec="seconds")})
            if u.path == "/api/messages":
                tail = int(q.get("tail", ["0"])[0] or 0)
                return self._json({"messages": messages_after(q.get("after", ["0"])[0], tail=min(tail, 200))})
            if u.path == "/api/status":
                st = command_status(q.get("id", [""])[0])
                return self._json({"found": bool(st), **(st or {})})
            if u.path == "/api/timeline":
                day = q.get("day", [dt.date.today().isoformat()])[0]
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
                    return self._json({"error": "bad day"}, 400)
                return self._json({"day": day, "items": timeline(day)})
            if u.path == "/api/phone/poll":
                return self._json({"cmds": ps.poll(int(q.get("wait", ["25"])[0] or 25))})
            if u.path == "/api/phone/station":
                return self._json(ps.station())
            if u.path == "/api/events":
                return self._events(q.get("after", ["0"])[0])
            m = re.fullmatch(r"/api/tts/(\d+)\.ogg", u.path)
            if m:
                p = tts_file(m.group(1))
                if not p:
                    return self._json({"error": "no text"}, 404)
                with open(p, "rb") as f:
                    b = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "audio/ogg")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
                return
        except Exception as e:  # noqa: BLE001
            return self._json({"error": str(e)[:120]}, 500)
        return self._json({"error": "not found"}, 404)

    def _events(self, after):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        last, beat = int(after or 0), time.time()
        try:
            while True:
                rows = messages_after(last)
                for r in rows:
                    self.wfile.write(f"id: {r['id']}\ndata: {json.dumps(r, ensure_ascii=False)}\n\n".encode("utf-8"))
                    last = r["id"]
                if time.time() - beat > 15 or rows:
                    if not rows:
                        self.wfile.write(b": keepalive\n\n")
                    beat = time.time()
                self.wfile.flush()
                time.sleep(1)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    def do_POST(self):
        if not self._authed():
            return self._json({"error": "no access"}, 403)
        if not rate_ok():
            return self._json({"error": "too many requests"}, 429)
        u = urllib.parse.urlparse(self.path)
        try:
            if u.path in ("/api/phone/enqueue", "/api/phone/result", "/api/bridge"):
                raw = self._body(8 * 1024)
                body = json.loads((raw or b"{}").decode("utf-8") or "{}")
                if u.path == "/api/phone/enqueue":
                    return self._json({"ok": True, "id": ps.enqueue(str(body.get("action") or ""))})
                if u.path == "/api/phone/result":
                    return self._json({"ok": ps.result(int(body.get("id") or 0), body.get("ok"), body.get("detail") or "")})
                return self._json(ps.run_bridge(str(body.get("action") or "")))
            if u.path == "/api/msg":
                raw = self._body(64 * 1024)
                if raw is None:
                    return self._json({"error": "too large"}, 413)
                text = str((json.loads(raw.decode("utf-8") or "{}")).get("text") or "").strip()
                if not text or len(text) > MAX_TEXT:
                    return self._json({"error": "empty or too long"}, 400)
                msg_id, local_id = inject(text)
                return self._json({"ok": True, "id": msg_id, "local_id": local_id})
            if u.path == "/api/voice":
                ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                ext = VOICE_EXT.get(ctype)
                if not ext:
                    return self._json({"error": "unsupported audio type"}, 415)
                raw = self._body(MAX_VOICE)
                if raw is None or len(raw) < 200:
                    return self._json({"error": "empty or too large"}, 400)
                os.makedirs(INBOX, exist_ok=True)
                path = os.path.join(INBOX, f"app-{int(time.time() * 1000)}{ext}").replace("\\", "/")
                with open(path, "wb") as f:
                    f.write(raw)
                msg_id, local_id = inject("🎙️ הקלטה", [path], show_files=False)
                return self._json({"ok": True, "id": msg_id, "local_id": local_id})
        except ValueError:
            return self._json({"error": "bad request"}, 400)
        except Exception as e:  # noqa: BLE001
            return self._json({"error": str(e)[:120]}, 500)
        return self._json({"error": "not found"}, 404)


def serve(port=PORT):
    http.server.ThreadingHTTPServer.allow_reuse_address = False
    http.server.ThreadingHTTPServer.daemon_threads = True
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    return srv


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["token"]:
        print(token())
        sys.exit(0)
    token()
    try:
        s = serve()
    except OSError:
        sys.exit(0)  # הפורט תפוס: מופע אחר כבר רץ
    s.serve_forever()
