"""Recycle-bin guard (owner Yakir, 26.11.2026): nothing is deleted for good before it is checked that nothing was lost.

    uv run -q --no-project python -I -X utf8 tools/recycle_guard.py check <path> [<path> ...]
    uv run -q --no-project python -I -X utf8 tools/recycle_guard.py purge <path> --reason "<why nothing is lost / why no replacement>"

check: for each path (file or folder) reports whether its code names (functions/classes) and file names still appear
elsewhere in the repo, TODO markers inside it, and whether git knows it (committed or not). Exit 1 if anything is unaccounted for.
purge: refuses without --reason; with it, logs the decision to agent/home/recycle_log.md and then deletes. The bridge
is a unit that works without any AI provider, so every AI must pass here before a permanent delete.
"""
import argparse
import datetime
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "agent", "home", "recycle_log.md")
SCAN_EXT = (".py", ".go", ".md", ".json", ".js", ".html", ".ps1", ".sh")
NAME_RE = re.compile(r"^\s*(?:def|class|func)\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w{4,})", re.M)


def files_of(path):
    if os.path.isfile(path):
        return [path]
    out = []
    for d, _, fs in os.walk(path):
        out += [os.path.join(d, f) for f in fs]
    return out


def repo_text(exclude):
    ex = {os.path.abspath(p) for p in exclude}
    buf = []
    for d, ds, fs in os.walk(ROOT):
        ds[:] = [x for x in ds if x not in (".git", "node_modules", "__pycache__", "store", ".venv")]
        for f in fs:
            p = os.path.abspath(os.path.join(d, f))
            if f.endswith(SCAN_EXT) and p not in ex:
                try:
                    buf.append(open(p, encoding="utf-8", errors="replace").read())
                except OSError:
                    pass
    return "\n".join(buf)


def check(paths):
    fl = [f for p in paths for f in files_of(p)]
    text = repo_text(fl)
    bad = 0
    for f in fl:
        problems = []
        base = os.path.basename(f)
        try:
            src = open(f, encoding="utf-8", errors="replace").read()
        except OSError:
            src = ""
        tracked = subprocess.run(["git", "-C", ROOT, "ls-files", "--error-unmatch", f],
                                 capture_output=True).returncode == 0
        if not tracked:
            problems.append("not in git: the content exists only here")
        names = sorted(set(NAME_RE.findall(src)))
        gone = [n for n in names if n not in text]
        if names and len(gone) == len(names):
            problems.append(f"none of its {len(names)} functions appear elsewhere: {', '.join(gone[:5])}")
        elif gone:
            problems.append(f"{len(gone)} of {len(names)} functions appear nowhere else: {', '.join(gone[:5])}")
        todos = re.findall(r"(?:TODO|FIXME|XXX).*", src)
        if todos:
            problems.append(f"{len(todos)} TODO markers, e.g. {todos[0][:70]}")
        if not names and base not in text and f.endswith((".py", ".go")):
            problems.append("file name referenced nowhere (no sign it was replaced)")
        print(("⚠️ " if problems else "✅ ") + f)
        for p in problems:
            print("    - " + p)
        bad += bool(problems)
    print(f"\n{bad} of {len(fl)} files need an explanation (purge --reason) before a permanent delete." if bad
          else "\nAll accounted for: still referenced or committed; purge needs a short --reason anyway.")
    return 1 if bad else 0


def purge(paths, reason):
    if not reason or len(reason.strip()) < 10:
        print("refused: --reason (what replaced it / why nothing is lost) is required")
        return 2
    with open(LOG, "a", encoding="utf-8") as lg:
        for p in paths:
            lg.write(f"- {datetime.datetime.now():%Y-%m-%d %H:%M} `{os.path.abspath(p)}` deleted for good. Reason: {reason.strip()}\n")
    for p in paths:
        shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        print("deleted:", p)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "purge"])
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--reason", default="")
    a = ap.parse_args()
    sys.exit(check(a.paths) if a.cmd == "check" else purge(a.paths, a.reason))


if __name__ == "__main__":
    main()
