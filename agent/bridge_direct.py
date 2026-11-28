"""The bridge talks to an AI provider by itself (owner 21.11, OWNER-SPEC.md sections 1-5, 14).

No Claude Code and no translator in between: the bridge sends the provider a short connection message (what the bridge is + a table of
contents of its tools), the bridge rules, the last messages and the current message, in the provider's own (OpenAI-style) format.
The provider gets three small tools and reaches every bridge tool through them:
  bridge_tools  - without a name: the table of contents; with a name: that tool's full definition
  bridge_call   - run a tool by name
  save_tool     - save a tool the provider downloaded or wrote into its own toolbox, to use it next time
The tools belong to the bridge and never depend on a provider: the WhatsApp tools (the bridge's MCP server, spoken to over stdio),
files / commands / web search / web pages, and each provider's own toolbox (tools/box/<provider>/<tool>/; shared: tools/box/shared/).
Every request and every tool use is logged per provider (agent/providers/<provider>/requests.log, tools.log).
This module imports nothing from agent.py; agent.py calls run() and turns DirectError into its own provider errors."""
import fnmatch
import glob
import html
import json
import os
import queue
import re
import shlex
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import answer_guard

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PROVIDERS_DIR = os.path.join(HERE, "providers")
SHARED = "shared"
CLAUDE_HOME_PROVIDERS = ("claude", "claude_work")  # owner 21.11 12:37: providers 1 and 12 stay where they are (agent/home)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) yb-bridge/1.0"  # Groq answers 403 (error 1010) to a request without one
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MAX_ROUNDS = 12
OUT_CAP = 20000
OLD_TOOL_CAP = 600  # owner 22.11: a tool result of an earlier round, sent again in short
SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", ".claude"}


class DirectError(Exception):
    """A provider refused or failed; `raw` is its own text (for the agent's classify_down), `code` the HTTP status (0 = no answer)."""
    def __init__(self, code, raw):
        super().__init__(f"{code}: {raw[:200]}")
        self.code, self.raw = code, raw


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _append(path, row):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _safe_name(name):
    return re.sub(r"[^A-Za-z0-9_\-]", "_", str(name or ""))[:60]


# ---------------------------------------------------------------- folders and the table of contents

def provider_dir(name):
    if name in CLAUDE_HOME_PROVIDERS:
        return os.path.join(HERE, "home")
    return os.path.join(PROVIDERS_DIR, _safe_name(name))


def toolbox_dir(name):
    """Owner 27.11: every provider toolbox lives under tools/box/<provider>/<tool>/ (one tree with all of the bridge tools)."""
    root = os.path.dirname(os.path.dirname(PROVIDERS_DIR))
    return os.path.join(root, "tools", "box", SHARED if name == SHARED else _safe_name(name))


def _rel(path):
    root = os.path.dirname(os.path.dirname(PROVIDERS_DIR))
    return os.path.relpath(path, root).replace("\\", "/")


def ensure_folders(provider_names):
    """A folder for every provider (its files, its toolbox, its logs), the shared toolbox, and INDEX.md. Providers 1 and 12 keep
    agent/home. Never deletes or moves anything; returns the folders it created."""
    made = []
    for name in list(provider_names) + [SHARED]:
        if name in CLAUDE_HOME_PROVIDERS or name == "auto":
            continue
        tb = toolbox_dir(name)
        if not os.path.isdir(tb):
            os.makedirs(tb, exist_ok=True)
            made.append(tb)
        pd = os.path.join(PROVIDERS_DIR, SHARED if name == SHARED else _safe_name(name))
        os.makedirs(pd, exist_ok=True)
        readme = os.path.join(pd, "README.md")
        if name != SHARED and not os.path.exists(readme):
            with open(readme, "w", encoding="utf-8") as f:
                f.write(f"# {name}\n\nהקבצים וההוראות של הספק הזה בגשר. ארגז הכלים שלו: `tools/`. "
                        "השימוש בכלים: `tools.log`. הבקשות: `requests.log`.\n")
    write_index(provider_names)
    return made


def _box_tools(box):
    out = []
    for meta in sorted(glob.glob(os.path.join(box, "*", "tool.json"))):
        try:
            d = json.load(open(meta, encoding="utf-8"))
            d["_dir"] = os.path.dirname(meta)
            out.append(d)
        except (OSError, ValueError):
            continue
    return out


def write_index(provider_names):
    """agent/providers/INDEX.md: every provider's folder, its tools and where it writes; written by the bridge, not by hand."""
    lines = ["# תוכן העניינים של ארגזי הכלים בגשר", "", f"_נכתב אוטומטית על ידי הגשר ({_now()}). לא לערוך ביד._", "",
             "כלי הגשר (שייכים לגשר, לא לספק): כלי הווצאפ (שרת ה-MCP של הגשר), קבצים ופקודות, חיפוש ברשת וקריאת דף. "
             "ספק מגיע אליהם דרך `bridge_tools` / `bridge_call` ושומר כלי משלו דרך `save_tool`.", "",
             "| ספק | תיקייה | כלים משלו | כותב ל |", "|---|---|---|---|"]
    for name in list(provider_names) + [SHARED]:
        if name == "auto":
            continue
        if name in CLAUDE_HOME_PROVIDERS:
            lines.append(f"| {name} | `agent/home` (נשאר במקומו) | — | `agent/home` |")
            continue
        rel = _rel(os.path.join(PROVIDERS_DIR, SHARED if name == SHARED else _safe_name(name)))
        box_rel = _rel(toolbox_dir(name))
        tools = ", ".join(t.get("name", "?") for t in _box_tools(toolbox_dir(name))) or "—"
        lines.append(f"| {name} | `{rel}` | {tools} | `{box_rel}/`, `{rel}/tools.log`, `{rel}/requests.log` |")
    try:
        os.makedirs(PROVIDERS_DIR, exist_ok=True)
        with open(os.path.join(PROVIDERS_DIR, "INDEX.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    except OSError:
        pass


# ---------------------------------------------------------------- the WhatsApp tools: the bridge's MCP server over stdio

class McpStdio:
    """The bridge's own WhatsApp tool server, spoken to with plain JSON-RPC over stdio (no packages). One process, restarted when it dies."""

    def __init__(self, server_dir=None, python=None, env=None):
        self.env = env  # owner 28.11: a private group's server sees only its own chat (WA_CHAT_SCOPE)
        self.dir = server_dir or os.path.join(ROOT, "whatsapp-mcp-server")
        self.python = python or os.path.join(self.dir, ".venv", "Scripts", "python.exe")
        self.proc, self.lines, self.lock, self.n, self._tools = None, None, threading.Lock(), 0, None

    def _start(self):
        self.proc = subprocess.Popen([self.python, "main.py"], cwd=self.dir, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, encoding="utf-8", creationflags=NO_WINDOW,
                                     env=dict(os.environ, **self.env) if self.env else None)
        self.lines = queue.Queue()

        def pump(p, q):
            for line in p.stdout:
                q.put(line)
            q.put(None)
        threading.Thread(target=pump, args=(self.proc, self.lines), daemon=True).start()
        self._rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "yb-bridge", "version": "1"}})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})

    def _send(self, msg):
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    def _rpc(self, method, params, timeout=60):
        self.n += 1
        want = self.n
        self._send({"jsonrpc": "2.0", "id": want, "method": method, "params": params})
        end = time.time() + timeout
        while time.time() < end:
            try:
                line = self.lines.get(timeout=max(0.1, end - time.time()))
            except queue.Empty:
                break
            if line is None:
                raise RuntimeError("the WhatsApp tool server closed")
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("id") == want:
                return r
        raise RuntimeError(f"the WhatsApp tool server did not answer {method} in {timeout} s")

    def _ready(self):
        if not self.proc or self.proc.poll() is not None:
            self._tools = None
            self._start()

    def tools(self):
        with self.lock:
            if self._tools is None:
                self._ready()
                self._tools = (self._rpc("tools/list", {}).get("result") or {}).get("tools") or []
            return self._tools

    def call(self, name, args, timeout=120):
        with self.lock:
            self._ready()
            r = self._rpc("tools/call", {"name": name, "arguments": args or {}}, timeout=timeout)
        if r.get("error"):
            return "שגיאה: " + json.dumps(r["error"], ensure_ascii=False)
        parts = (r.get("result") or {}).get("content") or []
        return "\n".join(p.get("text", "") for p in parts if isinstance(p, dict)) or json.dumps(r.get("result"), ensure_ascii=False)


MCP = McpStdio()
_SCOPED = {}


def mcp_for(chat):
    """Owner 28.11 (Rita: "every tool of the bridge, but not my messages, my contacts or my mail"): the tool server of a private
    group runs with WA_CHAT_SCOPE, so every WhatsApp read sees that group's chat only."""
    if chat not in _SCOPED:
        _SCOPED[chat] = McpStdio(env={"WA_CHAT_SCOPE": chat})
    return _SCOPED[chat]


