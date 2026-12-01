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


def test_every_provider_gets_the_legend_of_capabilities(agent, monkeypatch, tmp_path):
    """Owner 23.11 22:30: OpenCode answered 'no access to weather' — the bridge has a weather tool. Every map carries the legend."""
    mod, _ = agent
    bd, ci = _typed(mod, monkeypatch, tmp_path)
    for name in ("groq", "gemini", "opencode"):
        m = mod.bridge_map_text(name, mod.PRIMARY)
        assert "מקרא יכולות" in m and "get_weather" in m and "אין לי גישה" in m, name
    ci.build(mod, bd, force=True)
    assert "get_weather" in ci.search("tools", "מזג אוויר")


def test_the_legend_of_capabilities_is_a_tool_with_mechanisms_automations_and_recent_stages(agent, monkeypatch, tmp_path):
    """Owner 24.11: the legend as a tool, updated with the development stages, with the mechanisms."""
    mod, _ = agent
    bd, ci = _typed(mod, monkeypatch, tmp_path)
    g = "120363431750792742@g.us"
    open(mod.GROUPS_FILE, "w", encoding="utf-8").write(json.dumps({g: {"name": "אוטומציה 4M-D", "automations": ["segment_d"]}}))
    monkeypatch.setattr(ci, "_git_recent", lambda repo, days=7, limit=25: [("24.11", "מקרא יכולות ככלי")] if repo == ci.ROOT else [])
    ci.build(mod, bd, force=True)
    assert "capabilities" in bd.BRIDGE_TOOLS
    heads = bd.tool_capabilities()
    assert all(h in heads for h in ("מנגנונים", "אוטומציות", "נוסף לאחרונה")), heads
    assert "get_weather" in bd.tool_capabilities("מזג אוויר")
    assert "segment_d" in bd.tool_capabilities("אוטומציה 4M-D")
    assert "draft_mirror_watch" in bd.tool_capabilities("מראה")
    assert "מקרא יכולות ככלי" in bd.tool_capabilities("מקרא")


def test_what_runs_now_layer_with_open_requests_in_their_group_branch(agent, monkeypatch, tmp_path):
    """Owner 23.11 (8.8 the tree; 8.9 a request without an answer sits in its group's branch)."""
    mod, _ = agent
    bd, ci = _typed(mod, monkeypatch, tmp_path)
    g = "120363431750792742@g.us"
    open(mod.GROUPS_FILE, "w", encoding="utf-8").write(json.dumps({g: {"name": "אוטומציה 4M-D"}}))
    monkeypatch.setattr(ci, "_open_asks", lambda: {g: [(485, "2026-11-23 21:20:00", "תוסיף מנהל לוגיסטי זה אני")]})
    monkeypatch.setattr(ci, "_plugin_settings", lambda plug: {"weather": {"enabled": True, "at": "05:55", "targets": [{"name": "מקטע D"}]},
                                                             "rooms": {"active": True, "poll_weekday": 2, "poll_time": "07:55"}})
    ci.build(mod, bd, force=True)
    now = ci.search("now", "מנהל לוגיסטי")
    assert "#485" in now and "אוטומציה 4M-D" in now
    assert "סקר רביעי 07:55" in ci.search("now", "רכז הלינה")
    assert "בקשות פתוחות של יקיר בקבוצה: 1" in ci.search("groups", "בקשות פתוחות")
    short = mod.bridge_map_text("groq", mod.PRIMARY)
    assert "מה רץ עכשיו" in short and short.index("• capabilities —") < short.index("• now —") < short.index("• personal —") < short.index("• groups —")


def test_our_rename_goes_into_groups_json_at_once(agent):
    """Owner 23.11 22:30: WhatsApp renamed at 21:35:18, groups.json (the AI's context) followed only at 21:36:09."""
    mod, _ = agent
    g = "120363431750792742@g.us"
    open(mod.GROUPS_FILE, "w", encoding="utf-8").write(json.dumps({g: {"name": "HW Groq YB אוטומציה 4M-D"}}))
    mod._groups_file_name(g, "HW OpenCode YB אוטומציה 4M-D")
    assert json.load(open(mod.GROUPS_FILE, encoding="utf-8"))[g]["name"] == "HW OpenCode YB אוטומציה 4M-D"


