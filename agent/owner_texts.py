"""The owner's own wording for every text the bridge writes (owner 24.11: "open all the system messages, the progress windows,
the answers, the alerts and the reports of the bridge for editing"). No AI and no refactor of the call sites:

  catalog(path)  — every Hebrew text in the bridge's code (plain strings and f-strings), read from the code itself with ast:
                   {id, text (the default, a {variable} for every changing part), where [(function, line)], cat, locked}
  apply(text)    — the outgoing WhatsApp text with the owner's changes: each changed text is found in it (its {variables} match
                   whatever the code put there) and replaced by the owner's wording with the same variables

The changes live in agent/owner_texts.json ({"texts": {id: {"default", "text", "where", "at"}}}), written by the automation editor
(ppe-tracker/automation_editor.py, the "הודעות הגשר" tabs). Only a changed text is a rule; an empty file changes nothing. Texts that
go to an AI (prompts, rules, context) and log lines are not in the catalog — they never reach WhatsApp. A text the bridge itself
looks for later ("בהכנה" in its own status message) is locked: changing it would break that check."""
import ast
import hashlib
import json
import os
import re
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "owner_texts.json")
HEB = re.compile(r"[֐-׿]")
PH = re.compile(r"(\{[^{}\n]*\})")
CATS = {"progress": "⏳ חלונות התקדמות", "alerts": "🔔 התראות", "reports": "📊 דוחות וסיכומים", "answers": "💬 תשובות ופקודות",
        "system": "⚙️ הודעות מערכת"}
# where a text is going decides its tab (the enclosing function / class / table, lower case)
_CAT_WORDS = [("progress", ("statusmsg", "hourglass", "progress", "status", "stage", "tool_stage", "_bar", "eta", "working")),
              ("alerts", ("notify", "alert", "warn", "fault", "down", "watchdog", "failover", "handover", "chain", "switch", "push",
                          "tunnel", "quota", "budget", "back", "logged_out", "interrupt")),
              ("reports", ("report", "summary", "brief", "morning", "daily", "weekly", "digest", "stats", "usage", "health", "map",
                           "monthly", "inventory", "legend")),
              ("answers", ("cmd", "command", "handle", "reply", "answer", "wizard", "ask", "menu", "help", "letter", "fire"))]
_SKIP_FUNCS = ("prompt", "rules", "context", "instruction", "system_text", "handoff")  # texts for an AI, not for WhatsApp
_SKIP_CALLS = {"log", "print", "compile", "search", "match", "fullmatch", "sub", "findall", "finditer", "split", "escape"}
_SKIP_KEYS = {"prompt", "handoff_prompt", "handoff_title", "voice", "attached"}  # T entries that only an AI reads


def _name(expr):
    """A {variable} name for a changing part: the code's own name when it is simple (mins, self.mid), else a readable word."""
    s = ast.unparse(expr)
    if re.fullmatch(r"[A-Za-z_][\w.]*", s):
        return s
    return (re.sub(r"\W+", "_", s).strip("_")[:28] or "x")


def _template(node):
    parts = []
    for v in node.values:
        if isinstance(v, ast.Constant):
            parts.append(str(v.value).replace("{", "(").replace("}", ")"))  # a literal brace in an f-string is no variable
        else:
            parts.append("{" + _name(v.value) + "}")
    return "".join(parts)


def _phrase(t):
    lit = PH.sub(" ", t)
    heb, lat = len(HEB.findall(lit)), len(re.findall(r"[A-Za-z]", lit))
    return heb >= 6 and heb >= lat and " " in lit.strip()


def _cat(where, text):
    w = where.lower()
    for cat, words in _CAT_WORDS:
        if any(x in w for x in words):
            return cat
    return "system"


_cache = {}


def _marker(v):
    """A text the bridge looks for in messages (not a lone common word like "מחשב" that is everywhere)."""
    v = v.strip()
    return bool(HEB.search(v)) and len(v) >= 3


