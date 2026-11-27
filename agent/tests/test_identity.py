import os, sqlite3, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
import identity


def _db(path, sql):
    c = sqlite3.connect(path)
    c.executescript(sql)
    c.commit()
    c.close()


def test_master_name_beats_contact_and_lid_resolves(tmp_path, monkeypatch):
    seg, ag = str(tmp_path / "seg.db"), str(tmp_path / "agent.db")
    _db(seg, "CREATE TABLE people (sheet_name TEXT, phone TEXT, phone2 TEXT); INSERT INTO people VALUES ('צגאי טקה','972547029990',NULL);")
    _db(ag, "CREATE TABLE people (id TEXT, phone TEXT, lid TEXT, contact_name TEXT, push_name TEXT);"
            "INSERT INTO people VALUES ('972547029990','972547029990','195','צגאי 4m','T');"
            "INSERT INTO people VALUES ('972500000001','972500000001','777','‏+972 50-000-0001','דנה');"
            "INSERT INTO people VALUES ('972500000002','972500000002','888','+972 50-000-0002',NULL);")
    monkeypatch.setattr(identity, "SEG_DB", seg)
    monkeypatch.setattr(identity, "AGENT_DB", ag)
    n = identity.names()
    assert identity.display_name("195@lid", n) == "צגאי טקה"
    assert identity.display_name("972500000001", n) == "דנה"          # number-only contact name is skipped, push name used
    assert identity.display_name("972500000002", n) == identity.UNKNOWN  # never a number
