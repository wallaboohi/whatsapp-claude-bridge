"""One Python for every tool of the bridge (owner 28.11: "תטפל בהפרשי סביבת פייטון בכל הצדדים הקשורים לגשר, שלא ניתקל בבעיות גרסאות, זה מבזבז המון זמן בכל שינוי").

The facts (measured 28.11): the bridge's own interpreter is agent/.venv (Python 3.14.10, the same minor version as the laptop's); the MCP tool server has its
own pinned venv (whatsapp-mcp-server/.venv, 3.11, FastMCP only); the "python" on the PATH of a plain shell is the Windows Store 3.13 with NO packages, which is
what made tools fail "by version" when someone ran them by hand. The rule that ends it: tools are run with the bridge's interpreter, never with the PATH one.

    python tools/pyenv.py path            prints the bridge interpreter (use it:  "$(python tools/pyenv.py path)" tools/x.py)
    python tools/pyenv.py check [--fix]   every package the tools need (tools/requirements-bridge.txt) imports in the bridge interpreter; --fix installs the
                                          missing ones with uv; also the versions of every interpreter on this computer and on the laptop (read-only)
    python tools/pyenv.py run <script> [args]   runs a script with the bridge interpreter, -X utf8

bridge_python() is what other code imports so that no file hard-codes a path. The report: agent/home/PYTHON-ENV.md (Shmulik refreshes it).
"""
import importlib
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
MANIFEST = ROOT + "/tools/requirements-bridge.txt"
DOC = ROOT + "/agent/home/PYTHON-ENV.md"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# package (pip name) -> import name, where they differ
IMPORT_NAME = {"google-api-python-client": "googleapiclient", "google-auth-oauthlib": "google_auth_oauthlib", "pillow": "PIL", "pymupdf": "fitz",
               "opencv-python": "cv2", "faster-whisper": "faster_whisper", "edge-tts": "edge_tts"}


def bridge_python():
    """The interpreter every tool runs with: agent/.venv, else the interpreter that runs this file."""
    for c in (ROOT + "/agent/.venv/Scripts/python.exe", ROOT + "/agent/.venv/bin/python"):
        if os.path.exists(c):
            return c
    return sys.executable


def wanted():
    try:
        return [l.split("#")[0].strip() for l in open(MANIFEST, encoding="utf-8") if l.split("#")[0].strip()]
    except OSError:
        return []


def missing(py=None):
    py = py or bridge_python()
    names = [IMPORT_NAME.get(p.lower(), p.lower().replace("-", "_")) for p in wanted()]
    code = "import importlib,json;m=[];\nfor n in %r:\n  try: importlib.import_module(n)\n  except Exception: m.append(n)\nprint(json.dumps(m))" % names
    r = subprocess.run([py, "-I", "-c", code], capture_output=True, text=True, timeout=120, creationflags=NO_WINDOW)
    try:
        bad = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return wanted()
    back = {IMPORT_NAME.get(p.lower(), p.lower().replace("-", "_")): p for p in wanted()}
    return [back.get(b, b) for b in bad]


def version(py):
    try:
        r = subprocess.run([py, "-I", "-c", "import sys;print(sys.version.split()[0])"], capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
        return (r.stdout or "?").strip()
    except Exception:
        return "?"


def interpreters():
    rows = [("הסוכן והכלים (הקובע)", bridge_python()), ("שרת הכלים (FastMCP, נעול)", ROOT + "/whatsapp-mcp-server/.venv/Scripts/python.exe"),
            ("python ב-PATH של מעטפת (בלי חבילות, לא להשתמש)", "python")]
    return [(n, p, version(p)) for n, p in rows]


def peer_versions():
    try:
        r = subprocess.run(["ssh", "-o", "ConnectTimeout=8", "4-MINE", "python --version"], capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
        return [l.strip() for l in (r.stdout + r.stderr).splitlines() if l.startswith("Python")][:1]
    except Exception:
        return []


def check(fix=False):
    miss = missing()
    done = []
    if miss and fix:
        r = subprocess.run(["uv", "pip", "install", "--python", bridge_python(), *miss], capture_output=True, text=True, timeout=900, creationflags=NO_WINDOW)
        done = miss
        miss = missing()
    rows = interpreters()
    peer = peer_versions()
    L = ["# סביבת Python של הגשר (נוצר אוטומטית ע\"י `tools/pyenv.py`)", "",
         "**הכלל:** כל כלי רץ עם המפרש של הגשר (`agent/.venv`), לא עם `python` שב-PATH. `python tools/pyenv.py run <קובץ>` עושה זאת, ו-`python tools/pyenv.py path` מדפיס את הנתיב.", "",
         "## המפרשים"] + [f"- {n}: Python {v} — `{p}`" for n, p, v in rows]
    L += [f"- הלפטופ (מראה): {peer[0] if peer else 'לא ענה'}", "",
          f"## חבילות הכלים (`tools/requirements-bridge.txt`, {len(wanted())})"]
    L += [f"- חסרות במפרש של הגשר: {', '.join(miss)}" if miss else "- הכל מותקן במפרש של הגשר"]
    if done:
        L.append(f"- הותקנו עכשיו: {', '.join(done)}")
    desk = [v for _, _, v in rows[:1]]
    if peer and desk and peer[0].split()[-1].rsplit(".", 1)[0] != desk[0].rsplit(".", 1)[0]:
        L.append(f"- ⚠️ הגרסה הראשית של הלפטופ ({peer[0]}) שונה מהנייח ({desk[0]})")
    with open(DOC, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L) + "\n")
    return {"missing": miss, "installed_now": done, "interpreters": [(n, v) for n, _, v in rows], "peer": peer}


if __name__ == "__main__":
    a = sys.argv[1:] or ["check"]
    if a[0] == "path":
        print(bridge_python())
    elif a[0] == "run":
        sys.exit(subprocess.call([bridge_python(), "-X", "utf8"] + a[1:]))
    else:
        print(json.dumps(check("--fix" in a), ensure_ascii=False))
