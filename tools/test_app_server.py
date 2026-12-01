"""בדיקות לשרת האפליקציה (tools/app_server.py) על מסדי נתונים זמניים. לא נוגע בסוכן, בווצאפ או בטלפון.
    python tools/pyenv.py run -m unittest tools.test_app_server"""
import http.server
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app_server as ap  # noqa: E402

PC_VOICE = re.compile(r"\[(?:קובץ מצורף|attached file): ([^\]]+\.(?:webm|ogg|oga|opus|m4a|wav|mp3))\]", re.I)  # העתק מ-agent.py:5486


class FakeTTS(http.server.BaseHTTPRequestHandler):
    hits = 0

    def log_message(self, *a):
        pass

    def do_POST(self):
        FakeTTS.hits += 1
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.send_response(200)
        self.send_header("Content-Length", "400")
        self.end_headers()
        self.wfile.write(b"O" * 400)


class AppServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        ap.AGENT_DB = os.path.join(cls.tmp, "agent.db")
        ap.MSG_DB = os.path.join(cls.tmp, "messages.db")
        ap.INBOX = os.path.join(cls.tmp, "inbox")
        ap.TTS_DIR = os.path.join(cls.tmp, "tts")
        ap.TOKEN_FILE = os.path.join(cls.tmp, "tok")
        ap._TOPICS = lambda t: ["בדיקה"] if "בדיקה" in (t or "") else []
        con = sqlite3.connect(ap.AGENT_DB)
        con.executescript("""
            CREATE TABLE kv (k TEXT PRIMARY KEY, v TEXT);
            CREATE TABLE commands (id INTEGER PRIMARY KEY AUTOINCREMENT, msg_id TEXT, text TEXT, at TEXT, status TEXT DEFAULT 'pending',
                answered TEXT, chat_jid TEXT, source TEXT, sync INTEGER);
            CREATE TABLE local_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, chat TEXT, at TEXT, role TEXT, text TEXT, files TEXT);""")
        con.commit()
        con.close()
        m = sqlite3.connect(ap.MSG_DB)
        m.executescript("CREATE TABLE chats (jid TEXT, name TEXT, last_message_time TEXT);"
                        "CREATE TABLE messages (id TEXT, chat_jid TEXT, sender TEXT, content TEXT, timestamp TEXT, is_from_me INTEGER, media_type TEXT);")
        today = time.strftime("%Y-%m-%d")
        m.execute("INSERT INTO chats VALUES ('123@g.us', 'קבוצת בדיקה', '')")
        m.execute("INSERT INTO messages VALUES ('1', '123@g.us', '972500000000', 'הודעת בדיקה בקבוצה', ?, 0, '')", (today + " 09:00:00+02:00",))
        m.commit()
        m.close()
        cls.token = ap.token()
        cls.srv = ap.serve(0)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.tts = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeTTS)
        threading.Thread(target=cls.tts.serve_forever, daemon=True).start()
        ap.TTS_URL = f"http://127.0.0.1:{cls.tts.server_address[1]}/speak"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.tts.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def req(self, path, method="GET", body=None, headers=None, auth=True):
        h = dict(headers or {})
        if auth:
            h["Authorization"] = "Bearer " + self.token
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=body, method=method, headers=h)
        try:
            with urllib.request.urlopen(r, timeout=10) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def db(self, sql, *a):
        con = sqlite3.connect(ap.AGENT_DB)
        try:
            rows = con.execute(sql, a).fetchall()
            con.commit()
            return rows
        finally:
            con.close()

    def test_auth_required(self):
        self.assertEqual(self.req("/api/ping", auth=False)[0], 403)
        self.assertEqual(self.req("/api/ping", headers={"Authorization": "Bearer wrong"}, auth=False)[0], 403)
        self.assertEqual(self.req("/api/msg", "POST", b"{}", auth=False)[0], 403)
        code, body = self.req("/api/ping")
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)["ok"])

    def test_msg_injection_matches_dashboard_contract(self):
        code, body = self.req("/api/msg", "POST", json.dumps({"text": "שלום, בדיקה"}).encode("utf-8"))
        self.assertEqual(code, 200)
        out = json.loads(body)
        self.assertTrue(out["id"].startswith("app-"))
        self.assertFalse(out["id"].startswith("voice-"))  # הקידומת voice- מפעילה רמקול בטלפון
        row = self.db("SELECT text, chat_jid, source, sync, status FROM commands WHERE msg_id=?", out["id"])[0]
        self.assertEqual(row, ("שלום, בדיקה", "local", "pc", 0, "pending"))  # sync=0: בלי ווצאפ
        me = self.db("SELECT chat, role, text FROM local_messages WHERE id=?", out["local_id"])[0]
        self.assertEqual(me, ("local", "me", "שלום, בדיקה"))

    def test_msg_validation(self):
        self.assertEqual(self.req("/api/msg", "POST", json.dumps({"text": "  "}).encode())[0], 400)
        self.assertEqual(self.req("/api/msg", "POST", json.dumps({"text": "א" * 9000}).encode("utf-8"))[0], 400)
        self.assertEqual(self.req("/api/msg", "POST", b"not json")[0], 400)

    def test_voice_injection_is_transcribable_by_agent_regex(self):
        code, body = self.req("/api/voice", "POST", b"O" * 1000, {"Content-Type": "audio/ogg"})
        self.assertEqual(code, 200)
        out = json.loads(body)
        text = self.db("SELECT text FROM commands WHERE msg_id=?", out["id"])[0][0]
        m = PC_VOICE.search(text)
        self.assertTrue(m, text)
        self.assertTrue(os.path.isfile(m.group(1)))
        shown = self.db("SELECT text, files FROM local_messages WHERE id=?", out["local_id"])[0]
        self.assertEqual(shown[0], "🎙️ הקלטה")  # בלי שם הקובץ בבועה
        self.assertIn("app-", shown[1])  # אבל הקובץ נשמר בעמודת files
        self.assertEqual(self.db("SELECT sync FROM commands WHERE msg_id=?", out["id"])[0][0], 0)
        self.assertEqual(self.req("/api/voice", "POST", b"O" * 1000, {"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.req("/api/voice", "POST", b"x", {"Content-Type": "audio/ogg"})[0], 400)

    def test_messages_and_status(self):
        out = json.loads(self.req("/api/msg", "POST", json.dumps({"text": "מה המצב"}).encode("utf-8"))[1])
        st = json.loads(self.req("/api/status?id=" + out["id"])[1])
        self.assertEqual(st["status"], "pending")
        self.db("INSERT INTO local_messages (chat, at, role, text, files) VALUES ('local', '2026-12-01T01:00:00', 'tool', 'תשובה', '[]')")
        msgs = json.loads(self.req(f"/api/messages?after={out['local_id']}")[1])["messages"]
        self.assertTrue(any(m["role"] == "tool" and m["text"] == "תשובה" for m in msgs))
        self.assertFalse(json.loads(self.req("/api/status?id=nope")[1])["found"])

    def test_meta_split_tail_and_tts_without_meta(self):
        self.db("INSERT INTO local_messages (chat, at, role, text, files) VALUES ('local', '2026-12-01T04:00:00', 'tool', ?, '[]')",
                "🗣️ מדבר: ספק · מודל\nהגוף של התשובה")
        lid = self.db("SELECT MAX(id) FROM local_messages")[0][0]
        msgs = json.loads(self.req("/api/messages?tail=2")[1])["messages"]
        self.assertLessEqual(len(msgs), 2)
        last = msgs[-1]
        self.assertEqual((last["id"], last["meta"], last["body"]), (lid, "🗣️ מדבר: ספק · מודל", "הגוף של התשובה"))
        self.assertEqual(ap.split_meta("בלי מטא")[0], "")
        seen = []
        orig = ap.urllib.request.urlopen

        def spy(req, *a, **k):
            seen.append(req.data)
            return orig(req, *a, **k)
        ap.urllib.request.urlopen = spy
        try:
            self.assertEqual(self.req(f"/api/tts/{lid}.ogg")[0], 200)
        finally:
            ap.urllib.request.urlopen = orig
        sent = [json.loads(s)["text"] for s in seen if s and b"text" in s]
        self.assertEqual(sent, ["הגוף של התשובה"])  # שורת המטא לא מוקראת

    def test_sse_delivers_new_rows(self):
        last = self.db("SELECT COALESCE(MAX(id),0) FROM local_messages")[0][0]
        got = []

        def reader():
            r = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/events?after={last}", headers={"Authorization": "Bearer " + self.token})
            with urllib.request.urlopen(r, timeout=15) as resp:
                for line in resp:
                    if line.startswith(b"data:"):
                        got.append(json.loads(line[5:].decode("utf-8")))
                        return
        t = threading.Thread(target=reader, daemon=True)
        t.start()
        time.sleep(1.5)
        self.db("INSERT INTO local_messages (chat, at, role, text, files) VALUES ('local', '2026-12-01T02:00:00', 'tool', 'מזרם', '[]')")
        t.join(8)
        self.assertTrue(got and got[0]["text"] == "מזרם")

    def test_timeline_merges_sources_sorted(self):
        today = time.strftime("%Y-%m-%d")
        self.db("INSERT INTO local_messages (chat, at, role, text, files) VALUES ('local', ?, 'me', 'שאלת בדיקה', '[]')", today + "T10:00:00")
        items = json.loads(self.req("/api/timeline?day=" + today)[1])["items"]
        kinds = {i["kind"] for i in items}
        self.assertIn("app", kinds)
        self.assertIn("whatsapp", kinds)
        wa = [i for i in items if i["kind"] == "whatsapp"][0]
        self.assertEqual(wa["source"]["name"], "קבוצת בדיקה")
        self.assertEqual(wa["source"]["type"], "group")
        self.assertEqual([i["ts"] for i in items], sorted(i["ts"] for i in items))
        self.assertEqual(self.req("/api/timeline?day=not-a-day")[0], 400)

    def test_tts_cached(self):
        self.db("INSERT INTO local_messages (chat, at, role, text, files) VALUES ('local', '2026-12-01T03:00:00', 'tool', '**שלום** עולם https://x.y 😀', '[]')")
        lid = self.db("SELECT MAX(id) FROM local_messages")[0][0]
        FakeTTS.hits = 0
        c1, b1 = self.req(f"/api/tts/{lid}.ogg")
        c2, b2 = self.req(f"/api/tts/{lid}.ogg")
        self.assertEqual((c1, c2, len(b1), len(b2)), (200, 200, 400, 400))
        self.assertEqual(FakeTTS.hits, 1)  # הבקשה השנייה מהמטמון
        self.assertEqual(ap.tts_clean("**שלום** עולם https://x.y 😀"), "שלום עולם")
        mine = self.db("SELECT MAX(id) FROM local_messages WHERE role='me'")[0][0]
        self.assertEqual(self.req(f"/api/tts/{mine}.ogg")[0], 404)  # אין קול להודעות של יקיר עצמו

    def test_rate_limit(self):
        old = ap.RATE_MAX
        try:
            ap.RATE_MAX = 3
            ap._rate.clear()
            codes = [self.req("/api/msg", "POST", json.dumps({"text": "א"}).encode())[0] for _ in range(5)]
            self.assertIn(429, codes)
        finally:
            ap.RATE_MAX = old
            ap._rate.clear()


if __name__ == "__main__":
    unittest.main()
