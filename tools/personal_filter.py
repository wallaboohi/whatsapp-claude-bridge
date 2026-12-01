"""git clean/smudge filter: personal values live in the personal-data layer, never in the code (owner 1.12.2026).

Why: the owner's home path and phone number were typed into dozens of tool files, so every release stopped on the
personal-data check and almost no version reached git since the bridge exists. Instead of editing every file, git swaps the values at the door:
  clean  (on commit / add): the real value -> a token       (home path -> <<YB_HOME_FWD>>, phone -> <<YB_OWNER_PHONE>>)
  smudge (on checkout)    : the token -> the real value     (so the working copy on this computer keeps running as before)
The real values come from the personal layer (not from code): personal.json in Y:/YB-bridge-memory/personal-data/config, else agent/home/personal.json,
else derived (the home folder of the current user). Binary files pass through untouched. A value that is not known on this computer is left as its token.

    python tools/personal_filter.py clean|smudge < in > out      (git calls it; see .gitattributes and tools/install_git_hooks.py)
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
LAYER = os.environ.get("PERSONAL_JSON") or "Y:/YB-bridge-memory/personal-data/config/personal.json"
LOCAL = ROOT + "/agent/home/personal.json"


def values():
    """token -> real value, longest forms first (so C:\\\\Users\\\\x is replaced before C:\\Users\\x)."""
    cfg = {}
    for p in (LAYER, LOCAL):
        try:
            cfg.update(json.load(open(p, encoding="utf-8")))
        except (OSError, ValueError):
            pass
    home = (cfg.get("home") or os.path.expanduser("~")).replace("\\", "/").rstrip("/")
    out = [("<<YB_HOME_BS2>>", home.replace("/", "\\\\")), ("<<YB_HOME_BS1>>", home.replace("/", "\\")), ("<<YB_HOME_FWD>>", home)]
    phone = str(cfg.get("owner_phone") or os.environ.get("YB_OWNER_PHONE") or "").strip()
    if len(phone) >= 9:
        out.append(("<<YB_OWNER_PHONE>>", phone))
    return out


def convert(data, mode, vals=None):
    if b"\x00" in data:  # binary: untouched
        return data
    for token, real in (vals if vals is not None else values()):
        if not real:
            continue
        a, b = (real, token) if mode == "clean" else (token, real)
        data = data.replace(a.encode("utf-8"), b.encode("utf-8"))
    return data


def main(argv):
    mode = argv[1] if len(argv) > 1 else ""
    if mode not in ("clean", "smudge"):
        sys.stderr.write(__doc__)
        return 2
    sys.stdout.buffer.write(convert(sys.stdin.buffer.read(), mode))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
