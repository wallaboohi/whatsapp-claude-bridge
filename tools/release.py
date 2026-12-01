"""Release a new version of the YB AI Bridge for WhatsApp (maintainer).

  release.cmd 1.1.0 "מה השתנה / what changed"            run all checks, commit, tag and push → GitHub builds and publishes
  release.cmd 1.1.0 "…" --dry-run                         everything except commit/tag/push

1. bumps the version everywhere: VERSION, dash/VERSION, .claude-plugin/plugin.json, agent/pyproject.toml
2. adds the notes on top of CHANGELOG.md
3. checks: Go vet + tests, agent tests, MCP import, `claude plugin validate --strict`, no personal data in tracked files
4. commits "Release vX.Y.Z", tags vX.Y.Z, pushes main + tag (GitHub Actions builds the bridge and the dashboard
   and publishes the release; installed tools see it in the dashboard and get a WhatsApp notice the next morning)
"""
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(cmd, cwd=ROOT, env=None):
    print("→", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, cwd=cwd, env={**os.environ, **(env or {})}, text=True, encoding="utf-8", errors="replace", capture_output=True)
    if r.returncode:
        out = (r.stdout or "") + (r.stderr or "")
        print(out[-2000:])
        failed = [l for l in out.splitlines() if l.startswith(("FAILED", "ERROR"))]
        if failed:
            print("\n".join(failed[:5]))
        sys.exit(f"✖ נכשל: {' '.join(cmd)}")
    return r.stdout


def rewrite(rel, fn):
    path = os.path.join(ROOT, *rel.split("/"))
    with open(path, encoding="utf-8", newline="") as f:
        old = f.read()
    new = fn(old)
    if new != old:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(new)


RISKY = (".xlsx", ".xls", ".csv", ".docx", ".doc", ".pdf", ".jpg", ".jpeg", ".heic", ".mp4", ".ogg", ".opus", ".db", ".sqlite",
         ".json.bak", ".zip")
# files in the repo that are allowed to have a "risky" extension (part of the tool itself)
RISKY_OK = ()


def personal_data_scan(patterns):
    # 1.12: checks what is COMMITTED (the index), not the disk copy: tools/personal_filter.py swaps personal values for tokens on commit and
    # back on checkout, so the working copy legitimately holds them while what reaches GitHub does not
    hits = []
    for p in patterns:
        if not p:
            continue
        r = subprocess.run(["git", "grep", "--cached", "-I", "-l", "-F", "-e", p], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                           errors="ignore")
        for f in r.stdout.split("\n"):
            f = f.strip()
            if f and not (f.endswith((".woff2", ".ico", ".png", ".exe", ".sum", ".lock")) or "chart.umd" in f):
                hits.append(f"{f}: {p}")
    return hits


# owner 21.11: GitHub's secret scanning refused v1.2.2 (provider .toml files with API keys); the same patterns as the daily sync
# (agent.py KEY_RX), checked here before anything is bumped or tagged. "sk-" only at a word's start: "risk-education-e-learning…"
# in a course link (25.11) is no key
KEY_RX = re.compile(r"AIza[0-9A-Za-z_\-]{30,}|gsk_[0-9A-Za-z]{30,}|nvapi-[0-9A-Za-z_\-]{30,}|(?<![A-Za-z])sk-[0-9A-Za-z_\-]{30,}|ghp_[0-9A-Za-z]{30,}"
                    r"|(?:api_?key|token|secret|password)\s*[=:]\s*[\"'][0-9A-Za-z_\-\.]{24,}[\"']", re.I)


