"""The bridge's tools for Claude Code inside a PRIVATE group (Rita's, Rif's) — owner 28.11: "Claude is the default of both, with every tool".

Claude Code runs restricted (its own file tools stay in the group's folder); the bridge's tools reach it through this small MCP server,
which is the same door the direct providers use: bridge_tools (contents / one definition) and bridge_call (run a tool by name) go through
bridge_direct.call_tool, so private_refusal keeps the owner's messages, contacts, phone and mail out, and the WhatsApp tools see only this
chat (WA_CHAT_SCOPE). Started by agent.py with env WA_CHAT (the group's JID) and WA_SLUG (its guest-folder name). Plain JSON-RPC over stdio."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bridge_direct as bd  # noqa: E402

CHAT = os.environ.get("WA_CHAT", "")
bd.CTX.update(private=True, chat=CHAT, slug=os.environ.get("WA_SLUG", ""), kiosk=os.environ.get("WA_KIOSK") == "1", provider="claude")
MCP = bd.mcp_for(CHAT)

TOOLS = [
    {"name": "bridge_tools", "description": "Without a name: the table of contents of every bridge tool (one line each). With a name: that tool's full definition.",
     "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}}},
    {"name": "bridge_call", "description": "Run a bridge tool by name with its arguments (an object). A script of the bridge: name \"tools/<x>.py\" with args {\"args\": [...]}.",
     "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}, "args": {"type": "object"}}, "required": ["name"]}},
]


def call(name, args):
    if name == "bridge_tools":
        n = (args or {}).get("name")
        return bd.definition("claude", n, MCP) if n else bd.contents("claude", MCP)
    if name == "bridge_call":
        return bd.call_tool("claude", (args or {}).get("name") or "", (args or {}).get("args") or {}, MCP)
    return f"אין כלי בשם {name}"


def reply(i, result=None, error=None):
    msg = {"jsonrpc": "2.0", "id": i}
    msg["error" if error else "result"] = error or result
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        try:
            m = json.loads(line)
        except ValueError:
            continue
        i, method = m.get("id"), m.get("method")
        if i is None:
            continue  # a notification
        if method == "initialize":
            reply(i, {"protocolVersion": (m.get("params") or {}).get("protocolVersion") or "2025-06-18", "capabilities": {"tools": {}},
                      "serverInfo": {"name": "bridge", "version": "1"}})
        elif method == "tools/list":
            reply(i, {"tools": TOOLS})
        elif method == "tools/call":
            p = m.get("params") or {}
            try:
                text = str(call(p.get("name"), p.get("arguments") or {}))
            except Exception as e:  # noqa: BLE001
                text = f"שגיאה בכלי: {str(e)[:300]}"
            reply(i, {"content": [{"type": "text", "text": text[:bd.OUT_CAP]}]})
        elif method == "ping":
            reply(i, {})
        else:
            reply(i, error={"code": -32601, "message": "unknown method"})


if __name__ == "__main__":
    main()