# What a private group may not reach: the owner's messages (other chats, the long-term history, the session notes), his contacts and
# people, his phone (calls, SMS, recordings) and his mail. Everything else of the bridge stays open to it.
PRIVATE_TOOLS = re.compile(r"^(phone_\w+|gmail_\w+|calendar_events|calendar_add|sms_\w+|list_recordings|topic_branch\w*|branch_search|call_transcript|list_transcripts|list_drafts|get_status|legal_\w+|desktop_search_files|calendar_list_reminders|context_health_audit|history_search|search_all|get_contact|search_contacts|list_chats|get_chat|get_direct_chat\w*|"
                           r"get_contact_chats|get_last_interaction|index_search|invoice_\w+|important_\w+|who_is_email|identity_\w+|tasks_list|task_add|task_done|agenda|drive_search|drive_send|expenses_month)$")
PRIVATE_SCRIPTS = re.compile(r"^(phone\w*|people|identity|sms\w*|gmail|contacts?|asks|branches|bridge_recording|history\w*|calendar\w*|"
                             r"segment\w*|wa_\w+|peer_sync|nas\w*|invoice\w*|google_api|gworkspace|identity_learn)$")
PRIVATE_PATHS = re.compile(r"(?i)(secrets|[\\/]\.claude|[\\/]\.ssh|credential|\.db\b|\.sqlite|whatsapp-bridge[\\/]store|phone|sms|gmail|contact|people|identit|handoff|segment|"
                           r"history|asks|[\\/]now\.md|learned\.md|memory[\\/]|^y:|[\\/]y:[\\/])")


def _private_may_write(target):
    """Owner 28.11: a private group writes only in its own guest folder; a kiosk group (Rif's) may also change its own mechanism's code."""
    t = os.path.abspath(_path(target)).replace("\\", "/").lower()
    home = ("c:/claudeguests/" + (CTX.get("slug") or "rita")).lower() + "/"
    if t.startswith(home):
        return True
    return bool(CTX.get("kiosk")) and t == os.path.join(ROOT, "tools", "kiosk_ledger.py").replace("\\", "/").lower()


def private_refusal(name, args):
    """'' = allowed; else why a private group may not use this tool (in Hebrew, for the AI to tell the user)."""
    if not CTX.get("private"):
        return ""
    why = "בקבוצה הזו אין גישה להודעות של יקיר, לאנשי הקשר שלו, לטלפון שלו ולמייל שלו (הגדרת יקיר 28.11)."
    if name == "run_command":
        return "שורת פקודה פתוחה לא זמינה בקבוצה הזו (היא פותחת את כל המחשב). " + why
    if PRIVATE_TOOLS.match(str(name)):
        return why
    path, _head = _script(name)
    if path and PRIVATE_SCRIPTS.match(os.path.splitext(os.path.basename(path))[0]):
        return why
    if name in ("read_file", "write_file", "edit_file", "list_files", "search_text"):
        target = str((args or {}).get("path") or "")
        if not target and name in ("list_files", "search_text"):
            return "בקבוצה הזו חיפוש קבצים רק בתיקייה של הקבוצה: תן path."
        if PRIVATE_PATHS.search(target.replace("\\", "/")):
            return why
        if name in ("write_file", "edit_file") and not _private_may_write(target):
            return "בקבוצה הזו כותבים רק בתיקייה של הקבוצה" + (" ובקוד מנגנון הקופה (tools/kiosk_ledger.py)" if CTX.get("kiosk") else "") + "."
        own = re.search(r"(?i)ClaudeGuests/([^/]+)", target.replace("\\", "/"))  # owner 28.11: a private group reaches only its own guest folder (Rita's, Rif's)
        if own and own.group(1).lower() != (CTX.get("slug") or "rita").lower():
            return why
    if name == "draft_message" and not str((args or {}).get("to") or "") in ("", CTX.get("chat")):
        return "בקבוצה הזו טיוטה רק לקבוצה עצמה. " + why
    return ""


# ---------------------------------------------------------------- the bridge's general tools (like Claude Code's, owned by the bridge)

def _path(p):
    p = os.path.expandvars(os.path.expanduser(str(p or "")))
    return p if os.path.isabs(p) else os.path.join(ROOT, p)


def tool_run_command(command, timeout=120):
    t = max(5, min(int(timeout or 120), 600))
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=t, creationflags=NO_WINDOW)
    return (f"exit {r.returncode}\n" + (r.stdout or "") + (("\n[stderr]\n" + r.stderr) if r.stderr.strip() else ""))[:OUT_CAP]


def tool_read_file(path, offset=0, limit=400):
    with open(_path(path), encoding="utf-8", errors="replace") as f:
        rows = f.read().splitlines()
    o, n = max(0, int(offset or 0)), max(1, min(int(limit or 400), 2000))
    return ("\n".join(f"{i + 1}\t{l}" for i, l in enumerate(rows[o:o + n], start=o)) + (f"\n… ({len(rows)} lines)" if len(rows) > o + n else ""))[:OUT_CAP * 2]


_PULLED = [0.0]


def _pull_before_code(p):
    """Owner 15.11 (a law for the whole bridge, in code 23.11 — RULES-TO-CODE 11): the owner may edit code at any moment, so before
    an AI changes a file of the bridge's code: `git pull --ff-only hub main` (at most once in 5 minutes). Not a fast-forward, or
    a local change in the way: the change is refused and the AI must stop and ask. Returns "" to go on, else the refusal."""
    ap = os.path.abspath(p)
    if (not ap.lower().startswith(os.path.abspath(ROOT).lower() + os.sep) or time.time() - _PULLED[0] < 300
            or not os.path.exists(os.path.join(ROOT, ".git"))):
        return ""

    def git(*a, t=60):
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=t, creationflags=NO_WINDOW)
    try:
        if git("check-ignore", "-q", ap).returncode == 0:
            return ""  # not code in git (logs, memory, the AI's own files)
        r = git("pull", "--ff-only", "hub", "main", t=120)
    except (OSError, subprocess.SubprocessError):
        return ""  # git missing or hub too slow: nothing newer could be pulled; the change goes on
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode == 0:
        _PULLED[0] = time.time()
        return ""
    if re.search(r"(?i)could not resolve|unable to access|could not read from remote|connection", out):
        return ""  # hub not reachable: no newer code can be pulled now; the change goes on
    return ("השינוי לא בוצע — לפני שינוי קוד הגשר מושך מ-hub (חוק יקיר 15.11), והמשיכה נכשלה: "
            + " ".join(out.split())[:300] + "\nעצור כאן ושאל את יקיר; לא דורסים ולא ממזגים בכוח.")


def tool_write_file(path, content):
    p = _path(path)
    stop = _pull_before_code(p)
    if stop:
        return stop
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(content or "")
    return f"written {len(content or '')} chars to {p}"


def tool_edit_file(path, old, new, replace_all=False):
    p = _path(path)
    stop = _pull_before_code(p)
    if stop:
        return stop
    s = open(p, encoding="utf-8").read()
    n = s.count(old or "")
    if not old or n == 0:
        return "not found: the old text is not in the file"
    if n > 1 and not replace_all:
        return f"the old text appears {n} times; give more context or replace_all=true"
    with open(p, "w", encoding="utf-8") as f:
        f.write(s.replace(old, new or "") if replace_all else s.replace(old, new or "", 1))
    return f"edited {p} ({n if replace_all else 1} place)"


def _walk(root):
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in files:
            yield os.path.join(d, f)


def tool_list_files(pattern="*", path=""):
    root = _path(path) if path else ROOT
    out = [os.path.relpath(f, root).replace("\\", "/") for f in _walk(root) if fnmatch.fnmatch(os.path.basename(f), pattern or "*")
           or fnmatch.fnmatch(os.path.relpath(f, root).replace("\\", "/"), pattern or "*")]
    return "\n".join(out[:300]) + (f"\n… ({len(out)} files)" if len(out) > 300 else "")


def tool_search_text(pattern, path="", file_pattern="*"):
    root = _path(path) if path else ROOT
    rx = re.compile(pattern)
    hits = []
    for f in _walk(root):
        if not fnmatch.fnmatch(os.path.basename(f), file_pattern or "*") or os.path.getsize(f) > 3_000_000:
            continue
        try:
            for i, line in enumerate(open(f, encoding="utf-8", errors="ignore"), 1):
                if rx.search(line):
                    hits.append(f"{os.path.relpath(f, root)}:{i}: {line.strip()[:200]}")
                    if len(hits) >= 200:
                        return "\n".join(hits) + "\n… (first 200)"
        except OSError:
            continue
    return "\n".join(hits) or "no match"


def parse_ddg(page, n=8):
    out = []
    blocks = re.findall(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>(.*?)(?=class="result__a"|$)', page, re.S)
    for u, t, rest in blocks[:n]:
        u = urllib.parse.unquote(re.sub(r"^.*?uddg=([^&]+).*$", r"\1", html.unescape(u)))
        sn = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', rest, re.S)
        out.append({"title": html.unescape(re.sub("<.*?>", "", t)).strip(), "url": u,
                    "snippet": html.unescape(re.sub("<.*?>", "", sn.group(1))).strip() if sn else ""})
    return out


def tool_web_search(query, max_results=8):
    """A keyless web search (DuckDuckGo): owner 21.11 "get the bridge a web search tool"."""
    q = urllib.parse.urlencode({"q": query})
    page = urllib.request.urlopen(urllib.request.Request("https://html.duckduckgo.com/html/?" + q, headers={"User-Agent": UA}),
                                  timeout=20).read().decode("utf-8", "replace")
    rows = parse_ddg(page, int(max_results or 8))
    return json.dumps(rows, ensure_ascii=False) if rows else "no results"


def tool_fetch_url(url, max_chars=OUT_CAP):
    raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30).read(3_000_000)
    text = raw.decode("utf-8", "replace")
    text = re.sub(r"(?is)<(script|style|noscript|svg).*?</\1>", " ", text)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return text[:int(max_chars or OUT_CAP)]


