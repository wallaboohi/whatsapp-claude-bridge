"""Installs the personal-data guard into .git/hooks/pre-commit (owner 1.12.2026). Idempotent: run again after a fresh clone.
    python tools/install_git_hooks.py
The hook first runs tools/personal_data_guard.py staged (BLOCKS a commit that adds personal data or a key), then the existing docs check
(which only reports). Hooks are local to each clone, so every computer that commits (the desktop; the laptop is a mirror) runs this once."""
import os
import stat
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK = os.path.join(ROOT, ".git", "hooks", "pre-commit")
MARK = "# personal-data-guard (owner 1.12)"
GUARD = f"""{MARK}
PY="agent/.venv/Scripts/python.exe"
[ -x "$PY" ] || PY="python"
"$PY" -I -X utf8 tools/personal_data_guard.py staged || exit 1
"""


def install_filter():
    """1.12: the personal-values filter (tools/personal_filter.py): clean on commit, smudge on checkout. .gitattributes names it; the commands are local."""
    cmd = 'python -I -X utf8 tools/personal_filter.py'
    for k, v in (("filter.yb-personal.clean", cmd + " clean"), ("filter.yb-personal.smudge", cmd + " smudge"), ("filter.yb-personal.required", "false")):
        subprocess.run(["git", "config", k, v], cwd=ROOT, check=True)
    print("מסנן הערכים האישיים הותקן")


def main():
    install_filter()
    old = open(HOOK, encoding="utf-8").read() if os.path.exists(HOOK) else "#!/bin/sh\n"
    if MARK in old:
        print("כבר מותקן")
        return 0
    lines = old.splitlines()
    head = lines[0] if lines and lines[0].startswith("#!") else "#!/bin/sh"
    rest = lines[1:] if lines and lines[0].startswith("#!") else lines
    open(HOOK, "w", encoding="utf-8", newline="\n").write(head + "\n" + GUARD + "\n".join(rest) + "\n")
    os.chmod(HOOK, os.stat(HOOK).st_mode | stat.S_IEXEC)
    print("הותקן:", HOOK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
