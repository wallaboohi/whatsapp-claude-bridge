"""Remediation runbooks for the fault store - OBSERVE MODE ONLY (owner 01.12.2026).

A runbook knows a class of fault: how to recognise it, a READ-ONLY check that says whether the cause is still present, and the fix
it WOULD apply. In observe mode nothing is changed: the engine only writes attempts ("observe ...") next to the fault, so the
owner sees, in the 08:00/20:00 report and in `fault_store.py show <id>`, which faults the bridge already knows how to repair and
whether the cause is still there. Only after the owner has read those records and said so does a runbook get an `apply`.

Rules (bridge_rules 27.11): only bridge code writes the log; AI never writes it; no purchases; no code patch is applied from here.
Kill switch: config.json  "remediation": {"enabled": true, "mode": "observe"}  - any mode other than "observe" is ignored (forced observe).
"""
import datetime as dt
import json
import os
import re
import sqlite3

import fault_store as fs

OBSERVE_EVERY_H = 6       # a fault is re-observed at most this often
NO_RUNBOOK_EVERY_H = 24   # "nobody knows this fault" is recorded once a day -> candidates for the consulting AI (next stage)
MAX_PER_PASS = 40


class Runbook:
    def __init__(self, rid, title, pattern, would, check=None):
        self.id, self.title, self.would = rid, title, would
        self.pattern = re.compile(pattern, re.I)
        self.check = check  # () -> (still_present: bool|None, detail: str); must be read-only. None = cannot tell.


def _probe_agent_db():
    """Is agent.db writable right now? Short write probe (BEGIN IMMEDIATE + rollback), never commits anything."""
    path = os.environ.get("WA_AGENT_DB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "agent", "agent.db")
    if not os.path.exists(path):
        return None, "agent.db not found"
    try:
        c = sqlite3.connect(path, timeout=0.5)
        try:
            c.execute("BEGIN IMMEDIATE")
            c.execute("ROLLBACK")
        finally:
            c.close()
        return False, "agent.db accepts a write now"
    except sqlite3.OperationalError as e:
        return True, f"agent.db still locked: {e}"


def _bridge_up():
    import urllib.request
    try:
        urllib.request.urlopen("http://127.0.0.1:8765/api/status", timeout=3)
        return False, "bridge API answers"
    except Exception as e:  # noqa: BLE001 - 401 also means the bridge is alive
        if getattr(e, "code", 0) in (401, 403):
            return False, "bridge API answers (auth)"
        return True, f"bridge API does not answer: {e}"


RUNBOOKS = [
    Runbook("db-lock", "agent.db locked", r"database is locked|db lock|locked for writing",
            "log who holds the write transaction (already in db_lock_watch); nothing to repair - recovery closes it", _probe_agent_db),
    Runbook("bridge-down", "bridge API not answering", r"connection refused|bridge.*(down|unreachable|not answering)|10061",
            "heal_bridge(): restart the bridge process through its keeper loop", _bridge_up),
    Runbook("missing-column", "schema is behind the code", r"no such (column|table)",
            "run the idempotent schema migration (ALTER TABLE ... ADD COLUMN) for the named table; PRAGMA table_info first"),
    Runbook("translate-429", "translation provider rate limit", r"mymemory|too many requests|HTTP Error 429|\b429\b",
            "set a 30-minute cooldown on the translation provider and fall through to the next one"),
    Runbook("sync-job", "mirror sync failed", r"sync_job|sync failed|control_groups sync",
            "re-run the sync job once after 5 minutes; if it fails again -> needs_help"),
    Runbook("transcription", "voice transcription failed", r"transcri(be|ption)|whisper",
            "re-queue the voice message for transcription with the next engine in the chain"),
]


def _cfg():
    try:
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "agent", "config.json")
        with open(p, encoding="utf-8") as f:
            return json.load(f).get("remediation") or {}
    except Exception:  # noqa: BLE001
        return {}


def enabled():
    return bool(_cfg().get("enabled", True))


def find(fault):
    text = f"{fault.get('title', '')}\n{fault.get('sample', '')}"
    for r in RUNBOOKS:
        if r.pattern.search(text):
            return r
    return None


def _recent(db, fault_id, action_like, hours):
    cutoff = (dt.datetime.now() - dt.timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")
    return db.execute("SELECT 1 FROM attempts WHERE fault_id=? AND action LIKE ? AND at>? LIMIT 1", (fault_id, action_like, cutoff)).fetchone() is not None


def observe_pass():
    """One pass over the open faults. Writes only `attempts` rows (who='runbook'); never changes a fault's state. Returns a summary dict."""
    out = {"checked": 0, "unknown": 0, "cause_gone": 0, "cause_present": 0, "cannot_tell": 0}
    if not enabled():
        return out
    db = fs.connect()
    try:
        faults = [dict(r) for r in db.execute(
            "SELECT * FROM faults WHERE state IN ('open','investigating','fix_attempted') AND merged_into IS NULL AND fp NOT LIKE 'legacy:%' ORDER BY severity, id LIMIT ?",
            (MAX_PER_PASS,))]
    finally:
        db.close()
    for f in faults:
        db = fs.connect()
        try:
            rb = find(f)
            if rb is None:
                if not _recent(db, f["id"], "observe: no runbook", NO_RUNBOOK_EVERY_H):
                    fs.attempt(f["id"], "runbook", "observe: no runbook", "unknown", "no runbook matches; candidate for AI consultation")
                    out["unknown"] += 1
                continue
            if _recent(db, f["id"], "observe: %", OBSERVE_EVERY_H):
                continue
        finally:
            db.close()
        out["checked"] += 1
        present, detail = None, "no read-only check for this class"
        if rb.check:
            try:
                present, detail = rb.check()
            except Exception as e:  # noqa: BLE001
                present, detail = None, f"check crashed: {e}"
        res = {True: "cause present", False: "cause gone", None: "cannot tell"}[present]
        out[{True: "cause_present", False: "cause_gone", None: "cannot_tell"}[present]] += 1
        fs.attempt(f["id"], "runbook", f"observe: {rb.id}", res, f"{detail}. WOULD: {rb.would}. (observe mode - nothing was changed)")
    return out


def digest_section(since, upto):
    """A short block for the 08:00/20:00 report: what the runbooks saw in the range. '' when nothing."""
    db = fs.connect()
    try:
        rows = db.execute("SELECT fault_id, action, result FROM attempts WHERE who='runbook' AND at>? AND at<=? AND action LIKE 'observe: %' "
                          "AND action <> 'observe: no runbook' ORDER BY id", (since, upto)).fetchall()
        unk = db.execute("SELECT count(DISTINCT fault_id) FROM attempts WHERE who='runbook' AND at>? AND at<=? AND action='observe: no runbook'", (since, upto)).fetchone()[0]
    finally:
        db.close()
    last = {}
    for fid, action, res in rows:
        last[fid] = (action.split(": ", 1)[1], res)
    if not last and not unk:
        return ""
    lines = ["🛠 *פתרונות אוטומטיים (מצב תצפית - לא בוצע שינוי)*"]
    for fid, (rid, res) in list(last.items())[:8]:
        he_res = {"cause present": "הסיבה עדיין קיימת", "cause gone": "הסיבה נעלמה", "cannot tell": "לא ניתן לבדוק"}.get(res, res)
        lines.append(f" #{fid} יש מדריך {rid} - {he_res}")
    if unk:
        lines.append(f" {unk} תקלות בלי מדריך מוכן (מועמדות לייעוץ)")
    return "\n".join(lines)