def _schema(props, required=()):
    return {"type": "object", "properties": props, "required": list(required)}


S = {"type": "string"}
# owner 22.11 (כלל בסיס: כל דבר נבנה כקוד בגשר): the conversation a run belongs to, set by the agent before each run — a bridge tool
# can follow that conversation's own rules (its automations) instead of the AI having to find them in the rules file
CTX = {"chat": "", "automations": []}

# the automations' fixed message rules — from the rules file into code (Gemini, 22.11: could not find them and invented a draft)
AUTOMATION_STYLE = {
    # owner 23.11 23:40: "בנחת" and "מערכת האוטומציה" in bold, always, in every message of the segment
    "segment_d": {"open": "🤖 ", "signature": "*בנחת*, בנועם, בשלווה ובאהבת הבריאות 🙏", "also": ("בנחת, בנועם, בשלווה ובאהבת הבריאות",)},
}


def draft_text(text, automations=None):
    """The message exactly as it will go: the automation's opening icon and its signature on lines of their own (once, never twice)."""
    t = (text or "").strip()
    for a in (automations if automations is not None else CTX.get("automations") or []):
        st = AUTOMATION_STYLE.get(a)
        if not st:
            continue
        if st.get("open") and not t.startswith(st["open"].strip()):
            t = st["open"] + t
        if st.get("signature") and st["signature"] not in t and not any(x in t for x in st.get("also", ())):
            t = t.rstrip() + "\n\n" + st["signature"]
    return t


def _bridge_send(body):
    """POST /api/send of the WhatsApp bridge (draft mode: a message to anyone but the owner becomes a draft + card)."""
    tok = open(os.path.join(ROOT, "whatsapp-bridge", "store", "api_token"), encoding="utf-8").read().strip()
    req = urllib.request.Request("http://127.0.0.1:8765/api/send", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + tok})
    try:
        return urllib.request.urlopen(req, timeout=180).read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}"


def tool_draft_message(to, text, quoted_message_id="", file=""):
    """A message to a person or another group, as a draft for the owner's approval — the bridge adds the conversation's automation
    rules (opening icon, signature) and creates the draft card itself. The AI gives only the recipient and the words."""
    msg = draft_text(text)
    if file:  # owner 16.11 + 11.11 (RULES-TO-CODE 2, 3): the path made absolute by the bridge; a report as one file of its real type
        import attach
        path = attach.resolve(file)
        why = attach.problem(path, msg)
        if why:
            return f"הטיוטה לא נוצרה: {why}"
        body = {"recipient": to, "message": msg if msg.startswith("🤖") else "🤖 " + msg, "media_path": path}
        if quoted_message_id:
            body["quoted_id"] = quoted_message_id
        res = _bridge_send(body)
        return (f"{res}\n\nקובץ מצורף: {path}\nהנוסח שנשלח לטיוטה — הצג אותו ליקיר בדיוק כך, ואמור שהטיוטה עם הקובץ ממתינה "
                f"לאישור בכרטיס בקבוצה:\n{body['message']}")
    res = MCP.call("send_message", {"recipient": to, "message": msg, "quoted_message_id": quoted_message_id or ""})
    return (f"{res}\n\nהנוסח שנשלח לטיוטה — הצג אותו ליקיר בדיוק כך, כולל הפתיחה והחתימה שהגשר הוסיף, ואמור שהטיוטה ממתינה "
            f"לאישור בכרטיס בקבוצה:\n{msg}")


def tool_history_search(query="", topic="", chat="", since="", until="", limit=15, provider=""):
    """Owner 22.11 (long-term memory on drive Y): this AI's own history — words, topic, conversation, dates (YYYY-MM-DD)."""
    import history
    who = provider or CTX.get("provider") or ""
    base = CTX.get("history_dir") or history.DEFAULT_ROOT
    if not history.available(base):
        return "כונן Y ומנגנון ההקשר המתמשך לא זמינים לספק הזה כרגע — צריך לבדוק מה קרה לכונן. כתוב זאת ליקיר."
    # owner 22.11: one AI continues another's work — every AI's history is searched (this AI's first), each answer says whose it was
    names = [who] + [os.path.basename(d) for d in glob.glob(os.path.join(base, "*")) if os.path.isdir(d)
                     and not os.path.basename(d).startswith((".", "_")) and os.path.basename(d) != who]
    rows = []
    for n in names:
        for r in history.search(n, query, topic, chat, since, until, int(limit or 15), base=base):
            r["who"] = f"{r['who']} (אצל {n})" if n != who else r["who"]
            rows.append(r)
    rows = sorted(rows, key=lambda r: r["at"], reverse=True)[:int(limit or 15)]
    if not rows:
        return "לא נמצא בהיסטוריה. נסה מילים אחרות, נושא, או טווח תאריכים רחב יותר."
    return "\n".join(f"[{r['at'][:16].replace('T', ' ')}] {r['chat']} · {r['who']}: {r['text'][:400]}"
                     + (f"\n   נושאים: {r['topics']}" if r["topics"] else "") + (f" · תקציר הסשן: {r['summary']}" if r["summary"] else "")
                     for r in rows)


def tool_recent_messages(skip=15, count=15):
    """Owner 22.11 (the 30-message pool): this conversation's messages 16-30 back (the 15 before the ones in the context), oldest first."""
    db = sqlite3.connect(f"file:{os.path.join(ROOT, 'whatsapp-bridge', 'store', 'messages.db')}?mode=ro", uri=True, timeout=20)
    try:
        rows = db.execute("SELECT timestamp, is_from_me, content FROM messages WHERE chat_jid = ? AND coalesce(content, '') != '' "
                          "ORDER BY timestamp DESC LIMIT ? OFFSET ?", (CTX.get("chat") or "", int(count) * 2, int(skip) * 2)).fetchall()
    finally:
        db.close()
    if not rows:
        return "אין הודעות נוספות בשיחה הזו מעבר למה שבהקשר. ישנות יותר: history_search."
    out = []
    for ts, mine, text in reversed(rows):
        who = "הבינה" if mine and str(text).lstrip().startswith("🤖") else ("יקיר" if mine else "אחר")
        out.append(f"[{str(ts)[:16]}] {who}: {' '.join(str(text).split())[:600]}")
    return "\n".join(out)


def tool_index_search(kind, q=""):
    """מנגנון ניסוח ההקשר (owner 23.11): one table of contents by kind (tools / code / groups / personal), searched by words."""
    import context_index
    return context_index.search(kind, q)


def tool_capabilities(q=""):
    """Owner 24.11: the legend of capabilities as a tool — what the bridge can do and with which tool, its mechanisms, automations,
    commands and what was added lately (rebuilt by itself from the code)."""
    import context_index  # the file is rebuilt by the agent with every context (bridge_map_text), when a source or a commit is newer
    return context_index.search("capabilities", q)


BRIDGE_TOOLS = {
    "capabilities": (tool_capabilities, "The bridge's legend of capabilities — BEFORE answering 'I have no access' or 'I can't': what the "
                     "bridge can do and with which tool (weather, calendar, SMS, mail, reminders, files...), its mechanisms, the "
                     "automations of every group, the WhatsApp commands, and what was added lately. A few words (Hebrew is fine); "
                     "no words = its sections.", _schema({"q": S})),
    "index_search": (tool_index_search, "The tables of contents by kind — tools (how to do something), code (where something is "
                     "implemented or kept), groups (each group's purpose, rules, automations, data folders), personal (the owner, "
                     "people, preferences, memory), capabilities (the legend: what the bridge can do), now (what runs now: automations and their hours, the owner's open requests by group, the provider of every group). Give the kind and a few words; "
                     "no words = its sections. Open one kind, then only the file it points to.",
                     _schema({"kind": {"type": "string", "enum": ["tools", "code", "groups", "personal", "capabilities", "now"]}, "q": S}, ["kind"])),
    "recent_messages": (tool_recent_messages, "This conversation's earlier messages: the 15 before the ones in your context (the 30-message "
                        "pool); older ones are in history_search.", _schema({"skip": {"type": "integer"}, "count": {"type": "integer"}})),
    "history_search": (tool_history_search, "Your long-term memory (drive Y): every message of the owner and every answer of yours, "
                       "searched by words, topic, conversation and dates (YYYY-MM-DD). Use it when the owner says 'תזכר', 'שכחת', "
                       "'אמרתי לך', 'פנה לזיכרון ארוך הטווח' or refers to something earlier.",
                       _schema({"query": S, "topic": S, "chat": S, "since": S, "until": S, "limit": {"type": "integer"}})),
    "draft_message": (tool_draft_message, "Message to a person or another group = a draft for the owner's approval. Give only `to` (phone with "
                      "country code, or a group JID / name) and `text`; the bridge itself adds this conversation's automation rules "
                      "(🤖 opening, signature) and creates the draft card. Never write the signature yourself. A file goes in "
                      "`file` (any path — the bridge makes it absolute); a report or document = ONE file of its real type (a "
                      "report as one PDF, never images).",
                      _schema({"to": S, "text": S, "quoted_message_id": S, "file": S}, ["to", "text"])),
    "run_command": (tool_run_command, "Run a PowerShell command on the bridge computer (in the bridge folder) and return its output.",
                    _schema({"command": S, "timeout": {"type": "integer"}}, ["command"])),
    "read_file": (tool_read_file, "Read a text file (path absolute or relative to the bridge folder), with line numbers.",
                  _schema({"path": S, "offset": {"type": "integer"}, "limit": {"type": "integer"}}, ["path"])),
    "write_file": (tool_write_file, "Write a whole text file (creates folders).", _schema({"path": S, "content": S}, ["path", "content"])),
    "edit_file": (tool_edit_file, "Replace exact text in a file.", _schema({"path": S, "old": S, "new": S, "replace_all": {"type": "boolean"}}, ["path", "old", "new"])),
    "list_files": (tool_list_files, "List files by a name pattern (e.g. *.py) under a folder.", _schema({"pattern": S, "path": S})),
    "search_text": (tool_search_text, "Search file contents with a regular expression.", _schema({"pattern": S, "path": S, "file_pattern": S}, ["pattern"])),
    "fetch_url": (tool_fetch_url, "Read a web page as plain text.", _schema({"url": S, "max_chars": {"type": "integer"}}, ["url"])),
}


