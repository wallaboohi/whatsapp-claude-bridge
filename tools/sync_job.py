"""Hourly two-way sync between the two computers (owner 23.11 13:55). Runs from either computer; the other is the peer.

  uv run -q --no-project python -I -X utf8 tools/sync_job.py          run once (the hourly task calls this)
  uv run -q --no-project python -I -X utf8 tools/sync_job.py log [N]   show the last N log lines

What one run does, in order, each step logged with ok / fail and the reason:
  1. code here   : git fetch hub; behind -> pull --ff-only; ahead -> push hub HEAD:main; diverged -> stop and log (never forced)
  2. code peer   : same on the peer over ssh (the peer pushes its own commits to hub, then pulls the others'); the bridge is NOT
                   rebuilt or restarted here — a Go change is only logged (a rebuild is the nightly job's / the owner's decision)
  3. files       : tools/peer_sync.py merge_files — lines one side lacks are added to the other, JSON settings only add missing
                   keys, backups kept; nothing is overwritten
Log: agent/sync_log.jsonl (one JSON line per step) and agent/home/SYNC-LOG.md (readable, newest last).
"""
import contextlib
import datetime as dt
import io
import json
import os
import socket
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import peer_sync as ps  # noqa: E402

HOST = socket.gethostname()
JSONL = os.path.join(ROOT, "agent", "sync_log.jsonl")
MD = os.path.join(ROOT, "agent", "home", "SYNC-LOG.md")


def log(step, ok, detail):
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    rec = {"at": now, "from": HOST, "peer": ps.PEER, "step": step, "ok": ok, "detail": detail}
    with open(JSONL, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    with open(MD, "a", encoding="utf-8") as f:
        f.write(f"- {now} [{HOST}->{ps.PEER}] {step}: {'✅' if ok else '❌'} {detail}\n")
    print(f"{step}: {'ok' if ok else 'FAIL'} {detail}")
    if not ok:
        _fault(step, detail)


def _fault(step, detail):
    """הגשר עצמו רושם כשל סנכרון ביומן התקלות (יקיר 27.11): לא בינה ולא ידנית."""
    try:
        subprocess.run([sys.executable, "-X", "utf8", os.path.join(ROOT, "tools", "fault_log.py"), "add", "bridge",
                        f"sync_job {step}: {detail}"[:300], "--machine", HOST, "--details", "tools/sync_job.py"],
                       cwd=ROOT, capture_output=True, timeout=30)
    except Exception:  # noqa: BLE001
        pass


def blocking_untracked(out):
    """קבצים לא מנוהלים שחוסמים משיכה (git: 'untracked working tree files would be overwritten')"""
    if "untracked working tree files would be overwritten" not in out:
        return []
    names, on = [], False
    for l in out.splitlines():
        if "untracked working tree files would be overwritten" in l:
            on = True
            continue
        if on:
            if l.startswith(("	", "    ")) and l.strip():
                names.append(l.strip())
            else:
                break
    return names


def git(args, cwd=ROOT):
    r = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout + r.stderr).strip()


def counts(run):
    """(behind, ahead) of HEAD vs hub/main, or None"""
    out = run("rev-list --left-right --count hub/main...HEAD")
    parts = out.split()
    return (int(parts[0]), int(parts[1])) if len(parts) == 2 and all(p.isdigit() for p in parts) else None


def code_here():
    rc, out = git(["fetch", "hub"])
    if rc:
        return log("code-here", False, "fetch hub failed: " + out[-150:])
    c = counts(lambda a: git(a.split())[1])
    if c is None:
        return log("code-here", False, "cannot compare with hub/main")
    behind, ahead = c
    if behind and ahead:
        return log("code-here", False, f"diverged (behind {behind}, ahead {ahead}) — stopped, not forced; the owner/session decides")
    if behind:
        rc, out = git(["pull", "--ff-only", "hub", "main"])
        bl = blocking_untracked(out) if rc else []
        if bl:
            bk = os.path.join(ROOT, "agent", "tmp", "sync_backup", dt.datetime.now().strftime("%Y%m%d-%H%M%S"))
            for n in bl:
                dst = os.path.join(bk, n)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                os.replace(os.path.join(ROOT, n), dst)
            rc, out = git(["pull", "--ff-only", "hub", "main"])
            out = f"(moved {len(bl)} blocking untracked file(s) to backup {bk}) " + out
        return log("code-here", rc == 0, f"pulled {behind} commit(s)" if rc == 0 else "pull blocked (local changes?): " + out[-150:])
    if ahead:
        rc, out = git(["push", "hub", "HEAD:main"])
        return log("code-here", rc == 0, f"pushed {ahead} commit(s) to hub" if rc == 0 else "push failed: " + out[-150:])
    log("code-here", True, "in step with hub")


