"""שרת ניקוד קבוע (יקיר 28.11: "כל הודעה שנכתבת על ידי הגשר או בינה החוצה לאדם אחר תנוקד באופן אוטומטי"). מחזיק את מודל Nakdimon טעון (Python 3.12), כך שניקוד הודעה
לוקח שברירי שנייה ולא 6 שניות. מאזין רק ב-127.0.0.1:8803.

    py -3.12 -X utf8 tools/nikud_daemon.py            (מופעל בלי חלון על ידי tools/nikud_client.py לפי הצורך)
POST /nikud  {"lines": ["שורה", ...]} -> {"lines": [...]}      GET /ping -> ok"""
import http.server
import json
import re
import sys

PORT = 8803
_HEB = re.compile(r"[א-ת]")


def _model():
    from nakdimon.predict import predict
    from nakdimon import hebrew
    return predict, hebrew


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        self._send({"ok": True}) if self.path.startswith("/ping") else self._send({}, 404)

    def do_POST(self):
        try:
            data = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8"))
            predict, hebrew = _model()
            out = [predict(hebrew.remove_niqqud(x), maxlen=max(64, ((len(x) + 63) // 64) * 64)) if _HEB.search(x) else x for x in data.get("lines", [])]  # ברירת המחדל מרפדת ל-10,000 תווים ואיטית פי עשרות
            self._send({"lines": out})
        except Exception as e:  # noqa: BLE001
            self._send({"error": f"{type(e).__name__}: {e}"}, 500)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    _model()  # טעינה מוקדמת
    http.server.ThreadingHTTPServer.allow_reuse_address = False
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print("nikud daemon on", PORT, flush=True)
    srv.serve_forever()
