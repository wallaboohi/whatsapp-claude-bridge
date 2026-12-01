"""Owner 01.12: runbooks run in observe mode - they record, never change a fault or the system."""
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "tools"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import fault_store as fs  # noqa: E402
import runbooks as rb  # noqa: E402


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("FAULTS_DB", str(tmp_path / "faults.db"))
    monkeypatch.setenv("WA_AGENT_DB", str(tmp_path / "agent.db"))
    monkeypatch.setattr(rb, "_cfg", lambda: {})
    return fs


def _attempts(fid):
    return fs.connect().execute("SELECT who, action, result, output FROM attempts WHERE fault_id=?", (fid,)).fetchall()


def test_known_fault_is_observed_not_changed(store):
    fid, *_ = fs.record("db lock: agent.db locked for writing 75 s", kind="db-lock")
    sqlite3.connect(os.environ["WA_AGENT_DB"]).close()
    assert rb.observe_pass()["checked"] == 1
    a = _attempts(fid)
    assert a[0][0] == "runbook" and a[0][1] == "observe: db-lock" and a[0][2] == "cause gone"
    assert "nothing was changed" in a[0][3]
    assert fs.connect().execute("SELECT state FROM faults WHERE id=?", (fid,)).fetchone()[0] == "open"


def test_a_held_lock_is_seen_as_cause_present(store):
    fid, *_ = fs.record("database is locked while writing", kind="db-lock")
    holder = sqlite3.connect(os.environ["WA_AGENT_DB"])
    holder.execute("BEGIN IMMEDIATE")
    try:
        rb.observe_pass()
    finally:
        holder.rollback()
        holder.close()
    assert _attempts(fid)[0][2] == "cause present"


def test_observation_is_rate_limited_and_unknown_faults_are_marked(store):
    a, *_ = fs.record("no such column: quoted_id", kind="schema")
    b, *_ = fs.record("a completely unfamiliar failure xyz", kind="weird")
    rb.observe_pass()
    rb.observe_pass()
    assert len(_attempts(a)) == 1 and len(_attempts(b)) == 1
    assert _attempts(b)[0][1] == "observe: no runbook"


def test_kill_switch(store, monkeypatch):
    fs.record("database is locked", kind="db-lock")
    monkeypatch.setattr(rb, "_cfg", lambda: {"enabled": False})
    assert rb.observe_pass()["checked"] == 0


def test_digest_section_mentions_observe_mode(store):
    fs.record("no such column: quoted_id", kind="schema")
    rb.observe_pass()
    t = rb.digest_section("2000-01-01 00:00:00", "2999-01-01 00:00:00")
    assert "מצב תצפית" in t and "missing-column" in t
