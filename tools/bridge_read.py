"""Runs on the desktop (where the live bridge is). Reads a JSON request from stdin, calls the local bridge API and prints the JSON answer.
Used by whatsapp-mcp-server/whatsapp.py when it runs on the laptop (owner 25.11.2026, #596). stdlib only (no uv: error 448 over ssh).
stdin: {"endpoint": "read"|"status", "payload": {...}}"""
import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "http://127.0.0.1:8765/api"


def main():
    req = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    if req.get("endpoint") not in ("read", "status"):
        print(json.dumps({"success": False, "error": "endpoint not allowed (reads only)"}))
        return 2
    token = open(os.path.join(ROOT, "whatsapp-bridge", "store", "api_token")).read().strip()
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    data = json.dumps(req.get("payload") or {}, ensure_ascii=False).encode("utf-8") if req["endpoint"] == "read" else None
    r = urllib.request.Request(f"{BASE}/{req['endpoint']}", data=data, headers=headers, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(r, timeout=30) as resp:
        body = resp.read().decode("utf-8")
    sys.stdout.buffer.write(body.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
