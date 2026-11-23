"""Access to the desktop's Y: drive from the laptop (owner 23.11.2026 19:19): the bridge uses the same ssh key as the owner
(`Host ybhw` in ~/.ssh/config, Tailscale). Read-only: list / cat / get. Nothing is written or deleted on Y.

    uv run -q --no-project python -I -X utf8 tools/y_remote.py ls  "YB-bridge-memory/_bridge"
    uv run -q --no-project python -I -X utf8 tools/y_remote.py cat "YB-bridge-memory/_bridge/topics-index.md"
    uv run -q --no-project python -I -X utf8 tools/y_remote.py get "YB-bridge-memory/_bridge/topics-index.md" <local file>

On the desktop itself (Y: is local) it reads the drive directly.
"""
import os
import socket
import subprocess
import sys

HOST = "ybhw"
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", HOST]


def _local():
    return socket.gethostname().upper() == "YB-PC-HW"


def _win(rel):
    rel = rel.replace("/", "\\").lstrip("\\")
    if rel.upper().startswith("Y:\\"):
        rel = rel[3:]
    if ".." in rel.split("\\"):
        sys.exit("path must stay inside Y:")
    return "Y:\\" + rel


def main(argv):
    if len(argv) < 2 or argv[0] not in ("ls", "cat", "get"):
        sys.exit(__doc__)
    cmd, path = argv[0], _win(argv[1])
    if _local():
        if cmd == "ls":
            print("\n".join(sorted(os.listdir(path))))
        elif cmd == "cat":
            sys.stdout.buffer.write(open(path, "rb").read())
        else:
            open(argv[2], "wb").write(open(path, "rb").read())
        return 0
    if cmd == "ls":
        r = subprocess.run(SSH + [f'dir /b "{path}"'], capture_output=True)
        sys.stdout.buffer.write(r.stdout.replace(b"\r\n", b"\n"))
    elif cmd == "cat":
        r = subprocess.run(SSH + [f'type "{path}"'], capture_output=True)
        sys.stdout.buffer.write(r.stdout)
    else:
        if len(argv) < 3:
            sys.exit("get needs a local file name")
        r = subprocess.run(["scp", "-q", "-o", "BatchMode=yes", f"{HOST}:{path.replace(chr(92), '/')}", argv[2]])
    return r.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
