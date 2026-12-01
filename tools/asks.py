"""Owner 19.11.2026 21:14: the open-topics mechanism from the command line (for any AI working for the owner).

    uv run -q --no-project python -I -X utf8 tools/asks.py list [chat]
    uv run -q --no-project python -I -X utf8 tools/asks.py done <id> "<what was done + commit>"
    uv run -q --no-project python -I -X utf8 tools/asks.py not <id> "<why it will not be done>"
    uv run -q --no-project python -I -X utf8 tools/asks.py open <id>
    uv run -q --no-project python -I -X utf8 tools/asks.py sync        (close what commits cite)
"""
import json
import os
import socket
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "agent"))
import asks  # noqa: E402


PEER_PY = "<<YB_HOME_FWD>>/AppData/Local/Python/bin/python.exe"  # not uv: uv fails over ssh (error 448)
PEER_TOOL = "<<YB_HOME_FWD>>/whatsapp-mcp/tools/asks.py"


def _on_laptop():
    return socket.gethostname().lower() in ("lap-yakir", "4-mine") and not os.environ.get("WA_ASKS_LOCAL")


def _forward(argv):
    """Owner 24.11 22:40 (#561): the live agent.db is on the desktop; the laptop's copy is a stale mirror, so 'done #557' said
    'not found'. On the laptop the command runs on the desktop (ssh ybhw); the arguments travel as JSON on stdin (Hebrew-safe)."""
    r = subprocess.run(["ssh", "-o", "ConnectTimeout=15", "ybhw", f'"{PEER_PY}" -I -X utf8 {PEER_TOOL} --stdin'],
                       input=json.dumps(argv, ensure_ascii=False).encode("utf-8"), capture_output=True, timeout=120)
    sys.stdout.buffer.write(r.stdout)
    if r.returncode not in (0, 1):
        sys.stderr.write("asks: failed to reach the desktop (ssh ybhw): " + r.stderr.decode("utf-8", "replace")[-300:] + "\n")
    return r.returncode


def main(argv):
    if argv and argv[0] == "--stdin":
        argv = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    elif _on_laptop():
        return _forward(argv)
    if not argv or argv[0] == "list":
        print(asks.report(argv[1] if len(argv) > 1 else None))
        return 0
    if argv[0] == "sync":
        print(f"closed by commits: {asks.sync_commits()}")
        return 0
    if argv[0] == "answered":  # owner 01.12.2026: a question that was answered is not an open topic
        rows = asks.close_answered(dry="--dry" in argv)
        print(("would close" if "--dry" in argv else "closed") + f" {len(rows)}")
        for i, t in rows:
            print(f"  #{i} {t[:80]}")
        return 0
    if argv[0] in ("done", "not", "open", "coded", "dup") and len(argv) >= 2:
        ok = asks.close(int(argv[1].lstrip("#")), argv[0], note=" ".join(argv[2:]))
        print(("ok: #" + argv[1] + " -> " + asks.STATUS_HE[argv[0]]) if ok else "not found: #" + argv[1])
        return 0 if ok else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
