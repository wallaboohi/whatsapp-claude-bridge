"""Owner 30.11: the test suite must never write to the REAL central fault log (nightly test runs filled it with ~17 fake faults per night)."""
import os
import sys

from test_agent import agent  # noqa: F401


def test_a_fault_logged_under_pytest_is_not_written_to_the_central_fault_log(agent, tmp_path, monkeypatch):
    mod, _ = agent
    sys.path.insert(0, os.path.join(mod.ROOT, "tools"))
    import fault_log
    monkeypatch.setattr(fault_log, "LOG", str(tmp_path / "faults.jsonl"))
    monkeypatch.setattr(fault_log, "HIST", str(tmp_path / "faults_history.jsonl"))
    mod._faults.clear()
    mod.log("read_other transcript failed", "transcription failed")
    assert mod._faults, "the in-memory tally (hourly digest) still works"
    assert not os.path.exists(fault_log.LOG), "but nothing reaches the central fault log"
    fault_log.record("הגשר (זוהה על ידי הגשר)", "x failed")  # even a direct call is refused under pytest
    assert not os.path.exists(fault_log.LOG)


def test_log_appends_the_traceback_of_the_exception_being_handled(agent, capsys):
    mod, _ = agent
    try:
        raise ValueError("boom")
    except ValueError as e:
        mod.log("something failed", e)
    out = capsys.readouterr().out
    assert "Traceback (most recent call last)" in out and "ValueError: boom" in out