def test_groq_gets_the_ai_answers_compressed_and_the_owner_words_exact(agent, monkeypatch):
    """Owner 23.11 evening (a trial, Groq first): LLMLingua-2 compresses the AI's earlier answers; his own words stay exact."""
    mod, db = agent
    monkeypatch.setattr(mod, "providers", lambda: {"groq": {"lean": True, "compress": "llmlingua"}, "gemini": {}})
    long_answer = "התשובה הארוכה של הבינה " * 30
    rows = [("2026-11-23 20:00:00", 1, f"🤖 *שאלה:* מה המצב של הדוח היומי של המקטע?\n━━━━━━━ ✦ ━━━━━━━\n{long_answer}")]
    monkeypatch.setattr(mod, "split_exchange", lambda t: ("מה המצב של הדוח היומי של המקטע?", long_answer) if "שאלה" in t else None)

    class DB:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, *a):
            return type("C", (), {"fetchall": lambda self: rows})()
    monkeypatch.setattr(mod, "mdb", lambda: DB())
    calls = []
    monkeypatch.setattr(mod, "compress_text", lambda t, rate=0.5: calls.append(t) or "תשובה מכווצת")
    pack = mod.conversation_pack(mod.PRIMARY, name="groq")
    assert "תשובה מכווצת" in pack and long_answer.strip() not in pack and "מה המצב של הדוח היומי" in pack
    assert "מכווצות" in pack, "the AI is told where the full answers are"
    calls.clear()
    mod.conversation_pack(mod.PRIMARY, name="gemini")
    assert calls == [], "the trial is Groq only"


def test_compress_text_falls_back_to_the_original(agent, monkeypatch):
    mod, _ = agent
    monkeypatch.setattr(mod, "COMPRESS_PY", "Z:/none.exe")  # never start a real server from a test

    def boom(*a, **k):
        raise OSError("no server")
    monkeypatch.setattr(mod.urllib.request, "urlopen", boom)
    assert mod.compress_text("טקסט שנשאר כמו שהוא") == "טקסט שנשאר כמו שהוא"


def test_index_search_is_a_bridge_tool():
    import bridge_direct as bd
    assert "index_search" in bd.BRIDGE_TOOLS
    import context_index as ci
    assert bd.BRIDGE_TOOLS["index_search"][2]["properties"]["kind"]["enum"] == list(ci.KINDS) == ["tools", "code", "groups", "personal", "capabilities", "now"]


def test_capability_denial_gate_detects_and_requires_evidence(agent, monkeypatch, tmp_path):
    """M-007: soft gate detects capability denial and marks ok only with legend/toolbox evidence."""
    mod, _ = agent
    _typed(mod, monkeypatch, tmp_path)
    import context_index as ci
    assert ci.detect_capability_denial("אין לי גישה למזג אוויר")
    r = ci.capability_gate_report("אין לי גישה למזג אוויר")
    assert r["ok"] is False and r["denial"]
    ok = ci.capability_gate_report("אין לי גישה למזג אוויר, בדקתי במקרא: bridge_call get_weather")
    assert ok["ok"] is True and ok["checked"] is True
    assert ci.capability_gate_report("הנה התשובה")["ok"] is True


def test_coverage_report_flags_missing_refs_and_bad_toolbox_status(agent, monkeypatch, tmp_path):
    """M-008: coverage report catches obvious gaps in CAPS/MECHANISMS/toolbox/index."""
    mod, _ = agent
    _typed(mod, monkeypatch, tmp_path)
    import context_index as ci
    monkeypatch.setattr(ci, "ROOT", str(tmp_path))
    (tmp_path / "tools").mkdir(parents=True, exist_ok=True)
    (tmp_path / "agent" / "home" / "index").mkdir(parents=True, exist_ok=True)
    for k in ci.KINDS:
        (tmp_path / "agent" / "home" / "index" / f"{k}.md").write_text("# x\n", encoding="utf-8")
    (tmp_path / "tools" / "toolbox.json").write_text(json.dumps({"tools": [
        {"id": "ok", "status": "installed", "probe": ""},
        {"id": "bad", "status": "weird", "probe": ""},
        {"id": "missing", "status": "installed", "probe": "tools/nope.py"},
    ]}), encoding="utf-8")
    issues = ci.coverage_report()
    assert any("toolbox bad status: bad" in i for i in issues)
    assert any("toolbox installed probe missing: missing" in i for i in issues)
    assert not any("index missing" in i for i in issues)


def test_caps_rule_requires_toolbox_or_index_search_before_denial():
    """M-006: the rule text explicitly requires toolbox/index search before a negative capability answer."""
    import context_index as ci
    assert "toolbox.py search" in ci.CAPS_RULE
    assert "index_search" in ci.CAPS_RULE
    assert "כלי מוצע אינו יכולת קיימת" in ci.CAPS_RULE


def test_absolutize_makes_every_relative_path_full():
    """Owner 25.11.2026: no relative paths in any index or map."""
    import context_index as ci
    root = ci._fwd(ci.ROOT)
    out = ci.absolutize("ראה agent/home/FILES-INDEX.md, ב-tools/people.py וגם CHANGELOG.md; C:/x/tools/a.py נשאר")
    assert f"{root}/agent/home/FILES-INDEX.md" in out and f"{root}/tools/people.py" in out and f"{root}/CHANGELOG.md" in out
    assert "C:/x/tools/a.py" in out and f"{root}/tools/a.py" not in out
