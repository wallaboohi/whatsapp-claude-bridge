"""Call any tool of the bridge's MCP tool server straight from the shell (owner 28.11: "תשיג MCP לשירות הווצאפ בעצמך").

A Claude Code session loses its own MCP connection when the tool server restarts ("Connection closed") and only the owner can reconnect it (/mcp). This is
the bridge's own way in, the same one the direct providers use (agent/bridge_direct.py McpStdio): code, no session, no AI.

    python tools/pyenv.py run tools/bridge_call.py list                         every tool name
    python tools/pyenv.py run tools/bridge_call.py <tool> '{"arg": "value"}'    one call, prints the result
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "agent"))
import bridge_direct as bd  # noqa: E402


def main(a):
    mcp = bd.MCP
    if not a or a[0] == "list":
        print("\n".join(sorted(t["name"] for t in mcp.tools())))
        return
    args = json.loads(a[1]) if len(a) > 1 else {}
    print(mcp.call(a[0], args, timeout=300))


if __name__ == "__main__":
    main(sys.argv[1:])