def key_scan():
    """The lines added by the commits that GitHub has not seen yet, checked for keys. [(commit, file)]"""
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=ROOT, capture_output=True)
    # owner 1.12: `git log -p origin/main..HEAD` hung for hours on this repo (one commit made it never finish; the same commit's diff takes 0.5 s with
    # diff-tree), which made every release and the automatic upload fail. rev-list | diff-tree --stdin gives the same added lines in seconds
    # (a merge commit prints no diff of its own: its lines come from the commits on both sides, which are scanned one by one).
    revs = subprocess.run(["git", "rev-list", "origin/main..HEAD"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    out = subprocess.run(["git", "diff-tree", "--stdin", "-r", "-p", "-U0", "--no-renames", "--no-color"], cwd=ROOT, input=revs, capture_output=True,
                         text=True, encoding="utf-8", errors="replace", timeout=900).stdout
    hits, commit, path = [], "", ""
    for line in out.splitlines():
        if re.fullmatch(r"[0-9a-f]{40}", line):
            commit = line[:8]
        elif line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else line[4:]
        elif line.startswith("+") and not line.startswith("+++") and KEY_RX.search(line) and (commit, path) not in hits:
            hits.append((commit, path))
    return hits


# owner 21.11: on GitHub's build server there is no hub and no NAS — two tests that pulled from hub passed here and failed there.
# The first test run sees both remotes as unreachable addresses, like the build server.
# (url.insteadOf rewrites every hub / NAS address; a second remote.<name>.url would only be added next to the real one)
NO_REMOTES = {"GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "url.C:/no-such-remote/hub/.insteadOf", "GIT_CONFIG_VALUE_0": "4-MINE:",
              "GIT_CONFIG_KEY_1": "url.C:/no-such-remote/nas/.insteadOf", "GIT_CONFIG_VALUE_1": "//10.0.0.154/"}


def workflow_steps(path=None):
    """The steps of .github/workflows/build.yml that run commands, as GitHub reads them: [{name, cwd, shell, env, run}]. A small
    reader for this file's shape (no YAML library in the release tool); "uses:" steps are GitHub's own setup."""
    lines = open(path or os.path.join(ROOT, ".github", "workflows", "build.yml"), encoding="utf-8").read().splitlines()
    steps, cur, block, env_on = [], None, None, False
    for ln in lines:
        s = ln.strip()
        ind = len(ln) - len(ln.lstrip())
        if block is not None:
            if s and ind <= block[0]:
                cur["run"], block = "\n".join(block[1]), None
            else:
                block[1].append(ln[block[0] + 2:] if len(ln) > block[0] + 2 else "")
                continue
        if s.startswith("- "):
            cur = {"name": "", "cwd": "", "shell": "bash", "env": {}, "run": "", "if": ""}
            steps.append(cur)
            s, ind = s[2:].strip(), ind + 2
        if cur is None or ":" not in s:
            continue
        k, v = (x.strip() for x in s.split(":", 1))
        v = re.sub(r"\s+#.*$", "", v).strip()
        if k != "run" and len(v) > 1 and v[0] == v[-1] == '"':  # a quoted name / value; a command keeps its own quotes
            v = v[1:-1]
        if env_on and ind > env_on:
            cur["env"][k] = v
            continue
        env_on = False
        if k == "env":
            env_on = ind
        elif k == "run" and v == "|":
            block = (ind, [])
        elif k in ("run", "name", "shell", "if"):
            cur[k] = v
        elif k == "working-directory":
            cur["cwd"] = v
    if block is not None:
        cur["run"] = "\n".join(block[1])
    return [x for x in steps if x["run"] and not x["if"]]  # "Publish release" (if: a tag) is GitHub's job, not a check


def github_rehearsal(ref=""):
    """Owner 21.11: "checks identical to GitHub's, so an upload never fails there again". GitHub builds a clean checkout — only the
    committed files, no secrets / config / store, no hub and no NAS — and runs build.yml's steps. Here: a clean clone of HEAD and
    the same steps, read from build.yml itself (a change there is checked here too), everything but publishing. '' or the failure."""
    import tempfile
    import glob
    import stat

    def writable(fn, p, _exc):  # git's object files are read-only on Windows
        os.chmod(p, stat.S_IWRITE)
        fn(p)
    for old in glob.glob(os.path.join(tempfile.gettempdir(), "yb-github-rehearsal*")):  # the tool's own earlier rehearsal copies
        try:
            shutil.rmtree(old, onerror=writable)
        except OSError:
            pass  # a file still held: left for the next run; every run has its own folder
    work = os.path.join(tempfile.gettempdir(), f"yb-github-rehearsal-{dt.datetime.now():%Y%m%d-%H%M%S}")
    r = subprocess.run(["git", "clone", "-q", "--no-local", ROOT, work], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        return "clone: " + (r.stderr or "")[-300:]
    if ref:  # an older version (to check that the rehearsal fails where GitHub failed)
        subprocess.run(["git", "-C", work, "checkout", "-q", ref], capture_output=True)
    subprocess.run(["git", "-C", work, "remote", "set-url", "origin", "https://github.com/WallaBoohi/whatsapp-claude-bridge"],
                   capture_output=True)
    bash = shutil.which("bash") or r"C:\Program Files\Git\bin\bash.exe"
    env = {**os.environ, "CI": "true", "GITHUB_ACTIONS": "true", "CGO_ENABLED": "1"}
    env.pop("VIRTUAL_ENV", None)
    for st in workflow_steps(os.path.join(work, ".github", "workflows", "build.yml")):
        e = {**env, **st["env"]}
        if st["shell"].startswith("msys2"):  # GitHub's msys2 UCRT64 with path-type inherit = this PC's UCRT64 gcc first on PATH
            e["PATH"] = "C:/msys64/ucrt64/bin;" + e["PATH"]
        print("  ▶ כמו ב-GitHub:", st["name"] or st["run"].splitlines()[0][:60], flush=True)
        p = subprocess.run([bash, "--noprofile", "--norc", "-e", "-o", "pipefail", "-c", st["run"]], cwd=os.path.join(work, st["cwd"]),
                           env=e, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600)
        if p.returncode:
            out = (p.stdout or "") + (p.stderr or "")
            failed = [l for l in out.splitlines() if l.startswith(("FAILED", "ERROR"))]
            return f"{st['name']}:\n" + "\n".join(failed[:8] or out.strip().splitlines()[-15:])
    return ""


def finish(ver):
    """2.12: resumes a release that stopped after "Release vX.Y.Z" was committed (and pushed) but before the tag: GitHub's build was slow or cancelled.
    Nothing is bumped or committed again. Needs: VERSION == ver, a "Release v<ver>" commit in HEAD's history, no tag yet. Pushes main, waits for GitHub's
    build of HEAD, then tags HEAD and pushes the tag."""
    if open(os.path.join(ROOT, "VERSION"), encoding="utf-8").read().split()[0] != ver:
        sys.exit(f"✖ VERSION אינו {ver}: אין מה להשלים")
    if not run(["git", "log", "--format=%H", "--fixed-strings", f"--grep=Release v{ver}", "-1"]).strip():
        sys.exit(f"✖ אין קומיט 'Release v{ver}' בהיסטוריה")
    if run(["git", "ls-remote", "--tags", "origin", f"v{ver}"]).strip():
        sys.exit(f"✖ התג v{ver} כבר קיים ב-GitHub")
    if run(["git", "status", "--porcelain", "--untracked-files=no", "--", ".", ":(exclude)agent/home/FILES-INDEX.md"]).strip():
        sys.exit("✖ יש שינויים שלא נשמרו (commit) — שמור אותם קודם.")
    keys = key_scan()
    if keys:
        sys.exit("✖ נמצא מה שנראה כמפתח בקומיטים שעוד לא עלו:\n" + "\n".join(f"{c} {f}" for c, f in keys[:10]))
    personal = [os.path.expanduser("~").replace("\\", "/"), os.path.expanduser("~")]
    hits = personal_data_scan([x for x in personal if len(x) > 6])
    if hits:
        sys.exit("✖ נמצא מידע אישי בקבצים שעולים לגיט:\n" + "\n".join(hits))
    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"]).strip()
    sha = run(["git", "rev-parse", "HEAD"]).strip()
    run(["git", "push", "origin", f"{branch}:main"])
    print("▶ ממתין לבנייה של GitHub על הקוד הזה (בלי תג)…", flush=True)
    result = wait_github_build(sha)
    if result != "success":
        sys.exit(f"✖ הבנייה ב-GitHub: {result}. לא נוצר תג.\nhttps://github.com/WallaBoohi/whatsapp-claude-bridge/actions")
    run(["git", "tag", "-a", f"v{ver}", "-m", f"v{ver}"])
    run(["git", "push", "origin", f"v{ver}"])
    print(f"✔ v{ver} פורסמה (הושלם). https://github.com/WallaBoohi/whatsapp-claude-bridge/actions")


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--finish":
        return finish(sys.argv[2])
    if len(sys.argv) < 2 or not re.fullmatch(r"\d+\.\d+\.\d+", sys.argv[1]):
        sys.exit("שימוש: release.cmd X.Y.Z \"מה השתנה\" [--dry-run]")
    ver, notes, dry = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else ""), "--dry-run" in sys.argv
    for a in sys.argv[2:]:  # --notes-file=<utf8 file>: notes without passing Hebrew through the command line
        if a.startswith("--notes-file="):
            notes = open(a.split("=", 1)[1], encoding="utf-8").read().strip()
    import versioning  # owner 14.11: the numbering rules live in tools/versioning.py; a release number that breaks them is refused
    why = versioning.check(ver)
    if why:
        sys.exit("✖ " + why)
    # 2.12: agent/home/FILES-INDEX.md is rewritten by the pre-commit hook after every commit; it always looked "unsaved" and stopped nightly releases
    if run(["git", "status", "--porcelain", "--untracked-files=no", "--", ".", ":(exclude)agent/home/FILES-INDEX.md"]).strip() and not dry:
        sys.exit("✖ יש שינויים שלא נשמרו (commit) — שמור אותם קודם.")
    keys = key_scan()
    if keys:
        sys.exit("✖ נמצא מה שנראה כמפתח בקומיטים שעוד לא עלו ל-GitHub (GitHub יחסום את הדחיפה):\n"
                 + "\n".join(f"{c} {f}" for c, f in keys[:10]) + "\nצריך להוציא אותם מהקומיטים לפני השחרור.")
    if "--rehearsal" in sys.argv:  # owner 21.11 23:50: off by default — GitHub's own build (step 4) is the real check
        print("▶ חזרה על הבנייה של GitHub בעותק נקי (רק קבצים שמורים, בלי hub ו-NAS)", flush=True)
        fail = github_rehearsal()
        if fail:
            sys.exit("✖ הבנייה של GitHub הייתה נכשלת — לא נוצר תג ולא נדחף דבר:\n" + fail)
        print("✔ הבנייה של GitHub עברה בעותק הנקי", flush=True)

    # 1. version everywhere (read before writing; keep each file's line endings)
    for rel in ("VERSION", "dash/VERSION"):
        rewrite(rel, lambda t: re.sub(r"^\S+", ver, t, count=1))
    rewrite(".claude-plugin/plugin.json", lambda t: re.sub(r'("version"\s*:\s*")[^"]*"', rf'\g<1>{ver}"', t, count=1))
    rewrite("agent/pyproject.toml", lambda t: re.sub(r'(?m)^version = ".*"', f'version = "{ver}"', t, count=1))
    # uv.lock carries the project version too; left stale, every `uv run` rewrites it and the dirty tree blocks the
    # nightly save / release (owner 11.11)
    rewrite("agent/uv.lock", lambda t: re.sub(r'(name = "whatsapp-claude-agent"\r?\nversion = ")[^"]*"', rf'\g<1>{ver}"', t, count=1))

    # 2. changelog
    entry = f"## {ver} — {dt.date.today().isoformat()}\n{notes or '—'}\n\n"
    rewrite("CHANGELOG.md", lambda t: t if f"## {ver} " in t else
            re.sub(r"# Changelog\r?\n\r?\n", lambda m: m.group(0) + entry, t, count=1))

    # 3. checks
    go = shutil.which("go") or "C:/Program Files/Go/bin/go.exe"
    env = {"CGO_ENABLED": "1", "PATH": "C:/msys64/ucrt64/bin;" + os.environ["PATH"]}
    run([go, "vet", "."], cwd=os.path.join(ROOT, "whatsapp-bridge"), env=env)
    run([go, "test", "./..."], cwd=os.path.join(ROOT, "whatsapp-bridge"), env=env)
    uv = shutil.which("uv") or os.path.expanduser("~/.local/bin/uv.exe")
    # owner 21.11 23:50: one run (it was 8 — the same suite at 7 fake clocks, ~20 minutes, since 10.11); --clocks brings them back
    os.makedirs(os.path.join(ROOT, ".pytest_tmp"), exist_ok=True)  # owner 20.11: Temp\pytest-of-* was ACL-locked and failed the night release
    clocks = ("2026-11-10 02:00", "2026-11-10 07:00", "2026-11-10 12:00", "2026-11-10 23:30",
              "2026-11-13 15:00", "2026-11-14 23:59", "2026-12-31 23:59") if "--clocks" in sys.argv else ()
    for when in ("",) + clocks:
        if when:
            print("  🕒 שעון מדומה:", when)
        # owner 21.11: a fresh folder for every run — pytest empties --basetemp first, and a file still held by the previous run
        # (20.11 03:09: PermissionError in .pytest_tmp) failed the night release
        base = os.path.join(ROOT, ".pytest_tmp", f"release-{dt.datetime.now():%Y%m%d-%H%M%S}-{len(when or 'now')}-{os.getpid()}")
        run([uv, "run", "-q", "--no-sync", "--group", "dev", "pytest", "-q", "-p", "no:cacheprovider", "--basetemp", base, "tests"],
            cwd=os.path.join(ROOT, "agent"), env={"FAKE_NOW": when} if when else NO_REMOTES)
    run([uv, "run", "-q", "python", "-c", "import main, extras"], cwd=os.path.join(ROOT, "whatsapp-mcp-server"))
    claude = shutil.which("claude")
    if claude:
        run([claude, "plugin", "validate", "--strict", "."])
    cfg = {}
    try:
        cfg = json.load(open(os.path.join(ROOT, "agent", "config.json"), encoding="utf-8"))
    except Exception:
        pass
    personal = [cfg.get("claude_group", ""), os.path.expanduser("~").replace("\\", "/"), os.path.expanduser("~")]
    try:
        pol = json.load(open(os.path.join(ROOT, "whatsapp-bridge", "store", "send_policy.json"), encoding="utf-8"))
        personal += [o.split("@")[0] for o in pol.get("owner", [])]
    except Exception:
        pass
    # photos / Excel / PDF are not text-scanned: list them and ASK (the owner decides) — continue with --allow-files
    files = [f for f in run(["git", "ls-files"]).split() if f.lower().endswith(RISKY) and f not in RISKY_OK]
    if files and "--allow-files" not in sys.argv:
        sys.exit("❓ יש בגיט קבצים שכדאי לבדוק לפני פרסום (תמונה / אקסל / PDF):\n" + "\n".join(files)
                 + "\nמה לעשות? להסיר אותם מהגיט, או להריץ שוב עם --allow-files כדי לפרסם איתם.")
    hits = personal_data_scan([x for x in personal if len(x) > 6])
    if hits:
        sys.exit("✖ נמצא מידע אישי בקבצים שעולים לגיט:\n" + "\n".join(hits))
    print("✔ כל הבדיקות עברו")
    bumped = BUMPED
    if dry:
        run(["git", "checkout", "--"] + bumped)
        print("(dry run — לא נשמר ולא פורסם)")
        return

    # 4. commit, push main, wait for GitHub's build of it, and only then tag (owner 21.11 23:50: v1.2.2 and v1.2.3 were tagged
    # before GitHub built them, both builds failed and both numbers were spent)
    run(["git", "add"] + bumped)
    run(["git", "commit", "-m", f"Release v{ver}\n\n{notes}"])
    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"]).strip()
    sha = run(["git", "rev-parse", "HEAD"]).strip()
    run(["git", "push", "origin", f"{branch}:main"])
    print("▶ ממתין לבנייה של GitHub על הקוד הזה (בלי תג)…", flush=True)
    result = wait_github_build(sha)
    if result != "success":
        sys.exit(f"✖ הבנייה ב-GitHub: {result}. לא נוצר תג, ומספר הגרסה {ver} לא נשרף.\n"
                 "https://github.com/WallaBoohi/whatsapp-claude-bridge/actions")
    print("✔ הבנייה ב-GitHub עברה", flush=True)
    run(["git", "tag", "-a", f"v{ver}", "-m", f"v{ver}"])
    run(["git", "push", "origin", f"v{ver}"])
    versioning.consume(ver)
    print(f"✔ v{ver} פורסמה. GitHub בונה את הקבצים: https://github.com/WallaBoohi/whatsapp-claude-bridge/actions")


BUMPED = ["VERSION", "dash/VERSION", ".claude-plugin/plugin.json", "agent/pyproject.toml", "agent/uv.lock", "CHANGELOG.md"]


def wait_github_build(sha, minutes=40):
    """The result of GitHub's build of this commit on main: "success", "failure", ... or "no answer" after `minutes`."""
    import time
    gh = shutil.which("gh") or r"C:\Program Files\GitHub CLI\gh.exe"
    end = time.time() + minutes * 60
    while time.time() < end:
        r = subprocess.run([gh, "run", "list", "-R", "WallaBoohi/whatsapp-claude-bridge", "--commit", sha, "--branch", "main",
                            "--json", "status,conclusion", "-q", ".[0] | \"\\(.status) \\(.conclusion)\""],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        status, _, conclusion = (r.stdout or "").strip().partition(" ")
        if status == "completed":
            return conclusion or "unknown"
        time.sleep(20)
    return "no answer"

if __name__ == "__main__":
    # owner 21.11: a dry run that fails must leave the files as they were too (its bump to 1.2.2 stayed behind and would have
    # stopped the night release on "uncommitted changes"); the exact contents are kept, so nothing else in them is lost
    _before = {f: open(os.path.join(ROOT, f), encoding="utf-8", newline="").read() for f in BUMPED if os.path.exists(os.path.join(ROOT, f))}
    try:
        main()
    except SystemExit as e:
        if e.code not in (0, None) and "--dry-run" in sys.argv:
            for f, txt in _before.items():
                with open(os.path.join(ROOT, f), "w", encoding="utf-8", newline="") as fh:
                    fh.write(txt)
            print("↩️ בדיקת השחרור נכשלה: הקבצים הוחזרו כמו שהיו")
        # a failed release must not leave the version bump behind: it blocked the next night ("uncommitted changes")
        if e.code not in (0, None) and "--dry-run" not in sys.argv and not str(e.code).startswith("✖ יש שינויים"):
            head = subprocess.run(["git", "log", "-1", "--format=%s"], cwd=ROOT, capture_output=True, text=True).stdout
            if not head.startswith("Release v"):
                subprocess.run(["git", "checkout", "--"] + BUMPED, cwd=ROOT)
                print("↩️ מספר הגרסה הוחזר (השחרור לא בוצע)")
        raise
