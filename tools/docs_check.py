"""Docs-vs-code check (owner Yakir, 24.11.2026): the tables of contents and the legend must match the code that really exists.

Run on every bridge restart (agent.docs_check_loop) and by hand:
    uv run -q --no-project python -I -X utf8 tools/docs_check.py [--fix] [--json]

What it compares (the code is the truth, the documents follow):
  1. every tool file in tools/ and every shared tool in tools/box/shared/ is mentioned in the documents
  2. every bridge API endpoint registered in whatsapp-bridge/*.go is mentioned in the documents
  3. every path the documents point at (`tools/x.py`, `agent/...`) really exists (a stale entry = a document gap too)
--fix first rebuilds the machine-built index (tools/build_file_index.py), so only real gaps remain.
Writes agent/home/DOCS-GAPS.md (the gaps, or "none") and prints a one-line summary; exit code 0 always (it reports, never blocks).
"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.join(ROOT, "agent", "home")
DOCS = [os.path.join(HOME, p) for p in (
    "index/tools.md", "index/code.md", "index/groups.md", "index/personal.md", "AI-KNOWLEDGE.md", "SYSTEM-MAP.md",
    "whatsapp-capabilities.md", "FILES-INDEX.md", "bridge_rules.md", "MACHINES.md")]
DOCS += [os.path.join(ROOT, p) for p in ("4M-MAP.md", "AGENTS.md", "ARCHITECTURE.md", "tools/toolbox.json")]
SKIP_TOOLS = {"__pycache__", "setup.py", "selftest.py"}
# endpoints that are internal plumbing, not capabilities anybody asks for
SKIP_ENDPOINTS = {"status", "health", "policy", "send", "download", "messages"}


def read(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def corpus():
    return "\n".join(read(p) for p in DOCS)


def tool_files():
    out = []
    for n in sorted(os.listdir(os.path.join(ROOT, "tools"))):
        if n in SKIP_TOOLS or n.startswith(("_", ".", "test_")) or n.endswith((".json", ".pyc", ".md")) or ".local-" in n:
            continue
        # תיקייה היא לא כלי, ועותק גיבוי/סיופאי של קובץ אינו כלי נוסף (01.12.2026)
        if not os.path.isfile(os.path.join(ROOT, "tools", n)) or re.search(r"\.(bak|orig|old|supply)([.-]|$)|~$", n):
            continue
        out.append("tools/" + n)
    st = os.path.join(ROOT, "tools", "box", "shared")
    if os.path.isdir(st):
        out += ["tools/box/shared/" + n for n in sorted(os.listdir(st)) if os.path.isdir(os.path.join(st, n)) and not n.startswith("_")]
    return out


def endpoints():
    found = set()
    d = os.path.join(ROOT, "whatsapp-bridge")
    for n in os.listdir(d):
        if n.endswith(".go") and not n.endswith("_test.go"):
            for m in re.finditer(r'(?:adminHandler|HandleFunc)\(\s*"/api/([a-z_0-9]+)"', read(os.path.join(d, n))):
                found.add(m.group(1))
    return sorted(found - SKIP_ENDPOINTS)


def stale_paths(text):
    bad = set()
    for m in re.finditer(r"(?<![\w/.])((?:tools|agent/home|agent/providers)/[\w./-]+\.(?:py|md|json|ps1|cmd))", text):
        p = m.group(1)
        if "<" in p or "*" in p or p.endswith("/"):
            continue
        if not os.path.exists(os.path.join(ROOT, p)):
            bad.add(p)
    return sorted(bad)


def check():
    text = corpus()
    low = text.lower()
    missing_tools = [t for t in tool_files() if t.lower() not in low and os.path.basename(t).lower() not in low]
    missing_eps = [e for e in endpoints() if e not in low]
    stale = stale_paths("\n".join(read(p) for p in DOCS if not p.endswith("FILES-INDEX.md")))
    return {"tools_not_documented": missing_tools, "endpoints_not_documented": missing_eps, "documents_point_to_missing_files": stale}


def main(argv):
    if "--fix" in argv:
        try:
            subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(ROOT, "tools", "build_file_index.py")], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        except Exception as e:  # noqa: BLE001
            print("build_file_index failed:", type(e).__name__, str(e)[:120])
    r = check()
    total = sum(len(v) for v in r.values())
    lines = ["# פערים בין תוכן העניינים והמקרא לבין הקוד", "",
             "נבנה אוטומטית ב-`tools/docs_check.py` בכל הפעלה מחדש של הגשר (יקיר 24.11). הקוד הוא האמת; הפער נסגר ברישום בתוכן העניינים/במקרא.", ""]
    names = {"tools_not_documented": "כלים שקיימים בקוד ואינם מוזכרים בתוכן העניינים/במקרא",
             "endpoints_not_documented": "נקודות קצה של הגשר (Go) שאינן מוזכרות",
             "documents_point_to_missing_files": "נתיבים במסמכים שהקובץ שלהם לא קיים"}
    for k, v in r.items():
        lines.append(f"## {names[k]} ({len(v)})")
        lines += [f"- {x}" for x in v] or ["- אין"]
        lines.append("")
    try:
        with open(os.path.join(HOME, "DOCS-GAPS.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines))
    except OSError as e:
        print("could not write DOCS-GAPS.md:", e)
    if "--json" in argv:
        print(json.dumps(r, ensure_ascii=False))
    else:
        print(f"docs_check: {total} gaps" + "".join(f" · {k}={len(v)}" for k, v in r.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
