"""Compression of the AI's own earlier answers for the context (owner 23.11 evening: "you can compress the AI's text a lot, so
it knows how to open it right" — a trial, on Groq first, with the typed context). LLMLingua-2 (Microsoft, open source) keeps the
words that carry the meaning and drops the rest; the owner's own words are never compressed.

Runs in its own environment on drive Y (torch + the model, ~2.5GB; not in the agent's environment):
  Y:/YB-tools/llmlingua/.venv/Scripts/python.exe -X utf8 tools/compress_server.py      -> http://127.0.0.1:8797
  POST /compress {"text": "...", "rate": 0.5}  ->  {"text": "...", "before": n, "after": n, "seconds": s}
  GET  /health                                 ->  {"ok": true, "model": "..."}
The agent starts it when needed (agent.compress_text) and falls back to the original text on any failure."""
import json
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ.setdefault("HF_HOME", "Y:/YB-tools/llmlingua/hf")
MODEL = "microsoft/llmlingua-2-xlm-roberta-large-meetingbank"
PORT = int(os.environ.get("YB_COMPRESS_PORT", "8797"))
_c = None


def compressor():
    global _c
    if _c is None:
        from llmlingua import PromptCompressor
        _c = PromptCompressor(model_name=MODEL, use_llmlingua2=True, device_map="cpu")
    return _c


# never compressed (the first real test, 23.11: "agent.py" came back as "agent. py" — a broken path breaks the owner's full-path
# rule): paths, URLs, file names, model ids, dates and times, numbers with units
KEEP = re.compile(r"(?:[A-Za-z]:[\\/]|https?://|~/|\.{0,2}/)[^\s\"'<>|]+|[\w.-]+\.(?:py|md|json|jsonl|db|log|txt|pdf|png|go|js|html|cmd|ps1|exe)\b"
                  r"|[\w-]+/[\w.:-]+|\d{1,2}[./]\d{1,2}(?:[./]\d{2,4})?(?: \d{1,2}:\d{2}(?::\d{2})?)?|\d{1,2}:\d{2}")


def compress(text, rate=0.5):
    """Only the plain words between the kept pieces are compressed; every kept piece comes back exactly as it was."""
    t0 = time.time()
    parts, last = [], 0
    for m in KEEP.finditer(text):
        parts += [("w", text[last:m.start()]), ("k", m.group(0))]
        last = m.end()
    parts.append(("w", text[last:]))
    out = []
    for kind, s in parts:
        if kind == "w" and len(s.strip()) > 60:
            got = compressor().compress_prompt(s, rate=float(rate), force_tokens=["\n", "?", "!"], drop_consecutive=True).get("compressed_prompt")
            out.append(" " + (got or s).strip() + " ")
        else:
            out.append(s)
    got = re.sub(r"[ \t]{2,}", " ", "".join(out)).strip()
    return {"text": got, "before": len(text), "after": len(got), "seconds": round(time.time() - t0, 2)}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/health":
            return self._send({"ok": True, "model": MODEL, "loaded": _c is not None})
        self._send({"error": "not found"}, 404)

    def do_POST(self):
        if self.path != "/compress":
            return self._send({"error": "not found"}, 404)
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8"))
            self._send(compress(body["text"], body.get("rate", 0.5)))
        except Exception as e:
            self._send({"error": f"{type(e).__name__}: {str(e)[:200]}"}, 500)


if __name__ == "__main__":
    if "--once" in sys.argv:  # a check from the command line: python compress_server.py --once "טקסט"
        print(json.dumps(compress(sys.argv[-1]), ensure_ascii=False))
        sys.exit(0)
    compressor()  # load the model before listening, so the first request is not slow
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