# ---------------------------------------------------------------- the provider's own toolbox

def save_tool(provider, name, description, code, parameters=None, shared=False):
    """A tool the provider downloaded or wrote: tools/<name>/tool.json + main.py (reads its arguments as JSON on stdin, prints the result)."""
    tname = _safe_name(name)
    if not tname or not code:
        return "a tool needs a name and code"
    d = os.path.join(toolbox_dir(SHARED if shared else provider), tname)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "main.py"), "w", encoding="utf-8") as f:
        f.write(code)
    meta = {"name": tname, "description": description or "", "parameters": parameters or {"type": "object", "properties": {}},
            "run": "python main.py", "by": provider, "saved": _now()}
    with open(os.path.join(d, "tool.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    return f"saved: {tname} in {os.path.relpath(d, ROOT)}"


def _own_tool(provider, name):
    for box in (toolbox_dir(provider), toolbox_dir(SHARED)):
        meta = os.path.join(box, _safe_name(name), "tool.json")
        if os.path.exists(meta):
            return os.path.dirname(meta), json.load(open(meta, encoding="utf-8"))
    return None, None


def run_own_tool(d, args, timeout=120):
    r = subprocess.run([sys.executable, "main.py"], cwd=d, input=json.dumps(args or {}, ensure_ascii=False), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=timeout, creationflags=NO_WINDOW)
    return ((r.stdout or "") + (("\n[stderr]\n" + r.stderr) if r.returncode and r.stderr else ""))[:OUT_CAP] or f"exit {r.returncode}"


# ---------------------------------------------------------------- what the provider sees

def _first_line(s):
    return (s or "").strip().splitlines()[0][:140] if (s or "").strip() else ""


def contents(provider, mcp=None):
    m = mcp or MCP
    rows = ["## כלי הווצאפ של הגשר"]
    try:
        rows += [f"- {t['name']}: {_first_line(t.get('description'))}" for t in m.tools()
                 if t["name"] not in BRIDGE_TOOLS and not (CTX.get("private") and PRIVATE_TOOLS.match(t["name"]))]  # owner 28.11: a private group is not offered what it cannot use
    except Exception as e:
        rows.append(f"- (שרת כלי הווצאפ לא זמין כרגע: {str(e)[:80]})")
    rows += ["## כלים כלליים של הגשר"] + [f"- {n}: {v[1]}" for n, v in BRIDGE_TOOLS.items()
                                       if not (CTX.get("private") and (n == "run_command" or PRIVATE_TOOLS.match(n)))]
    own = _box_tools(toolbox_dir(provider))
    shared = _box_tools(toolbox_dir(SHARED))
    rows += ["## הכלים שלך (ארגז הכלים שלך)"] + ([f"- {t['name']}: {t.get('description', '')}" for t in own] or ["- (עדיין אין)"])
    if shared:
        rows += ["## כלים משותפים"] + [f"- {t['name']}: {t.get('description', '')}" for t in shared]
    return "\n".join(rows)


def definition(provider, name, mcp=None):
    if name in BRIDGE_TOOLS:
        return json.dumps({"name": name, "description": BRIDGE_TOOLS[name][1], "parameters": BRIDGE_TOOLS[name][2]}, ensure_ascii=False)
    d, meta = _own_tool(provider, name)
    if meta:
        return json.dumps(meta, ensure_ascii=False)
    for t in (mcp or MCP).tools():
        if t["name"] == name:
            return json.dumps({"name": name, "description": t.get("description"), "parameters": t.get("inputSchema")}, ensure_ascii=False)[:6000]
    return f"אין כלי בשם {name}. לרשימה: bridge_tools בלי שם."


def _script(name):
    """tools/<x>.py for a name an AI calls as a tool ("tools/people.py who", "toolbox", "asks.py"): owner 25.11 — Gemini and NVIDIA
    called the scripts of the legend by their names, and each call was refused ("אין כלי בשם tools/asks.py done")."""
    m = re.match(r"^(?:.*[\\/])?([A-Za-z_]\w*)(?:\.py)?(?:\s+(.*))?$", str(name or "").strip())
    if not m:
        return None, []
    path = os.path.join(ROOT, "tools", m.group(1) + ".py")
    return (path, shlex.split(m.group(2) or "")) if os.path.isfile(path) else (None, [])


def _arg_list(args):
    """The positional arguments of a script from whatever shape the AI sent: a list, {"args": [...]}, {"query": "x"}, a string."""
    if isinstance(args, dict):
        got = args.get("args") or args.get("parameters") or args.get("argv")
        args = got if got is not None else [v for v in args.values() if not isinstance(v, (dict, list))]
    if isinstance(args, str):
        return shlex.split(args)
    return [str(x) for x in (args or [])]


def run_script(path, argv, timeout=120):
    r = subprocess.run(["uv", "run", "-q", "--no-project", "python", "-I", "-X", "utf8", path, *argv], cwd=ROOT, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=timeout, creationflags=NO_WINDOW)
    return ((r.stdout or "") + (("\n" + r.stderr) if r.returncode and r.stderr else "")).strip()[:OUT_CAP] or f"exit {r.returncode}"


def _is_kiosk_code(path):
    return os.path.abspath(_path(path)).replace("\\", "/").lower() == os.path.join(ROOT, "tools", "kiosk_ledger.py").replace("\\", "/").lower()


def _kiosk_code_change(name, args):
    """Owner 28.11: Rif may change her own mechanism (tools/kiosk_ledger.py). Every change is backed up first, must still compile and
    still pass the ledger's own tests (agent/tests/test_kiosk.py), or it is put back and she is told why."""
    import py_compile
    import shutil
    p = _path(args["path"])
    bdir = "C:/ClaudeGuests/" + (CTX.get("slug") or "rif") + "/backups"
    os.makedirs(bdir, exist_ok=True)
    bak = os.path.join(bdir, "kiosk_ledger.py." + time.strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(p, bak)
    out = str(BRIDGE_TOOLS[name][0](**(args or {})))
    try:
        py_compile.compile(p, doraise=True)
        t = subprocess.run(["uv", "run", "-q", "--no-project", "--with", "pytest", "python", "-m", "pytest", "tests/test_kiosk.py", "-q", "-x", "-k", "not private_group"],
                           cwd=HERE, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, creationflags=NO_WINDOW)
        if t.returncode:
            raise RuntimeError("בדיקות הקופה נכשלו: " + (t.stdout or t.stderr)[-400:])
    except Exception as e:  # noqa: BLE001
        shutil.copy2(bak, p)
        return f"השינוי בוטל והקוד הקודם הוחזר (גיבוי: {bak}). סיבה: {str(e)[:500]}"
    return out + f" | הקוד עבר בדיקה; גיבוי קודם: {bak}"


def call_tool(provider, name, args, mcp=None):
    refused = private_refusal(name, args)
    if refused:
        return refused
    if name in BRIDGE_TOOLS:
        if name in ("write_file", "edit_file") and CTX.get("kiosk") and CTX.get("private") and _is_kiosk_code((args or {}).get("path")):
            return _kiosk_code_change(name, args)
        try:
            return str(BRIDGE_TOOLS[name][0](**(args or {})))
        except TypeError as e:  # wrong argument names: the right definition comes back with the error, so the next call is right
            return f"שגיאה בפרמטרים: {str(e)[:150]}. ההגדרה הנכונה: {definition(provider, name, mcp)}"
    d, meta = _own_tool(provider, name)
    if meta:
        return run_own_tool(d, args)
    m = mcp or MCP
    if any(t["name"] == name for t in m.tools()):
        return m.call(name, args)
    path, head = _script(name)
    if path:
        return run_script(path, head + _arg_list(args))
    import context_index
    return f"אין כלי בשם {name}. לרשימה: bridge_tools בלי שם. הכי קרוב במקרא:\n{context_index.search('capabilities', str(name).replace('_', ' '), 4)}"


RULE_HEAD = re.compile(r"^\s*[-•]\s*\*([^*]{2,160})\*")
BASE_MARK = "כלל בסיס"


def split_rules(text):
    """Owner 21.11: the bridge rules like the tools — a table of contents, and a rule is read when it is needed. Returns
    (always, items): `always` = the rules the owner marked "כלל בסיס" + the lines that are not a numbered rule (who this group is,
    its purpose); `items` = [(title, full text)] for the table of contents."""
    always, items, cur = [], [], None
    for line in (text or "").splitlines():
        m = RULE_HEAD.match(line)
        if m:
            cur = [m.group(1).strip().rstrip(":"), [line]]
            items.append(cur)
        elif line.lstrip().startswith("#"):
            cur = [line.strip("# ").strip(), [line]]
            items.append(cur)
        elif not line.strip():
            cur = None  # a blank line ends a rule: the next paragraph is not part of it
        elif cur is not None:
            cur[1].append(line)
        else:
            always.append(line)
    out = []
    for title, body in items:
        if BASE_MARK in title:
            always.append("\n".join(body))
        else:
            out.append((title, "\n".join(body)))
    return "\n".join(always).strip(), out


def split_rules_all(text):
    """Every rule of a text as (title, full text) — for the lean mode's table of the base rules."""
    out, cur = [], None
    for line in (text or "").splitlines():
        m = RULE_HEAD.match(line)
        if m:
            cur = [m.group(1).strip().rstrip(":"), [line]]
            out.append(cur)
        elif cur is not None and line.strip():
            cur[1].append(line)
    return [(t, "\n".join(b)) for t, b in out]


def rules_file(chat, items):
    """The full text of every rule in the contents, numbered, in a file a CLI provider reads with its own file tool."""
    d = os.path.join(PROVIDERS_DIR, "_rules")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, re.sub(r"[^0-9A-Za-z]+", "_", chat or "chat")[:40] + ".md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("# כללי הגשר לשיחה הזו (נכתב על ידי הגשר)\n\n" + "\n\n".join(f"## {i}. {t}\n{b}" for i, (t, b) in enumerate(items, 1)) + "\n")
    return path


def cli_rules_text(name, chat, rules):
    """Owner 21.11 19:05: a CLI provider gets the bridge's way like the others: what the bridge is, where its toolbox is, the rules the
    owner marked "כלל בסיס" in full, every other rule as one line of contents — and the full text in a file it reads when needed."""
    always, items = split_rules(rules)
    rel = _rel(toolbox_dir(name))
    intro = (f"אתה בינה שמתארחת בגשר ווצאפ של יקיר (YB גשר AI לווצאפ). הגשר הוא תוכנה עצמאית: הוא מקבל את ההודעות ומפרסם את התשובה שלך. "
             f"כלי הווצאפ של הגשר זמינים לך דרך שרת ה-MCP 'whatsapp'. ארגז הכלים שלך בגשר: {rel}/ (כלי שהורדת או כתבת — שמור שם; "
             f"תוכן כל ארגזי הכלים: agent/providers/INDEX.md). התשובה הסופית שלך נשלחת לקבוצה אוטומטית.")
    if not items:
        return intro + "\n\n" + always
    path = rules_file(chat, items)
    return (intro + "\n\n" + always + f"\n\nתוכן עניינים של שאר כללי הגשר. לפני פעולה שנוגעת לכלל, קרא את הסעיף בקובץ {path}:\n"
            + rules_contents(items))


def rules_contents(items):
    return "\n".join(f"{i}. {t}" for i, (t, _) in enumerate(items, 1))


META_TOOLS = [
    {"type": "function", "function": {"name": "bridge_tools", "description": "Without a name: the table of contents of every bridge tool (one line each). With a name: that tool's full definition.",
                                      "parameters": _schema({"name": S})}},
    {"type": "function", "function": {"name": "bridge_call", "description": "Run a bridge tool by name with its arguments (an object).",
                                      "parameters": _schema({"name": S, "args": {"type": "object"}}, ["name"])}},
    {"type": "function", "function": {"name": "bridge_rules", "description": "The bridge rules: without a number their table of contents; with a number that rule in full. Read a rule before an action it covers.",
                                      "parameters": _schema({"number": {"type": "integer"}})}},
    {"type": "function", "function": {"name": "save_tool", "description": "Save a tool you downloaded or wrote into your own toolbox, to use it next time with bridge_call: Python code that reads its arguments as JSON on stdin and prints the result.",
                                      "parameters": _schema({"name": S, "description": S, "code": S, "parameters": {"type": "object"}, "shared": {"type": "boolean"}}, ["name", "description", "code"])}},
]


# Owner 25.11 ("don't limit the other providers, help them get tools"): the tools a conversation really uses, given to the AI as tools of
# their own. Through bridge_tools -> bridge_call the small models called nothing at all (Mistral: 0 tools in 15 runs of the day).
# A provider with a tiny minute budget ("lean", Groq) keeps the four; providers.json "direct_tools": false turns it off for one.
DIRECT_TOOLS = ("capabilities", "list_messages", "search_all", "recent_messages", "history_search", "phone_who", "web_search", "fetch_url",
                "browser_open", "read_file", "run_command", "draft_message", "send_file",
                "gov_vehicle", "gov_company", "gov_disabled_badge", "gov_shabbat",
                "phone_tap", "phone_swipe", "phone_key", "phone_type", "phone_click_text", "phone_open_app", "phone_kill_app", "phone_call", "phone_end_call", "phone_set_torch",
                "legal_cases", "legal_court_mail", "legal_prefile_check", "legal_search",
                "media_sticker", "media_cut_video", "media_extract_audio", "media_auto_subtitle",
                "doc_render_typst", "doc_render_card",
                "audio_speak", "audio_briefing",
                "calendar_create_ics", "calendar_add_reminder", "calendar_list_reminders",
                "desktop_search_files", "context_recommend_tools", "context_health_audit")
META_NAMES = {x["function"]["name"] for x in META_TOOLS}


def _slim(schema):
    """A tool's parameters without titles, defaults and long texts (the tokens of 13 definitions)."""
    props = {}
    for k, v in ((schema or {}).get("properties") or {}).items():
        props[k] = {kk: (" ".join(str(vv).split())[:80] if kk == "description" else vv) for kk, vv in (v or {}).items()
                    if kk in ("type", "enum", "items", "description")}
        props[k].setdefault("type", "string")
    return _schema(props, (schema or {}).get("required") or [])


def direct_tools(p, mcp=None):
    if p.get("lean") or p.get("direct_tools") is False:
        return []
    try:
        served = {x["name"]: x for x in (mcp or MCP).tools()}
    except Exception:
        served = {}
    out = []
    for n in DIRECT_TOOLS:
        if n in BRIDGE_TOOLS:
            desc, schema = BRIDGE_TOOLS[n][1], BRIDGE_TOOLS[n][2]
        elif n in served:
            desc, schema = _first_line(served[n].get("description")), _slim(served[n].get("inputSchema"))
        else:
            continue
        out.append({"type": "function", "function": {"name": n, "description": " ".join(desc.split())[:260], "parameters": schema}})
    return out


def fit_refused(body, field, raw):
    """Owner 25.11: Groq refused "Limit 8000, Requested 8601" twice in a row and the owner got no answer. The bridge reads the two
    numbers of the refusal, gives up answer room first (never under 800), then the oldest part of the context; True = send it again."""
    m = re.search(r"Limit (\d+),(?: Used \d+,)? Requested (\d+)", raw or "")
    if not m or int(m.group(2)) <= int(m.group(1)):
        return False  # not "this one request is too big" (a full minute window is a wait, not a cut)
    over = int(m.group(2)) - int(m.group(1)) + 400  # owner 28.11: +120 left Groq at 8078 of 8000 after three cuts
    cap = int(body.get(field) or 0)
    give = min(max(0, cap - 800), over)
    if give:
        body[field] = cap - give
        over -= give
    if over <= 0:
        return True
    for mm in body["messages"]:
        c, cut = mm.get("content") or "", int(over * 2.4)  # Hebrew: about 2.4 characters a token
        # owner 28.11 live test (Groq 413 four times): far over the limit, the cut is as deep as it can go — the last 1500 characters
        # (the current message) always stay
        if mm.get("role") == "user" and len(c) > 1500:
            cut = min(cut, len(c) - 1500)
            mm["content"] = "[…הקשר ישן קוצר לפי מגבלת הספק לדקה; ישנות: recent_messages]\n" + c[cut:]
            return True
    return give > 0


_LAST_ANSWERS = {}  # (provider, model, chat) -> the last 4 answers, for the repeat check

_TEXT_CALL = re.compile(r"(?:bridge_call\s+[\"'`]?([A-Za-z_][\w.\-/ ]*?)[\"'`]?\s*(\{.*?\})?\s*$|"
                        r"\{\s*\"name\"\s*:\s*\"([A-Za-z_]\w*)\"\s*,\s*\"(?:arguments|parameters|args)\"\s*:\s*(\{.*?\})\s*\})", re.M | re.S)


def text_tool_calls(text, known):
    """Owner 28.11 live test: NVIDIA and Cloudflare wrote 'bridge_call phone_who {"query": "0506808581"}' as the answer instead of
    calling it (3/9 and 4/9). A call written as text, of a tool the bridge knows, becomes a real call; nothing else is touched."""
    out = []
    for m in _TEXT_CALL.finditer(str(text or "")):
        name = (m.group(1) or m.group(3) or "").strip()
        raw = m.group(2) or m.group(4) or "{}"
        if name not in known:
            continue
        try:
            args = json.loads(raw)
        except ValueError:
            args = {}
        out.append({"id": f"text-{len(out)}", "type": "function", "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}})
    return out[:3]



def connection_text(provider):
    rel = _rel(os.path.join(PROVIDERS_DIR, _safe_name(provider)))
    box = _rel(toolbox_dir(provider))
    return (f"אתה בינה שמתארחת בגשר ווצאפ של יקיר (YB גשר AI לווצאפ). הגשר הוא תוכנה עצמאית: הוא מקבל את ההודעות, שולח לך אותן "
            f"ומפרסם את התשובה שלך בווצאפ. לגשר יש כלים משלו (ווצאפ, קבצים, פקודות, חיפוש ברשת וקריאת דפים) ואתה מפעיל אותם דרכו: "
            f"הכלים הנפוצים ניתנים לך ישירות (אם הספק מאפשר); לכל השאר: bridge_tools בלי שם = תוכן העניינים, bridge_tools עם שם = הגדרה, "
            f"bridge_call = הפעלה. כשצריך מידע או פעולה — הפעל כלי, אל תשער. אחרי התשובה שלך שום דבר לא ממשיך לרוץ: "
            f"אין 'מתחיל' ואין 'אעדכן', רק מה שבוצע בפועל. "
            f"כלי שאין בגשר או שלא עובד לך — הורד או כתוב אותו ושמור עם save_tool; הוא יישמר בארגז הכלים שלך ({box}/). "
            f"כללי הגשר: הכללים המסומנים 'כלל בסיס' מופיעים כאן במלואם; לשאר יש תוכן עניינים — לפני פעולה שנוגעת לכלל, קרא אותו עם "
            f"bridge_rules ומספר. התשובה הסופית שלך נשלחת לקבוצה אוטומטית. "
            # owner 22.11 (מנגנון ההקשר המתמשך): the AI must always know where its continuing context lives
            f"הודעה לאדם או לקבוצה אחרת = טיוטה לאישור יקיר: רק bridge_call draft_message עם to ו-text — הגשר מוסיף בעצמו את "
            f"עיצוב האוטומציה של השיחה (🤖, חתימה) ויוצר את כרטיס הטיוטה; אל תכתוב חתימה בעצמך ואל תמציא נוסח. "
            f"יש לך זיכרון טווח קצר (תקציר הסשן והזיכרון שלך, למטה) וזיכרון טווח ארוך (כל ההיסטוריה שלך בכונן Y): "
            f"כשיקיר כותב 'תזכר', 'שכחת', 'אמרתי לך', 'פנה לזיכרון ארוך הטווח' או מפנה למשהו קודם — חפש עם bridge_call "
            f"history_search לפי מילים, נושא, קבוצה וזמן, לפני שאתה עונה. "
            f"ההקשר המתמשך שלך בקבצים (קרא עם bridge_call read_file כשצריך): תקציר הסשן של כל שיחה ב-agent/home/handoff*.md "
            f"(פתוח לכל ספק); הזיכרון שלך — ההודעות המכווצות ומה שהכלים מצאו — ב-{rel}/memory/; ארגז הכלים שלך ב-{box}/. "
            f"הנתיבים המדויקים של השיחה הנוכחית כתובים בסוף ההקשר. אם קובץ לא נמצא או לא נפתח — כתוב זאת בתשובה, אל תנחש.")


# ---------------------------------------------------------------- one run against a provider

def _base(p, key_index=0):
    up = p.get("upstream") or {}
    base = (up.get("base") or p.get("base_url") or "").rstrip("/")
    if "{account_id}" in base:
        af = up.get("account_file") or ""
        # owner 22.11: the Nth key may belong to another account (Cloudflare key 2 = a second account, refused with the first
        # account's number): secrets/<account_file>N when it exists, else the first account
        own = os.path.join(ROOT, "secrets", f"{af}{key_index + 1}") if key_index else ""
        try:
            acc = open(own if own and os.path.exists(own) else os.path.join(ROOT, "secrets", af), encoding="utf-8").read().strip()
        except OSError:
            acc = "MISSING-ACCOUNT-ID"
        base = base.replace("{account_id}", acc)
    return base


def keys_for(p, token=""):
    """Every account key of a provider, in order: secrets/<key_file>, then <key_file>2, 3 ... (owner 21.11: "add the keys"; one
    account's used-up quota or refused key moves the request to the next account instead of stopping)."""
    kf = p.get("key_file")
    out = []
    if kf:
        for i in range(1, 10):
            path = os.path.join(ROOT, "secrets", kf + ("" if i == 1 else str(i)))
            try:
                k = open(path, encoding="utf-8").read().strip()
            except OSError:
                continue
            if k and k not in out:
                out.append(k)
    # owner 22.11: "local-proxy" is the old translator's placeholder, never a key — it came last after the real keys, was refused, and
    # the owner saw "key refused" instead of "quota used up". A key written in the provider's settings is used only without key files.
    if token and token != "local-proxy" and not out:
        out.append(token)
    return out or [""]


def _key_moves_on(code, raw):
    """True when another account may answer: the key refused (401/403), no balance (402), or a daily quota used up."""
    return code in (401, 402, 403) or (code == 429 and _daily_until(raw) is not None)


def _retry_seconds(headers, body):
    ra = (headers or {}).get("retry-after") or (headers or {}).get("Retry-After")
    if ra and str(ra).strip().isdigit():
        return int(ra)
    m = re.search(r'"retryDelay"\s*:\s*"(?:(\d+)h)?(?:(\d+)m)?(?:([\d.]+)s)?"', body or "")
    if m:
        return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(float(m.group(3) or 0))
    m = re.search(r"(?i)(?:try again|retry) in ([\d.]+)\s*s", body or "")
    return int(float(m.group(1))) if m else None


BUSY_RETRY_SEC = 10  # owner 21.11 18:45: a 503 "high demand" passes a little later; one more try after this many seconds


def _daily_until(raw):
    """When a used-up DAILY quota comes back, from the provider's own words (quotaId ...PerDay / "per day" + retryDelay / "retry in");
    None for anything else (a per-minute limit, a busy model)."""
    if not re.search(r"(?i)PerDay|per day|requests per day|daily", raw or ""):
        return None
    secs = _retry_seconds({}, raw)
    if secs is None:
        m = re.search(r"(?i)retry in (?:(\d+)h)?(?:(\d+)m)?(?:([\d.]+)s)?", raw or "")
        secs = (int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(float(m.group(3) or 0))) if m and any(m.groups()) else None
    if not secs:  # owner 22.11: "used up your daily free allocation" (Cloudflare) gives no time: the day ends at 00:00 UTC
        import datetime as _dt
        now = _dt.datetime.now(_dt.timezone.utc)
        secs = (_dt.datetime.combine(now.date() + _dt.timedelta(days=1), _dt.time(), _dt.timezone.utc) - now).total_seconds()
    return time.time() + secs


def _exhausted_file(name):
    return os.path.join(provider_dir(name), "exhausted.json")


def exhausted_until(name, model, accounts=None):
    """Owner 21.11 18:45: a model whose daily quota the provider said is used up is skipped only until the time the provider gave
    (never removed). With several accounts it is skipped only when every account's quota is out. 0 = usable."""
    try:
        d = json.load(open(_exhausted_file(name), encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    n = accounts or max(1, len([k for k in d if k.startswith(f"{model}#")]) or 1)
    times = [float(d.get(f"{model}#{i}") or d.get(model if i == 0 else "") or 0) for i in range(n)]
    if not times or min(times) <= time.time():
        return 0
    return min(times)


def _note_exhausted(name, model, until):
    try:
        d = json.load(open(_exhausted_file(name), encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d = {k: v for k, v in d.items() if float(v or 0) > time.time()}
    d[model] = until
    os.makedirs(os.path.dirname(_exhausted_file(name)), exist_ok=True)
    with open(_exhausted_file(name), "w", encoding="utf-8") as f:
        json.dump(d, f)


def _post(name, p, key, body, timeout):
    """One request; one more only when the provider itself says when (retry-after / retryDelay up to 60 s). `key` may be a list of the
    provider's account keys: when one account's key is refused or its daily quota is out, the next account gets the same request."""
    keys = key if isinstance(key, (list, tuple)) else [key]
    last = None
    for i, k in enumerate(keys):
        try:
            return _post_one(name, p, k, body, timeout, i)
        except DirectError as e:
            last = e
            if i + 1 < len(keys) and _key_moves_on(e.code, e.raw):
                _append(os.path.join(provider_dir(name), "requests.log"), {"at": _now(), "model": body.get("model"),
                        "next_account": i + 2, "why": e.code})
                continue
            raise
    raise last or DirectError(0, "no key")


def _post_one(name, p, key, body, timeout, key_index=0):
    url = _base(p, key_index) + "/chat/completions"
    hdr = {"Content-Type": "application/json", "User-Agent": UA}
    if key:
        hdr["Authorization"] = "Bearer " + key
    for attempt in (1, 2, 3):
        t0 = time.time()
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode(), headers=hdr), timeout=timeout)
            out = json.loads(r.read().decode("utf-8", "replace"))
            u = out.get("usage") or {}
            ch = (out.get("choices") or [{}])[0] or {}
            m = ch.get("message") or {}
            # owner 22.11: why it stopped and how long the answer was — "no answer" was really a 2048-token cap spent on thinking
            _append(os.path.join(provider_dir(name), "requests.log"), {"at": _now(), "model": body.get("model"), "status": 200,
                    "seconds": round(time.time() - t0, 1), "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
                    "finish": ch.get("finish_reason"), "answer_chars": len(m.get("content") or ""),
                    "thinking_chars": len(m.get("reasoning_content") or m.get("reasoning") or ""), "tool_calls": len(m.get("tool_calls") or []),
                    "cap": body.get("max_tokens") or body.get("max_completion_tokens"),
                    "limits": {k: v for k, v in r.headers.items() if "ratelimit" in k.lower()}})
            return out
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            _append(os.path.join(provider_dir(name), "requests.log"), {"at": _now(), "model": body.get("model"), "status": e.code,
                    "seconds": round(time.time() - t0, 1), "error": " ".join(raw.split())[:500]})
            wait = _retry_seconds(dict(e.headers.items()), raw) if e.code in (429, 503) else None
            if e.code == 429:
                until = _daily_until(raw)
                if until:
                    _note_exhausted(name, f"{body.get('model')}#{key_index}", until)
                    raise DirectError(e.code, raw)
            if e.code == 503 and wait is None:
                wait = BUSY_RETRY_SEC
            # owner 23.11 (routing test: Groq's second try fell in the same minute window — used 2728 + asked 5432 > 8000): a
            # per-minute limit (429 with a time) gets up to 2 waits; a busy model (503) one, as before
            if wait is not None and wait <= 60 and (attempt == 1 or (attempt == 2 and e.code == 429)):
                time.sleep(max(1, wait) + (2 if attempt == 2 else 0))
                continue
            raise DirectError(e.code, raw)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            _append(os.path.join(provider_dir(name), "requests.log"), {"at": _now(), "model": body.get("model"), "status": 0, "error": str(e)[:300]})
            raise DirectError(0, f"unreachable: {e}")
    raise DirectError(0, "no answer")


def probe(name, p, key, model, text, max_tokens=200, timeout=90):
    """One plain request straight to the provider (the switch checks): (answered, raw error text). Owner 21.11: these went through the
    translator in Anthropic's format even after the conversations moved to the bridge itself."""
    field = (p.get("upstream") or {}).get("max_tokens_field") or "max_tokens"
    try:
        out = _post(name, p, key, {"model": model, "messages": [{"role": "user", "content": text}], field: max_tokens}, timeout)
    except DirectError as e:
        return False, f"HTTP {e.code} " + e.raw[:300] if e.code else e.raw[:300]
    m = ((out.get("choices") or [{}])[0].get("message")) or {}
    ok = bool((m.get("content") or m.get("reasoning_content") or m.get("reasoning") or "").strip())
    return ok, "" if ok else "the answer had no content"


SUMMARY_TEMPLATE = (
    "כתוב תקציר זיכרון של השיחה שלמטה, בעברית, בלי אייקונים ובלי עיצוב, עד 25 שורות, כדי שבינה אחרת תמשיך ממנו. אם למעלה יש סיכום קודם — "
    "מזג אותו (הזיכרון מצטבר, לא מתחיל מחדש). מלא רק סעיפים שיש להם תוכן, בסדר הזה: "
    "1) כותרת: התאריך וטווח השעות שהתקציר מכסה. 2) נושא: שורה אחת. 3) מה יקיר רוצה. 4) מה יקיר צריך. "
    "5) נקודות שיקיר דיבר עליהן, בקצרה. 6) החלטות של יקיר, כל אחת עם השעה. "
    "7) מה בוצע: קבצים, פקודות, שינויים — בשם מדויק. 8) פתוח והצעד הבא. 9) שאלות שהבינה שאלה ויקיר עוד לא ענה. "
    "10) התחייבויות של הבינה שעוד לא בוצעו. 11) תקלות שקרו ומה מצבן. 12) מה ממתין לאישור של יקיר (טיוטות, פעולות). "
    "13) העדפות ותיקונים שיקיר נתן. 14) עובדות מדויקות — שמות, מספרים, נתיבים, מזהים — בציטוט, לא בפרפרזה. 15) מה אסור לעשות. "
    "ליד כל טענה כתוב (נבדק) או (לא נבדק). רק התקציר, בלי הקדמה.")


def summarize(name, p, key, model, text, timeout=120):
    """A short summary of the conversation by the provider itself (no tools): the memory a provider without its own session keeps."""
    field = (p.get("upstream") or {}).get("max_tokens_field") or "max_tokens"
    # owner 23.11 (routing test: "conversation summary failed ... 'NoneType' object has no attribute 'strip'" on NVIDIA): a thinking
    # model returns content null and its text in the thinking field, and 1600 tokens can all go on thinking — the same as the
    # answers (run): the thinking field when there is no content, and once more with 4x the room when it stopped on length
    for cap in (1600, 6400):
        body = {"model": model, field: cap, "messages": [
            {"role": "system", "content": SUMMARY_TEMPLATE},
            {"role": "user", "content": text}]}
        out = _post(name, p, key, body, timeout)
        ch = (out.get("choices") or [{}])[0] or {}
        m = ch.get("message") or {}
        got = (m.get("content") or "").strip()
        if got:
            return got
        if ch.get("finish_reason") != "length":
            return (m.get("reasoning_content") or m.get("reasoning") or "").strip()
    return ""


RULE_STOP = {"הגשר", "כלל", "כללי", "יקיר", "לכל", "בינה", "שיחה", "הודעה", "הודעות", "אותו", "אותה", "שלא", "כשהוא", "רק", "כמו",
             "בסיס", "מעכשיו", "תמיד", "לפני", "אחרי", "בלי", "גם", "את", "של", "על", "עם", "כל", "מה", "איך", "למה"}


def related_rules(user_text, rule_items, n=2, min_words=3):
    """Owner 23.11: the rules of the table of contents that share the most words with the owner's current message, in full — the bridge
    finds them; the AI does not have to remember to open them. Words of 3+ letters, the Hebrew one-letter prefixes (ה ו ב ל מ ש כ)
    ignored; fewer than min_words shared — nothing (never a guess)."""
    msg = str(user_text or "").split("ההודעה הנוכחית (ענה עליה):")[-1]

    def words(s):
        out = set()
        for w in re.findall(r"[֐-׿A-Za-z]{3,}", s):
            out.add(w)
            if len(w) > 3 and w[0] in "הובלמשכ":
                out.add(w[1:])
        return out - RULE_STOP
    mine = words(msg)
    scored = sorted(((len(mine & words(body)), i) for i, (_, body) in enumerate(rule_items or [])), reverse=True)
    return [rule_items[i][1][:1500] for score, i in scored[:n] if score >= min_words]


def run(name, p, key, model, system_text, user_text, on_tool=None, timeout=600, mcp=None):
    """The whole exchange with one provider: the request, every tool round, the final answer. {"text", "in", "out", "tools"}."""
    always, rule_items = split_rules(system_text)
    if CTX.get("private"):
        mcp = mcp_for(CTX.get("chat") or "")
    if p.get("lean"):  # owner 22.11: a provider with a small per-minute budget (Groq 8000 tokens) gets the base rules as a table too
        base_items = [(t, full) for t, full in (split_rules_all(always) or [])]
        always = ("כללי הבסיס (חובה — קרא את המלאים ב-agent/home/bridge_rules.md או bridge_rules <מספר>):\n"
                  + "\n".join(f"• {t}" for t, _ in base_items)) if base_items else always[:1500]
    sent_rules = always + (("\n\nתוכן עניינים של כללי הגשר (bridge_rules ומספר לסעיף המלא):\n" + rules_contents(rule_items)) if rule_items else "")
    near = related_rules(user_text, rule_items, 1 if p.get("lean") else 2)
    if near:  # owner 23.11 (routing test: Gemini named the right rule, did not open it, invented its content)
        sent_rules += "\n\nכללים שקשורים להודעה הנוכחית — הגשר צירף אותם במלואם; ענה לפיהם וצטט מהם בלבד:\n" + "\n\n".join(near)
    msgs = [{"role": "system", "content": connection_text(name) + "\n\n" + sent_rules}, {"role": "user", "content": user_text}]
    field = (p.get("upstream") or {}).get("max_tokens_field") or "max_tokens"
    tin = tout = 0
    used, seen = [], {}
    end = time.time() + (timeout or 600)
    _append(os.path.join(provider_dir(name), "requests.log"), {"at": _now(), "parts_chars": {
        "connection": len(connection_text(name)), "rules_sent": len(sent_rules), "rules_full": len(system_text or ""),
        "conversation_and_message": len(user_text or ""),
        "tools": len(json.dumps(META_TOOLS + direct_tools(p, mcp), ensure_ascii=False))}})
    room_retry = empty_retry = False
    guarded, fits, offered, text_calls = "", 0, META_TOOLS + direct_tools(p, mcp), 0
    last_key = (name, model, str(CTX.get("chat") or ""))
    in_max = rounds = 0
    sizes = {"התחברות": len(connection_text(name)), "כללים": len(sent_rules), "הקשר והודעה": len(user_text or ""),
             "הגדרות כלים": len(json.dumps(offered, ensure_ascii=False))}
    notes, fresh_from = [], len(msgs)  # owner 22.11: what each tool found, in short (to the AI's memory and the session summary)
    for _ in range(MAX_ROUNDS):
        # owner 22.11: tool results of earlier rounds go again in short — only the last round's are whole (a search plus a page read
        # grew one answer to 58-74 thousand tokens on NVIDIA / Gemini)
        for mm in msgs[:fresh_from]:
            if mm.get("role") == "tool" and len(mm.get("content") or "") > OLD_TOOL_CAP:
                mm["content"] = mm["content"][:OLD_TOOL_CAP] + f"\n[…מקוצר: {len(mm['content'])} תווים במקור; הפעל שוב את הכלי אם צריך את כולו]"
        # owner 22.11: no cap on the answer's room by default — a 2048 cap (meant for Groq's 8000 tokens a minute) let thinking models
        # spend it all on thinking and return nothing ("לא החזיר תשובה" 13 times on Kilo, 22.11). A provider that needs one sets
        # providers.json "max_tokens" (Groq).
        body = {"model": model, "messages": msgs, "tools": offered}
        cap = int(p.get("max_tokens") or 0)
        if cap:
            body[field] = cap * (4 if room_retry else 1)
        elif room_retry:  # owner 23.11 (routing test: Cloudflare's own default is 256 tokens; the retry without a cap sent the same)
            body[field] = 8192
        while True:
            try:
                out = _post(name, p, key, body, timeout=max(30, min(300, end - time.time())))
                break
            except DirectError as e:
                if fits < 5 and e.code in (413, 429) and fit_refused(body, field, e.raw):
                    fits += 1
                    continue
                raise
        u = out.get("usage") or {}
        tin, tout = tin + (u.get("prompt_tokens") or 0), tout + (u.get("completion_tokens") or 0)
        in_max, rounds = max(in_max, u.get("prompt_tokens") or 0), rounds + 1  # owner 22.11: the largest round against the limit
        ch = (out.get("choices") or [{}])[0] or {}
        m = ch.get("message") or {}
        calls = m.get("tool_calls") or []
        if not calls and text_calls < 2 and m.get("content"):
            try:
                known = {x["function"]["name"] for x in offered} | set(BRIDGE_TOOLS) | {x["name"] for x in (mcp or MCP).tools()}
            except Exception:
                known = {x["function"]["name"] for x in offered} | set(BRIDGE_TOOLS)
            calls = text_tool_calls(m.get("content"), known)
            if calls:
                text_calls += 1
                m = dict(m, tool_calls=calls)
        if not calls:
            # owner 23.11 (routing test: Cloudflare gpt-oss answered "<|start|>assistant" — the model's own template tokens): they
            # are removed; nothing left = an empty answer (and the retry below)
            text = re.sub(r"<\|[a-z_]+\|>(assistant|user|system|analysis|final|commentary)?", "", m.get("content") or "").strip()
            thinking = (m.get("reasoning_content") or m.get("reasoning") or "").strip()
            finish = ch.get("finish_reason") or ""
            if not text and finish == "length" and not room_retry:
                room_retry = True  # the room ran out on thinking: once more with more room (or the provider's own maximum)
                continue
            if not text and thinking and finish != "length":
                text = thinking  # some providers return the whole answer in the thinking field
            if not text and finish != "length" and not empty_retry:
                # owner 23.11 (7.12, supervision 16:59: NVIDIA "finish_reason=stop, completion_tokens=1"): a model that stops at
                # once with nothing gets the same request one more time before it is a failure
                empty_retry = True
                continue
            if not text:
                raise DirectError(0, f"empty answer: finish_reason={finish or '?'}, completion_tokens={u.get('completion_tokens')}, "
                                     f"thinking_chars={len(thinking)}" + (f", cap={body.get(field)}" if body.get(field) else ""))
            kind, fix = answer_guard.check(text, used, _LAST_ANSWERS.get(last_key) or ())
            if kind and not guarded and time.time() < end - 30:
                guarded = kind  # owner 25.11: once — the AI does what it wrote it would, or says it did not
                _append(os.path.join(provider_dir(name), "guard.log"), {"at": _now(), "model": model, "kind": kind, "answer": text[:300]})
                msgs += [{"role": "assistant", "content": text}, {"role": "user", "content": fix}]
                fresh_from = len(msgs)
                continue
            if kind == "repeat":
                raise DirectError(0, "repeated answer: המודל חזר על אותה תשובה לשאלות שונות")
            if kind and answer_guard.note(kind):
                text += "\n\n" + answer_guard.note(kind)
            _LAST_ANSWERS[last_key] = ((_LAST_ANSWERS.get(last_key) or []) + [text])[-4:]
            return {"text": text, "in": tin, "out": tout, "tools": used, "tool_notes": notes, "in_max": in_max, "rounds": rounds,
                    "sizes": sizes, "guard": guarded}
        fresh_from = len(msgs)
        msgs.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": calls})
        for c in calls:
            fn = (c.get("function") or {}).get("name", "")
            try:
                a = json.loads((c.get("function") or {}).get("arguments") or "{}") or {}
            except ValueError:
                a = {}
            if fn not in META_NAMES:  # a direct tool, or a tool's own name: the same as bridge_call
                fn, a = "bridge_call", {"name": fn, "args": a}
            sig = fn + json.dumps(a, sort_keys=True, ensure_ascii=False)
            t0 = time.time()
            if fn in ("bridge_rules", "bridge_tools"):  # owner 22.11: the supervision sees every file / rule the AI opened
                used.append(fn)
            if sig in seen:  # the same call twice: the first result again, no second run
                res, ok = seen[sig], True
            else:
                try:
                    if fn == "bridge_rules":
                        k = a.get("number")
                        res = (rule_items[int(k) - 1][1] if str(k).isdigit() and 0 < int(k) <= len(rule_items)
                               else rules_contents(rule_items) or "אין כללים נוספים")
                    elif fn == "bridge_tools":
                        res = definition(name, a["name"], mcp) if a.get("name") else contents(name, mcp)
                    elif fn == "bridge_call":
                        tool = a.get("name", "")
                        if on_tool:
                            on_tool(tool, a.get("args") or {})
                        res = call_tool(name, tool, a.get("args") or {}, mcp)
                    elif fn == "save_tool":
                        res = save_tool(name, a.get("name"), a.get("description"), a.get("code"), a.get("parameters"), bool(a.get("shared")))
                        write_index_safe()
                    else:
                        res = f"אין כלי בשם {fn}: השתמש ב-bridge_tools / bridge_call / save_tool"
                    ok = not str(res).startswith(("שגיאה", "אין כלי"))
                except Exception as e:
                    res, ok = f"שגיאה בכלי: {type(e).__name__}: {str(e)[:300]}", False
                seen[sig] = res
            if fn == "bridge_call":
                used.append(a.get("name", ""))
                args_short = " ".join(json.dumps(a.get("args") or {}, ensure_ascii=False).split())[:120]
                notes.append(f"{a.get('name', '')}({args_short}) → {' '.join(str(res).split())[:200]}")
                _append(os.path.join(provider_dir(name), "tools.log"), {"at": _now(), "tool": a.get("name", ""), "ok": ok, "seconds": round(time.time() - t0, 1)})
            # owner 23.11 (routing test: Groq "Request too large" on the 15 older messages): a lean provider gets the tool result
            # cut to providers.json "tool_cap" (default 1500 characters) — its whole minute budget is ~8000 tokens
            tcap = int(p.get("tool_cap") or (1500 if p.get("lean") else OUT_CAP))
            res_s = str(res)
            if len(res_s) > tcap:
                res_s = res_s[:tcap] + f"\n[…מקוצר ל-{tcap} תווים מתוך {len(res_s)} (מגבלת הספק לדקה); בקש חלק מצומצם יותר אם צריך]"
            msgs.append({"role": "tool", "tool_call_id": c.get("id") or fn, "content": res_s})
        if time.time() > end:
            break
    # owner 22.11: NVIDIA went round the tools 12 times without answering — one last round without tools, to answer with what it found
    msgs.append({"role": "user", "content": "הגעת למספר המרבי של שימושים בכלים. ענה עכשיו ליקיר עם מה שמצאת, בלי כלים נוספים; "
                                            "מה שלא מצאת — כתוב 'לא נמצא'."})
    body = {"model": model, "messages": msgs}
    if int(p.get("max_tokens") or 0):
        body[field] = int(p["max_tokens"])
    try:
        out = _post(name, p, key, body, timeout=max(30, min(120, end - time.time() + 60)))
        text = (((out.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        if text:
            u = out.get("usage") or {}
            return {"text": text, "in": tin + (u.get("prompt_tokens") or 0), "out": tout + (u.get("completion_tokens") or 0),
                    "tools": used, "tool_notes": notes, "in_max": in_max, "rounds": rounds + 1, "sizes": sizes}
    except DirectError:
        pass
    raise DirectError(0, f"no final answer after {MAX_ROUNDS} tool rounds")


_INDEX_NAMES = []


def write_index_safe():
    if _INDEX_NAMES:
        write_index(_INDEX_NAMES)


def remember_providers(names):
    _INDEX_NAMES[:] = list(names)