def catalog(path=None):
    """Every text of the bridge's code that can reach WhatsApp, read with ast (cached by the file's time)."""
    path = path or os.path.join(HERE, "agent.py")
    mt = os.path.getmtime(path)
    if _cache.get(path, (0,))[0] == mt:
        return _cache[path][1]
    src = open(path, encoding="utf-8").read()
    tree = ast.parse(src)
    parent = {}
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n):
            parent[c] = n
    checks = set()  # Hebrew words the bridge looks for in texts (x in body, body.startswith(x), ==)
    for n in ast.walk(tree):
        if isinstance(n, ast.Compare):
            for c in [n.left] + n.comparators:
                if isinstance(c, ast.Constant) and isinstance(c.value, str) and _marker(c.value):
                    checks.add(c.value.strip())
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("startswith", "endswith", "find", "count"):
            for a in n.args:
                for c in (a.elts if isinstance(a, ast.Tuple) else [a]):
                    if isinstance(c, ast.Constant) and isinstance(c.value, str) and _marker(c.value):
                        checks.add(c.value.strip())

    def where_of(n):
        names, key, p = [], None, n
        while p in parent:
            q = parent[p]
            if isinstance(q, ast.Call):
                f = q.func
                fn = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
                if fn in _SKIP_CALLS:
                    return None
            if isinstance(q, ast.Compare) or (isinstance(q, ast.Subscript) and p is q.slice):
                return None
            if isinstance(q, ast.Dict):
                if p in q.keys:
                    return None
                i = q.values.index(p) if p in q.values else -1
                k = q.keys[i] if i >= 0 else None
                if key is None and isinstance(k, ast.Constant):
                    key = str(k.value)
            if isinstance(q, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if q.body and q.body[0] is p and isinstance(p, ast.Expr):
                    return None  # a docstring
                names.append(q.name)
            if isinstance(q, ast.Assign) and not names:
                names.append(",".join(ast.unparse(t) for t in q.targets)[:40])
            p = q
        if isinstance(parent.get(n), ast.Expr) and isinstance(parent.get(parent.get(n)), ast.Module):
            return None
        w = ".".join(reversed(names)) or "<module>"
        if key in _SKIP_KEYS or any(x in w.lower() for x in _SKIP_FUNCS):
            return None
        return w + (f"[{key}]" if key else "")

    in_fstring = {id(v) for n in ast.walk(tree) if isinstance(n, ast.JoinedStr) for v in n.values}
    rows = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.JoinedStr):
            t = _template(n)
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in in_fstring:
            t = n.value
        else:
            continue
        if not HEB.search(t) or not _phrase(t) or "{{" in t:
            continue
        w = where_of(n)
        if w is None:
            continue
        i = hashlib.sha1(t.encode("utf-8")).hexdigest()[:10]
        r = rows.setdefault(i, {"id": i, "text": t, "where": [], "cat": _cat(w, t), "locked": ""})
        r["where"].append((w, n.lineno))
    # a word the bridge looks for marks the texts that carry it — unless it is common (in more than 3 texts: "מחשב", "נייח")
    lits = {i: PH.sub(" ", r["text"]) for i, r in rows.items()}
    for c in checks:
        hits = [i for i, lit in lits.items() if c in lit]
        if hits and (len(hits) <= 3 or " " in c or len(c) >= 8):
            for i in hits:
                rows[i]["locked"] = rows[i]["locked"] or c
    out = sorted(rows.values(), key=lambda r: r["where"][0][1])
    _cache[path] = (mt, out)
    return out


def placeholders(t):
    return PH.findall(t or "")


def _rx(default):
    """The default text as a pattern: each {variable} matches what the code put there; a new line may carry the right-to-left mark."""
    toks = PH.split(default)
    out, names = [], []
    for k, tok in enumerate(toks):
        if k % 2 == 0:
            out.append("\n‏?".join(re.escape(x) for x in tok.split("\n")))
        else:
            names.append(tok)
            last = k == len(toks) - 2 and toks[-1] == ""
            first = k == 1 and toks[0] == ""
            out.append("([^\n]*)" if last else "([^\n]*?)" if first else "(.*?)")
    return re.compile("".join(out), re.S), names


_lock = threading.Lock()
_rules = {"mt": None, "rules": []}


def rules():
    """The owner's changed texts as (pattern, variables, new text), longest first; re-read when the file changes."""
    try:
        mt = os.path.getmtime(FILE)
    except OSError:
        return []
    with _lock:
        if _rules["mt"] != mt:
            got = []
            try:
                data = json.load(open(FILE, encoding="utf-8")).get("texts", {})
            except (OSError, ValueError):
                data = {}
            for e in data.values():
                d, t = e.get("default") or "", e.get("text")
                if not d or t is None or t == d or not _phrase(d):
                    continue
                rx, names = _rx(d)
                got.append((len(d), rx, names, t))
            _rules["rules"] = [g[1:] for g in sorted(got, key=lambda g: -g[0])]
            _rules["mt"] = mt
        return _rules["rules"]


def apply(text):
    """The text as it will go out, with the owner's wording. Never raises; applying twice changes nothing more."""
    if not text or not isinstance(text, str):
        return text
    try:
        for rx, names, new in rules():
            def one(m, rx=rx, names=names, new=new):
                vals = {}
                for k, n in enumerate(names):
                    vals.setdefault(n, m.group(k + 1))
                out = PH.sub(lambda p: vals.get(p.group(1), p.group(1)), new)
                if "‏" in m.group(0):
                    out = re.sub(r"\n(?!‏)", "\n‏", out)
                s, e = m.start(), m.end()
                j = m.string.find(out, max(0, s - len(out)), e + len(out))
                if j != -1 and j <= s and j + len(out) >= e:
                    return m.group(0)  # already the owner's wording (a status message edited again)
                return out
            text = rx.sub(one, text)
    except Exception:
        return text
    return text


def saved():
    try:
        return json.load(open(FILE, encoding="utf-8")).get("texts", {})
    except (OSError, ValueError):
        return {}
