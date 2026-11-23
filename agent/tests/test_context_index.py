"""מנגנון ניסוח ההקשר (owner 23.11 evening): tables of contents by kind, opened on demand — Groq first."""
import json

from test_agent import agent  # noqa: F401


def _typed(mod, monkeypatch, tmp_path):
    import bridge_direct as bd
    import context_index as ci
    monkeypatch.setattr(ci, "DIR", str(tmp_path / "index"))
    monkeypatch.setattr(bd, "MCP", type("M", (), {"tools": lambda self: [{"name": "send_file", "description": "Send a file."}]})())
    monkeypatch.setattr(mod, "providers", lambda: {"groq": {"lean": True}, "gemini": {}, "kilo": {"context_map": "typed"}})
    return bd, ci


def test_groq_gets_the_short_map_with_the_four_kinds_and_others_keep_the_full_one(agent, monkeypatch, tmp_path):
    mod, _ = agent
    _typed(mod, monkeypatch, tmp_path)
    short = mod.bridge_map_text("groq", mod.PRIMARY)
    assert "מנגנון ניסוח ההקשר" in short and all(k in short for k in ("tools", "code", "groups", "personal"))
    assert "index_search" in short and "FILES-INDEX" not in short, "the long list of files stays out"
    assert "מנגנון ניסוח ההקשר" not in mod.bridge_map_text("gemini", mod.PRIMARY), "the trial is Groq only"
    assert mod.typed_context("kilo"), "providers.json context_map: typed opens it for another provider"


def test_search_by_hebrew_words_finds_the_tool_and_the_full_plugin_path(agent, monkeypatch, tmp_path):
    mod, _ = agent
    bd, ci = _typed(mod, monkeypatch, tmp_path)
    plug = tmp_path / "ppe-tracker"
    (plug / "segment_d_state").mkdir(parents=True)
    (plug / "daily_report_plus.py").write_text("", encoding="utf-8")
    monkeypatch.setitem(mod.CFG, "plugins", [str(plug / "wa_plugin.py")])
    g = "120363431750792742@g.us"
    open(mod.GROUPS_FILE, "w", encoding="utf-8").write(json.dumps(
        {g: {"name": "אוטומציה 4M-D", "automations": ["segment_d"]}, "120363431750792742@g": {"us": {"automations": ["x"]}}}))
    ci.build(mod, bd, force=True)
    assert "send_file" in ci.search("tools", "שליחת קובץ")
    assert "draft_message" in ci.search("tools", "הודעה לאדם אחר")
    found = ci.search("groups", "דוח יומי מקטע")
    assert str(plug).replace("\\", "/") in found, "outside the bridge folder: the full path (Gemini ran dir ppe-tracker/ from the bridge)"
    heads = ci.search("groups")
    assert "אוטומציה 4M-D" in heads and "@g\n" not in heads and "## us" not in heads, "the broken groups.json key is not a group"
    miss = ci.search("personal", "שקשוקה")
    assert "הפרקים שיש בו" in miss and "אנשים" in miss, "nothing found: the sections, never an empty answer"
    assert "סוג לא מוכר" in ci.search("weather")


def test_index_search_is_a_bridge_tool():
    import bridge_direct as bd
    assert "index_search" in bd.BRIDGE_TOOLS
    assert bd.BRIDGE_TOOLS["index_search"][2]["properties"]["kind"]["enum"] == ["tools", "code", "groups", "personal"]
