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
