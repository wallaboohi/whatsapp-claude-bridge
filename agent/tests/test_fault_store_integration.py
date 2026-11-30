"""Owner 01.12: the agent writes every fault to the v2 store (coalesced) and the 08:00/20:00 report is built from it."""
import os
import sys

from test_agent import agent  # noqa: F401


def test_faults_go_to_the_store_and_the_report_is_built_from_it(agent, tmp_path, monkeypatch):
    mod, _ = agent
    monkeypatch.setenv("FAULTS_DB", str(tmp_path / "faults.db"))
    sys.path.insert(0, os.path.join(mod.ROOT, "tools"))
    import fault_store
    sent = []
    monkeypatch.setattr(mod, "broadcast_system_notice", lambda t, **k: sent.append(t))
    monkeypatch.setattr(mod, "bridge_translate", lambda s, *a, **k: (s, "test"))
    mod._fs_pending.clear()
    for _ in range(5):
        mod.log("live_steps save failed database is locked")  # the burst is coalesced: 1 write now, the rest at flush
    text = mod.fault_digest()
    assert "דוח תקלות" in text and "5×" in text and sent and sent[-1] == text
    db = fault_store.connect()
    row = db.execute("SELECT count, state FROM faults WHERE fp NOT LIKE 'legacy:%'").fetchone()
    assert tuple(row) == (5, "open")
    assert mod.fault_digest() == "", "nothing new since the previous report -> no message"


def test_a_handled_exception_reaches_the_store_with_its_traceback(agent, tmp_path, monkeypatch):
    mod, _ = agent
    monkeypatch.setenv("FAULTS_DB", str(tmp_path / "faults.db"))
    sys.path.insert(0, os.path.join(mod.ROOT, "tools"))
    import fault_store
    mod._fs_pending.clear()
    try:
        {}["x"]
    except KeyError as e:
        mod.log("something failed", e)
    row = fault_store.connect().execute("SELECT sample FROM faults").fetchone()
    assert "Traceback (most recent call last)" in row[0] and "KeyError" in row[0]
