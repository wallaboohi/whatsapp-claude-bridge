"""שרת הווקמן: מגיש לטלפון את תור ההקראות כנגן קטן בדפדפן (יקיר 29.11). בלי ADB ובלי Termux: הטלפון מושך את הקבצים ומשמיע בעצמו.

כתובות: 127.0.0.1 (בלי טוקן) וכתובת ה-Tailscale של הנייח (עם טוקן: secrets/walkman.token, נשמר כעוגייה בכניסה הראשונה). פורט 8806.
    python tools/walkman_server.py          מפעיל (אם הפורט תפוס, יוצא בשקט: מופע אחד)
    python tools/walkman_server.py url      מדפיס את הכתובת עם הטוקן (סוד: לא לשתף)"""
import http.server
import json
import os
import secrets
import subprocess
import sys
import threading
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
import walkman as wm  # noqa: E402

PORT = 8806
TOKEN_FILE = ROOT + "/secrets/walkman.token"
PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "walkman_page.html")


def token():
    try:
        t = open(TOKEN_FILE, encoding="utf-8").read().strip()
        if t:
            return t
    except OSError:
        pass
    t = secrets.token_urlsafe(18)
    os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
    open(TOKEN_FILE, "w", encoding="utf-8").write(t)
    return t


def tailscale_ip():
    try:
        r = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=10, creationflags=0x08000000)
        return (r.stdout or "").strip().splitlines()[0]
    except Exception:  # noqa: BLE001
        return ""


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _authed(self):
        if self.client_address[0] in ("127.0.0.1", "::1"):
            return True
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        ck = self.headers.get("Cookie", "")
        t = token()
        return q.get("t", [""])[0] == t or f"wm={t}" in ck

    def _send(self, body, code=200, ctype="application/json; charset=utf-8", extra=None):
        b = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(b)

    def do_GET(self):
        if not self._authed():
            return self._send({"error": "no access"}, 403)
        u = urllib.parse.urlparse(self.path)
        if u.path == "/":
            html = open(PAGE, "rb").read()
            return self._send(html, ctype="text/html; charset=utf-8", extra={"Set-Cookie": f"wm={token()}; Path=/; Max-Age=31536000; SameSite=Strict"})
        if u.path == "/api/queue":
            return self._send({"items": wm.items(), "mode": wm.mode()})
        if u.path.startswith("/audio/") and u.path.endswith(".ogg"):
            iid = os.path.basename(u.path)[:-4]
            p = f"{wm.AUDIO}/{iid}.ogg"
            if not iid.isdigit() or not os.path.exists(p):
                return self._send({"error": "not found"}, 404)
            size = os.path.getsize(p)
            start, end, code = 0, size - 1, 200
            rng = self.headers.get("Range", "")
            if rng.startswith("bytes="):
                a, _, b = rng[6:].partition("-")
                start = int(a) if a else max(0, size - int(b))
                end = min(int(b), size - 1) if (a and b) else size - 1
                code = 206
            with open(p, "rb") as f:
                f.seek(start)
                data = f.read(end - start + 1)
            extra = {"Accept-Ranges": "bytes"}
            if code == 206:
                extra["Content-Range"] = f"bytes {start}-{end}/{size}"
            return self._send(data, code, "audio/ogg", extra)
        return self._send({"error": "not found"}, 404)

    def do_POST(self):
        if not self._authed():
            return self._send({"error": "no access"}, 403)
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8") or "{}")
        except ValueError:
            d = {}
        if self.path == "/api/status" and d.get("status") in ("new", "played", "dismissed"):
            wm.set_status(str(d.get("id", "")), d["status"])
            return self._send({"ok": True})
        if self.path == "/api/stopwa":  # עצירת הקראה מתפרצת בטלפון
            try:
                import wa_transport
                wa_transport.stop()
                return self._send({"ok": True})
            except Exception as e:  # noqa: BLE001
                return self._send({"ok": False, "error": str(e)[:100]}, 500)
        if self.path == "/api/reset":
            return self._send({"ok": True, "dismissed": wm.reset_queue()})
        return self._send({"error": "bad request"}, 400)


def serve(host):
    http.server.ThreadingHTTPServer.allow_reuse_address = False
    http.server.ThreadingHTTPServer.daemon_threads = True
    srv = http.server.ThreadingHTTPServer((host, PORT), H)
    srv.serve_forever()


if __name__ == "__main__":
    if sys.stdout:  # pythonw: אין stdout
        sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["url"]:
        print(f"http://{tailscale_ip() or '127.0.0.1'}:{PORT}/?t={token()}")
        sys.exit(0)
    token()
    hosts = ["127.0.0.1"] + ([tailscale_ip()] if tailscale_ip() else [])
    threads = []
    for h in hosts:
        t = threading.Thread(target=serve, args=(h,), daemon=True)
        t.start()
        threads.append(t)
    for t in threads:
        t.join()