def code_peer():
    g = f"git -C {ps.PEER_ROOT} "
    out = ps.ssh(g + "fetch hub")
    if "fatal" in out or "error" in out.lower():
        return log("code-peer", False, "peer fetch failed: " + out[-150:])
    c = counts(lambda a: ps.ssh(g + a))
    if c is None:
        return log("code-peer", False, "cannot compare on the peer")
    behind, ahead = c
    if behind and ahead:
        return log("code-peer", False, f"peer diverged (behind {behind}, ahead {ahead}) — stopped, not forced")
    if ahead:
        o = ps.ssh(g + "push hub HEAD:main")
        return log("code-peer", "rejected" not in o and "fatal" not in o, f"peer pushed {ahead} commit(s)" + ("" if "rejected" not in o and "fatal" not in o else ": " + o[-150:]))
    if behind:
        before = ps.ssh(g + "rev-parse HEAD").strip()
        o = ps.ssh(g + "pull --ff-only hub main")
        after = ps.ssh(g + "rev-parse HEAD").strip()
        bl = blocking_untracked(o) if before == after else []
        if bl:
            stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            bk = f"{ps.PEER_ROOT}/agent/tmp/sync_backup/{stamp}"
            for n in bl:
                cmd = ("New-Item -ItemType Directory -Force '%s/%s' | Out-Null; Move-Item -Force '%s/%s' '%s/%s'"
                       % (bk, os.path.dirname(n), ps.PEER_ROOT, n, bk, n))
                ps.ssh('powershell -NoProfile -Command "' + cmd + '"')
            o = ps.ssh(g + "pull --ff-only hub main")
            after = ps.ssh(g + "rev-parse HEAD").strip()
            log("code-peer-heal", before != after, f"moved {len(bl)} blocking untracked file(s) on the peer to {bk}")
        if before == after:
            return log("code-peer", False, "peer pull did not move: " + o[-150:])
        go = ps.ssh(g + f"diff --name-only {before} {after} -- whatsapp-bridge")
        extra = " (Go files changed: bridge not rebuilt here, left to the nightly job / owner)" if ".go" in go else ""
        return log("code-peer", True, f"peer pulled {behind} commit(s){extra}")
    log("code-peer", True, "peer in step with hub")


def files():
    buf = io.StringIO()
    try:
        with tempfile.TemporaryDirectory(prefix="syncjob_", dir=os.path.join(ROOT, "agent", "tmp")) as t, contextlib.redirect_stdout(buf):
            ps.merge_files(t)
    except Exception as e:  # noqa: BLE001
        return log("files", False, f"{type(e).__name__}: {str(e)[:150]}")
    changed = [l for l in buf.getvalue().splitlines() if "already in step" not in l]
    log("files", True, "; ".join(changed)[:300] if changed else "all merged files already in step")


def main(a):
    if a and a[0] == "log":
        n = int(a[1]) if len(a) > 1 else 20
        print("\n".join(open(MD, encoding="utf-8").read().splitlines()[-n:]) if os.path.exists(MD) else "no log yet")
        return 0
    os.makedirs(os.path.join(ROOT, "agent", "tmp"), exist_ok=True)
    for step in (code_here, code_peer, files):
        try:
            step()
        except Exception as e:  # noqa: BLE001
            log(step.__name__.replace("_", "-"), False, f"{type(e).__name__}: {str(e)[:150]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
