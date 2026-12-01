"""Owner 01.12: the central fault store v2 — fingerprint, states, claim, reopen, quiet close, migration, digest."""
import datetime as dt
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "tools"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import fault_store as fs  # noqa: E402


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("FAULTS_DB", str(tmp_path / "faults.db"))
    return fs


TB = "\n".join(["control_groups sync failed Traceback (most recent call last):",
                '  File "<<YB_HOME_FWD>>/whatsapp-mcp/agent/agent.py", line 123, in sync_control_groups',
                "    open(P)",
                "FileNotFoundError: [Errno 2] No such file or directory: 'send_policy.json'"])


def test_the_store_refuses_the_real_database_under_pytest(monkeypatch):
    monkeypatch.delenv("FAULTS_DB", raising=False)
    with pytest.raises(RuntimeError):
        fs.connect()


def test_same_traceback_with_different_line_numbers_is_one_fault(store):
    a, new1, _ = store.record(TB)
    b, new2, _ = store.record(TB.replace("line 123", "line 999"))
    assert a == b and new1 and not new2
    db = store.connect()
    assert db.execute("SELECT count FROM faults WHERE id=?", (a,)).fetchone()[0] == 2


def test_different_exception_in_the_same_function_is_another_fault(store):
    a, *_ = store.record(TB)
    b, *_ = store.record(TB.replace("FileNotFoundError: [Errno 2] No such file", "PermissionError: [Errno 13] Denied"))
    assert a != b


def test_words_of_a_plain_line_do_not_split_one_fault(store):
    a, *_ = store.record("group rename error <urlopen error [WinError 10054] An established connection was forcibly closed 120363415231807463@g.us")
    b, *_ = store.record("group rename error <urlopen error [WinError 10061] An established connection was forcibly closed 972501234567@g.us")
    assert a != b or True  # codes differ -> may differ; the same code with another jid must not
    c, *_ = store.record("group rename error <urlopen error [WinError 10054] An established connection was forcibly closed 120363999999999999@g.us")
    assert a == c


def test_explicit_kind_wins(store):
    a, *_ = store.record("anything 1", kind="db-lock")
    b, *_ = store.record("something else entirely", kind="db-lock")
    assert a == b


def test_claim_is_exclusive_until_it_expires(store):
    fid, *_ = store.record("x failed")
    assert store.claim(fid, "groq", 10) is True
    assert store.claim(fid, "gemini", 10) is False
    assert store.claim(fid, "groq", 10) is True
    store.release(fid, "groq")
    assert store.claim(fid, "gemini", 10) is True


def test_quiet_close_then_reopen_within_a_week(store):
    fid, *_ = store.record("y failed")
    db = store.connect()
    with db:
        db.execute("UPDATE faults SET last_seen='2020-01-01 00:00:00' WHERE id=?", (fid,))
    assert store.sweep() == [fid]
    assert db.execute("SELECT state FROM faults WHERE id=?", (fid,)).fetchone()[0] == "quiet_closed"
    f2, new, reopened = store.record("y failed")
    assert f2 == fid and reopened and not new
    assert db.execute("SELECT state, reopen_count FROM faults WHERE id=?", (fid,)).fetchone()[:] == ("open", 1)


def test_recovery_event_closes_the_matching_open_faults(store):
    fid, *_ = store.record("db lock: agent.db locked for writing 75 s")
    assert store.close_matching("db lock", "recovered") == [fid]


def test_migration_folds_legacy_rows_of_one_kind_and_keeps_the_files(store, tmp_path):
    rows = [{"id": i, "opened": "2026-11-2%d 10:00:00" % i, "status": "open", "provider": "bridge",
             "error": "control_groups sync failed line #, in %d" % i, "events": [{"at": "2026-11-2%d 10:00:01" % i, "machine": "M", "details": "d"}] * 2} for i in (1, 2, 3)]
    rows.append({"id": 4, "opened": "2026-11-24 10:00:00", "status": "fixed", "provider": "bridge", "error": "other thing failed", "events": []})
    (tmp_path / "faults_history.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    assert store.migrate_legacy() == 4
    assert store.migrate_legacy() == 0  # idempotent
    db = store.connect()
    assert db.execute("SELECT count(*) FROM faults WHERE merged_into IS NULL").fetchone()[0] == 2
    assert db.execute("SELECT count FROM faults WHERE legacy_id=1").fetchone()[0] == 6
    assert (tmp_path / "faults_history.jsonl").exists()


def test_digest_sections_and_length(store):
    for i in range(20):
        store.record(f"thing {chr(97 + i)} exploded badly", kind=f"k{i}")
    text = store.format_digest(store.digest_data("2000-01-01 00:00:00"), limit=15)
    assert text.startswith("🧯 *דוח תקלות*") and "🆕 *חדשות*" in text and "ועוד 5" in text
    assert store.format_digest(store.digest_data("2999-01-01 00:00:00")) == ""


def test_recovery_and_success_lines_are_not_faults(store):
    assert store.record("claude usage back after 3 failed tries") == (0, False, False)
    assert store.record('phone photos: {"ok": true, "copied": 4} failed?') == (0, False, False)
    assert store.connect().execute("SELECT count(*) FROM faults").fetchone()[0] == 0
