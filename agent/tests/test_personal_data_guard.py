"""Owner 1.12.2026: personal data never goes in with the code (tools/personal_data_guard.py)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
import personal_data_guard as g  # noqa: E402

KNOWN = {"agent", "tools", "dash", "tests"}


def test_personal_types_and_folders_are_never_code():
    for f in ("research/eod-course/sent/a.pdf", "agent/x/photo.JPG", "tools/clip.mp4", "agent/data.xlsx", "x/backup.json.bak", "agent/db.sqlite"):
        assert g.personal_reason(f), f
    assert g.personal_reason("agent/groups_work/gen.py"), "a working-data folder, even for a .py"
    assert not g.personal_reason("tools/phone_access.py") and not g.personal_reason("agent/agent.py")


def test_new_file_verdict_saves_only_code_in_known_folders():
    assert g.new_file_verdict("tools/new_tool.py", KNOWN) == ""
    assert g.new_file_verdict("agent/tests/test_x.py", KNOWN) == ""
    assert g.new_file_verdict("README.md", KNOWN) == ""
    assert g.new_file_verdict("research/notes.md", KNOWN), "personal folder"
    assert g.new_file_verdict("brand_new_dir/tool.py", KNOWN), "a new top-level folder is held for the owner"
    assert g.new_file_verdict("tools/settings.json", KNOWN), "data files (json/txt/toml) are held, not auto-saved"
    assert g.new_file_verdict("whatsapp-mcp-server/providers/groq.toml", {"whatsapp-mcp-server"}), "provider files hold keys"


def test_key_text_is_detected(tmp_path):
    k = tmp_path / "a.py"
    k.write_text('api_key = "' + "A1b2C3d4" * 4 + '"\n', encoding="utf-8")
    ok = tmp_path / "b.py"
    ok.write_text("x = 1\n", encoding="utf-8")
    assert g.holds_key(str(k)) and not g.holds_key(str(ok))


def test_day_sync_is_wired_to_the_guard():
    src = open(os.path.join(os.path.dirname(__file__), "..", "agent.py"), encoding="utf-8").read()
    assert "personal_guard_verdict(f, known_top)" in src and "import personal_data_guard as pdg" in src


def test_a_held_personal_file_is_catalogued_not_deleted(tmp_path, monkeypatch):
    """Owner 1.12: a rejected personal file is recorded as personal data and stays exactly where it is."""
    cat = tmp_path / "CATALOG.jsonl"
    monkeypatch.setattr(g, "CATALOG", str(cat))
    monkeypatch.setattr(g, "HOME", str(tmp_path / "home"))
    f = tmp_path / "research" / "sent" / "doc.pdf"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"%PDF personal")
    assert g.catalog("research/sent/doc.pdf", g.personal_reason("research/sent/doc.pdf"), "held by the daily sync", root=str(tmp_path))
    assert f.exists() and f.read_bytes() == b"%PDF personal", "never moved, changed or deleted"
    e = g.catalog_entries()
    assert len(e) == 1 and e[0]["path"] == "research/sent/doc.pdf" and e[0]["exists"] and e[0]["sha"] and e[0]["status"].startswith("kept on disk")
    assert g.catalog("research/sent/doc.pdf", "x", "again", root=str(tmp_path)) is False, "one record per path + content"
    f.write_bytes(b"%PDF personal v2")  # edited: a new record (content differs)
    assert g.catalog("research/sent/doc.pdf", "x", "again", root=str(tmp_path)) is True and len(g.catalog_entries()) == 2


def test_verify_alarms_when_a_catalogued_file_disappears(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "CATALOG", str(tmp_path / "CATALOG.jsonl"))
    monkeypatch.setattr(g, "HOME", str(tmp_path / "home"))
    monkeypatch.setattr(g, "ROOT", str(tmp_path))
    f = tmp_path / "research" / "a.jpg"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"x" * 10)
    g.catalog("research/a.jpg", "personal", "scan", root=str(tmp_path))
    assert g.verify_catalog() == []
    f.unlink()
    assert [p for p, _ in g.verify_catalog()] == ["research/a.jpg"], "a catalogued file that vanished raises the alarm"


def test_the_guard_never_deletes_or_moves_files():
    src = open(os.path.join(os.path.dirname(__file__), "..", "..", "tools", "personal_data_guard.py"), encoding="utf-8").read()
    for bad in ("os.remove", "os.unlink", "shutil.rmtree", "shutil.move", "os.rename", "send2trash", "git rm", "Remove-Item"):
        assert bad not in src, bad


def test_a_personal_file_gets_a_verified_copy_in_its_home_and_the_original_stays(tmp_path, monkeypatch):
    """Owner 1.12: personal data is placed where it belongs (outside the code), verified by hash, the original untouched."""
    monkeypatch.setattr(g, "CATALOG", str(tmp_path / "CATALOG.jsonl"))
    monkeypatch.setattr(g, "HOME", str(tmp_path / "home"))
    f = tmp_path / "research" / "sent" / "doc.pdf"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"%PDF original")
    g.catalog("research/sent/doc.pdf", "personal", "held", root=str(tmp_path))
    e = g.catalog_entries()[0]
    assert e["home_ok"] and e["home"].endswith("home/research/sent/doc.pdf") and open(e["home"], "rb").read() == b"%PDF original"
    assert f.read_bytes() == b"%PDF original", "the original is untouched"
    # the same path with different content never overwrites the earlier copy
    f.write_bytes(b"%PDF changed")
    g.catalog("research/sent/doc.pdf", "personal", "held again", root=str(tmp_path))
    homes = [x["home"] for x in g.catalog_entries()]
    assert len(set(homes)) == 2 and open(homes[0], "rb").read() == b"%PDF original"


def test_noise_is_not_personal_data():
    for f in (".pytest_tmp/release-1/x.pdf", "agent/run_tmp/a.jpg", "tools/__pycache__/x.pdf", ".aider.tags.cache.v4"):
        assert g.personal_reason(f) == "", f


def test_verify_home_flags_a_missing_or_changed_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "CATALOG", str(tmp_path / "CATALOG.jsonl"))
    monkeypatch.setattr(g, "HOME", str(tmp_path / "home"))
    monkeypatch.setattr(g, "ROOT", str(tmp_path))
    f = tmp_path / "research" / "a.jpg"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"x" * 10)
    g.catalog("research/a.jpg", "personal", "scan", root=str(tmp_path))
    assert g.verify_home() == []
    home = g.catalog_entries()[0]["home"]
    open(home, "wb").write(b"tampered")
    assert [p for p, _ in g.verify_home()] == ["research/a.jpg"]
    os.remove(home)  # test cleanup of the copy only
    assert g.home_sync() == (1, 0, 0) and g.verify_home() == [], "home-sync restores a missing copy from the original"
