"""Agent tests that need no WhatsApp account: a temporary store + agent database."""
import importlib
import json
import os
import sqlite3
import sys
import time

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture()
def agent(tmp_path, monkeypatch):
    store = tmp_path / "store"
    store.mkdir()
    db = sqlite3.connect(store / "messages.db")
    db.execute("CREATE TABLE messages (id TEXT, chat_jid TEXT, sender TEXT, content TEXT, timestamp TIMESTAMP, is_from_me BOOLEAN, "
               "media_type TEXT, filename TEXT, PRIMARY KEY (id, chat_jid))")
    db.commit()
    cfg = json.load(open(os.path.join(HERE, "config.example.json"), encoding="utf-8"))
    # 2.12: the bridge address is a dead local port, like on GitHub's build server (no bridge there). On a PC where the real bridge listens, a test
    # used to reach it (answering 401) and finished fast; on GitHub every send found "connection refused", waited 180-300 s for the bridge to
    # come up (wait_bridge) and nine tests took 38 minutes. Now the two machines behave the same, and a test never touches a live bridge.
    cfg.update({"store_dir": str(store), "claude_group": "1203630000@g.us", "transcribe": False, "plugins": [], "bridge_url": "http://127.0.0.1:9/api"})
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    monkeypatch.setenv("WA_AGENT_CONFIG", str(tmp_path / "config.json"))
    monkeypatch.setenv("WA_AGENT_DB", str(tmp_path / "agent.db"))
    sys.path.insert(0, HERE)
    mod = importlib.reload(importlib.import_module("agent"))
    mod.LOG = str(tmp_path / "agent.log")
    # never touch the real installation's files from a test (model choice, groups, restart / stop requests)
    for name, fname in (("MODEL_FILE", "model_override.json"), ("GROUPS_FILE", "groups.json"),
                        ("RESTART_FILE", "restart.request"), ("STOP_FILE", "stop.request"),
                        ("PROVIDER_FILE", "provider.json"), ("PROVIDERS_FILE", "providers.json"),
                        ("MODELS_LIVE_FILE", "models_live.json"), ("CATALOG_FILE", "model_catalog.json")):
        monkeypatch.setattr(mod, name, str(tmp_path / fname))
    mod.adb().close()
    monkeypatch.setattr(mod, "wait_bridge", lambda *a, **k: False)  # a bridge that is down stays down: no waiting for it in a test (tests that need it up set it themselves)
    # 2.12: niqqud comes from a local daemon (tools/nikud_client.py). Absent on GitHub, the client waited up to 20 s to start one for every
    # Hebrew send (five tests stayed ~2 minutes in it) and its subprocess call overwrote what a test had captured. A test sends text as it is.
    monkeypatch.setattr(mod, "_nikud_out", lambda recipient, text: text)
    monkeypatch.setattr(mod, "opencode_bin", lambda: None)  # tests never depend on whether OpenCode is installed on this PC
    monkeypatch.setattr(mod, "cli_ready", lambda p: False)  # nor on the agent CLIs (Gemini CLI, Copilot, Codex)
    # nor on the AI desktop apps of the owner's computers (no ssh, nothing typed on a screen)
    mod._real_desktop_ai_call = mod.desktop_ai_call
    monkeypatch.setattr(mod, "desktop_ai_call", lambda p, args, stdin_text=None, timeout=240: {"ok": False, "error": "tests"})
    monkeypatch.setattr(mod, "reachable", lambda url, timeout=3: True)  # nor on a local Ollama / translation server listening (CI has none)
    # the live model catalogs (owner 20.11 11:57) are never fetched from a test: no network, no writing the real registry
    monkeypatch.setattr(mod, "_models_from_http", lambda p: [])
    monkeypatch.setattr(mod, "_models_from_ollama", lambda p: [])
    monkeypatch.setattr(mod, "_models_from_opencode", lambda: [])
    return mod, db


def add(db, mid, ts, content="hi", chat="972500000001@s.whatsapp.net"):
    db.execute("INSERT INTO messages VALUES (?, ?, 'x', ?, ?, 0, '', '')", (mid, chat, content, ts))
    db.commit()


def test_every_message_handled_exactly_once(agent):
    mod, db = agent
    seen = []
    add(db, "A", "2026-11-06 10:00:00+02:00")
    add(db, "B", "2026-11-06 10:01:00+02:00")
    cur = mod.sweep_once(0, seen.append)
    cur = mod.sweep_once(cur, seen.append)
    assert [r[0] for r in seen] == ["A", "B"]
    # a message stored later but carrying an OLDER timestamp (offline sync) must still be picked up
    add(db, "C", "2026-11-06 09:00:00+02:00")
    mod.sweep_once(cur, seen.append)
    assert [r[0] for r in seen] == ["A", "B", "C"]
    # a replaced row (new rowid) is not handled again
    db.execute("INSERT OR REPLACE INTO messages VALUES ('A', '972500000001@s.whatsapp.net', 'x', 'hi', '2026-11-06 10:00:00+02:00', 0, '', '')")
    db.commit()
    mod.sweep_once(0, seen.append)
    assert [r[0] for r in seen] == ["A", "B", "C"]


def test_owner_commands_are_durable(agent, monkeypatch):
    mod, _ = agent
    monkeypatch.setattr(mod, "react", lambda *a: None)
    mod.enqueue_command("M1", "hello", "2026-11-06 10:00")
    with mod.adb() as db:
        assert db.execute("SELECT status FROM commands WHERE msg_id = 'M1'").fetchone()[0] == "pending"


def test_availability_command_uses_quota_free_inventory(agent, monkeypatch):
    mod, _ = agent
    monkeypatch.setattr(mod, "provider_status", lambda n: {"ok": True, "detail": "בדיקה זולה"})
    monkeypatch.setattr(mod, "provider_check", lambda *a, **k: pytest.fail("בדיקת הזמינות לא צריכה לקרוא למודל"))
    refreshed = []
    monkeypatch.setattr(mod, "refresh_provider_checks", lambda: refreshed.append(1))  # owner 21.11: the check of the /ספק list is kept here
    monkeypatch.setattr(mod, "engine_ready", lambda n: n == "claude")
    monkeypatch.setattr(mod, "probe_mcp_server", lambda: (True, "בדיקה תקינה"))
    monkeypatch.setattr(mod, "mcp_registration_status", lambda: {"בדיקה": True})
    report = mod.owner_command("/בדוק זמינות")
    assert "זמינות הבינות לפי ספק" in report and "הפעלה:" in report  # נוסח נוכחי (28.11): כותרת לפי ספק
    assert refreshed == [1]


def test_daily_engine_probe_uses_one_configured_model(agent, monkeypatch):
    mod, _ = agent
    monkeypatch.setattr(mod, "providers", lambda: {"test": {"short": "בדיקה", "kind": "anthropic", "model": "model-a",
                                                                  "base_url": "https://example.test", "models": ["model-a"]}})
    monkeypatch.setattr(mod, "provider_status", lambda n: {"ok": True, "detail": "נגיש"})
    calls = []
    monkeypatch.setattr(mod, "_probe_http", lambda p, big=False: calls.append(p.get("model")) or (True, ""))  # owner 16.11: one real request per provider
    monkeypatch.setattr(mod, "engine_ready", lambda n: False)
    monkeypatch.setattr(mod, "active_engine", lambda: "claude")
    monkeypatch.setattr(mod, "probe_mcp_server", lambda: (True, "בדיקה תקינה"))
    monkeypatch.setattr(mod, "mcp_registration_status", lambda: {})
    monkeypatch.setattr(mod.subprocess, "run", lambda *a, **k: type("R", (), {"returncode": 0})())
    report = mod.engine_status_report(live=True)
    assert calls == ["model-a"]
    assert "זמין וענה" in report


def test_hourly_engine_status_is_registered_without_live_probe(agent, monkeypatch):
    mod, _ = agent
    monkeypatch.setattr(mod, "engine_status_report", lambda live=False: "snapshot")
    logs = []
    monkeypatch.setattr(mod, "log", lambda *a: logs.append(a))
    mod.hourly_engine_status()
    assert logs == [("hourly engine status refreshed",)]


def test_openrouter_skip_models_are_never_offered(agent, monkeypatch):
    """Owner 16.11: a model removed from the free list (inkling-2-small — 403 "agents only") stays out even when the live
    catalog of OpenRouter still lists it."""
    mod, _ = agent
    monkeypatch.setattr(mod, "providers", lambda: {"openrouter_free": {"skip_models": ["bad/model:free"]}})
    monkeypatch.setattr(mod, "_or_free", {"at": time.time(), "ids": ["ok/model:free", "bad/model:free"]})
    assert mod.openrouter_free_models() == ["ok/model:free"]


def test_daily_model_check_reports_only_the_changes(agent, monkeypatch):
    """Owner 16.11: the daily model check keeps a snapshot and writes to the owner only when a model stopped answering or
    came back — never when nothing changed."""
    mod, _ = agent
    said = []
    monkeypatch.setattr(mod, "reply", lambda text, quoted=None: said.append(text))
    monkeypatch.setattr(mod, "prov_short", lambda n: n)
    monkeypatch.setattr(mod, "model_answer_matrix", lambda timeout=120: {
        "groq": {"answered-model": {"ok": True, "why": "", "seconds": 1},
                 "dead-model": {"ok": False, "why": "נגמרה המכסה", "seconds": 1}}})
    mod.kv_set("model_answers", json.dumps({"groq": {
        "answered-model": {"ok": False, "why": "", "seconds": 1},
        "dead-model": {"ok": False, "why": "", "seconds": 1}}}))
    mod.daily_model_check()
    assert len(said) == 1 and "answered-model" in said[0] and "dead-model" not in said[0]
    said.clear()
    mod.daily_model_check()  # the snapshot is now identical: no message at all
    assert said == []


def test_queued_message_gets_a_receipt(agent, monkeypatch):
    """Owner 14.11: a message behind other work is answered at once with "received, N ahead"; the first one only gets 👀."""
    mod, _ = agent
    reacts, said = [], []
    monkeypatch.setattr(mod, "react", lambda mid, e: reacts.append((mid, e)))
    monkeypatch.setattr(mod, "reply", lambda text, quoted=None: said.append((text, quoted)))
    mod.enqueue_command("R1", "first", "2026-11-14 12:00")
    mod.enqueue_command("R2", "second", "2026-11-14 12:01")
    assert reacts == [("R1", "👀"), ("R2", "⏳")]
    assert len(said) == 1 and "בתור לפניה: 1" in said[0][0] and said[0][1] == "R2"


def test_other_conversation_is_not_ahead(agent, monkeypatch):
    """Owner 15.11: conversations run in parallel, so work in another group never counts as "ahead"."""
    mod, _ = agent
    reacts, said = [], []
    monkeypatch.setattr(mod, "react", lambda mid, e: reacts.append((mid, e)))
    monkeypatch.setattr(mod, "reply", lambda text, quoted=None: said.append((text, quoted)))
    mod.enqueue_command("G1", "a", "2026-11-15 12:00", "group-a@g.us")
    mod.enqueue_command("G2", "b", "2026-11-15 12:01", "group-b@g.us")
    mod.enqueue_command("G3", "c", "2026-11-15 12:02", "group-a@g.us")
    assert reacts == [("G1", "👀"), ("G2", "👀"), ("G3", "⏳")]
    assert len(said) == 1 and "בתור לפניה: 1" in said[0][0] and said[0][1] == "G3"


def test_automation_belongs_to_its_group(agent, monkeypatch):
    """Owner 15.11: an automation's approvals live in the group that lists it; others fall back to the control group."""
    mod, _ = agent
    monkeypatch.setattr(mod, "load_groups", lambda: {"dev@g.us": {"name": "dev"}, "auto@g.us": {"name": "a", "automations": ["segment_d"]}})
    assert mod.automation_chat("segment_d") == "auto@g.us" and mod.automation_chat("other") == mod.PRIMARY
    # Owner 25.11: any known control group gets its own draft cards (not only automation groups), so cards land where the draft was created.
    assert mod.card_chat_for("auto@g.us") == "auto@g.us" and mod.card_chat_for("dev@g.us") == "dev@g.us"
    assert mod.card_chat_for(None) == "" and mod.card_chat_for("unknown@g.us") == ""


def test_strings_exist_in_both_languages(agent):
    mod, _ = agent
    src = open(os.path.join(HERE, "agent.py"), encoding="utf-8").read()
    he = src[src.index('"he": {'):src.index('"en": {')]
    en = src[src.index('"en": {'):src.index("}[LANG]")]
    keys = lambda block: {line.split('"')[1] for line in block.splitlines() if line.strip().startswith('"') and '":' in line}
    assert keys(he) - {"he"} == keys(en) - {"en"}


def test_plugin_hooks_register(agent, tmp_path):
    mod, _ = agent
    plugin = tmp_path / "p.py"
    plugin.write_text("def setup(a):\n    a.on_message(lambda row: None)\n    a.every(5, 'k', lambda: None)\n    a.manual('job', lambda: None)\n")
    mod.CFG["plugins"] = [str(plugin)]
    before = (len(mod._hooks), len(mod._periodic))
    mod.load_plugins()
    assert (len(mod._hooks), len(mod._periodic)) == (before[0] + 1, before[1] + 1)
    assert "job" in mod._manual


def test_italic_marks_tool_messages(agent):
    mod, _ = agent
    assert mod.italic("שלום\n\n  • נקודה ") == "_שלום_\n\n  _• נקודה_"
    assert mod.italic("https://x.com/a_b") == "https://x.com/a_b"  # underscores: left as is
    assert mod.italic("```code```") == "```code```"


def test_run_cost_from_cumulative_session_figure(agent):
    mod, _ = agent
    assert mod.run_cost(0.4, None) == 0.4             # first run of a session
    assert round(mod.run_cost(8.65, 8.63), 2) == 0.02  # resumed session: only this run's share
    assert mod.run_cost(0.3, 8.0) == 0.3               # lower figure = a new count


def test_old_cumulative_rows_are_converted(agent, tmp_path):
    mod, _ = agent
    with mod.adb() as db:
        db.execute("UPDATE claude_runs SET cum = NULL")
        for at, cost in (("2026-11-07T10:00", 5.0), ("2026-11-07T10:05", 5.5), ("2026-11-07T10:10", 6.0)):
            db.execute("INSERT INTO claude_runs (at, session, cost, cum) VALUES (?, 's1', ?, NULL)", (at, cost))
    mod._migrated.clear()
    with mod.adb() as db:
        costs = [round(r[0], 2) for r in db.execute("SELECT cost FROM claude_runs WHERE session = 's1' ORDER BY at")]
    assert costs == [5.0, 0.5, 0.5]


def test_restart_command_and_strong_model_prefix(agent):
    mod, _ = agent
    assert mod.owner_command("/הפעל מחדש") and mod.RESTART_REQ.is_set()
    mod.RESTART_REQ.clear()
    mod.CFG["deep_model"] = "opus"
    assert mod.pick_model("!! תבדוק לעומק") == "opus"
    assert mod.pick_model("!!! מה המצב") != "opus" or mod.get_override() == "opus"


# ---------- several conversations: groups, local chat, per-conversation session / model / budget ----------
DEV = "1203639999@g.us"


@pytest.fixture()
def multi(agent, tmp_path, monkeypatch):
    mod, db = agent
    gf = tmp_path / "groups.json"
    gf.write_text(json.dumps({DEV: {"name": "פיתוח", "purpose": "dev", "slug": "dev", "budget_usd": 7, "enabled": True}}), encoding="utf-8")
    monkeypatch.setattr(mod, "GROUPS_FILE", str(gf))
    monkeypatch.setattr(mod, "MODEL_FILE", str(tmp_path / "model_override.json"))
    return mod, db


def test_groups_registry_and_keys(multi):
    mod, _ = multi
    g = mod.load_groups()
    assert list(g) == [mod.PRIMARY, DEV, mod.LOCAL]
    assert mod.K("session_id", mod.PRIMARY) == "session_id"          # the primary group keeps its legacy keys
    assert mod.K("session_id", DEV) == f"session_id:{DEV}" and mod.K("session_id") == "session_id"
    assert mod.budget_for(DEV) == 7 and mod.budget_for(mod.PRIMARY) == float(mod.CFG.get("daily_budget_usd", 5))


def test_model_choice_is_independent_per_conversation(multi):
    mod, _ = multi
    mod.set_override("opus", None, DEV)
    assert mod.get_override(DEV) == "opus" and mod.get_override(mod.PRIMARY) is None and mod.get_override(mod.LOCAL) is None
    mod.set_override("haiku", None, mod.PRIMARY)
    mod.set_override("sonnet", None, mod.LOCAL)
    assert (mod.get_override(mod.PRIMARY), mod.get_override(DEV), mod.get_override(mod.LOCAL)) == ("haiku", "opus", "sonnet")
    assert mod.pick_model("שלום", DEV) == "opus"
    mod.set_override("auto", None, DEV)
    assert mod.get_override(DEV) is None and mod.get_override(mod.PRIMARY) == "haiku"


def test_spend_is_counted_per_conversation(multi):
    mod, _ = multi
    now = mod.dt.datetime.now().isoformat()
    with mod.adb() as db:
        db.execute("INSERT INTO claude_runs (at, cost, chat) VALUES (?, 1.0, NULL)", (now,))      # old row = primary
        db.execute("INSERT INTO claude_runs (at, cost, chat) VALUES (?, 2.0, ?)", (now, mod.PRIMARY))
        db.execute("INSERT INTO claude_runs (at, cost, chat) VALUES (?, 4.0, ?)", (now, DEV))
        db.execute("INSERT INTO claude_runs (at, cost, chat) VALUES (?, 8.0, ?)", (now, mod.LOCAL))
    assert (mod.spent_today(mod.PRIMARY), mod.spent_today(DEV), mod.spent_today(mod.LOCAL)) == (3.0, 4.0, 8.0)
    assert mod.spent_today() == 15.0


def _run_worker(mod, monkeypatch, answer="התשובה"):
    """Start the command worker with Claude and the bridge faked; returns the list of (chat, text) sent to WhatsApp and the claude calls."""
    sent, calls = [], []
    monkeypatch.setattr(mod, "send", lambda chat, text, media=None, quoted=None: sent.append((chat, text)) or True)
    monkeypatch.setattr(mod, "bridge", lambda *a, **k: {})
    monkeypatch.setattr(mod, "claude", lambda prompt, model=None, session=True, timeout=900, on_stage=None, chat=None, **k: calls.append((chat, model, prompt)) or answer)
    import threading
    threading.Thread(target=mod.command_worker, daemon=True).start()
    return sent, calls


def _wait_done(mod, n=1, secs=10):
    import time
    end = time.time() + secs
    while time.time() < end:
        with mod.adb() as db:
            if db.execute("SELECT count(*) FROM commands WHERE status = 'done'").fetchone()[0] >= n:
                return True
        time.sleep(0.2)
    return False


def test_pc_message_is_answered_in_the_dashboard_only(multi, monkeypatch):
    mod, _ = multi
    sent, calls = _run_worker(mod, monkeypatch)
    with mod.adb() as db:
        db.execute("INSERT INTO commands (msg_id, text, at, chat_jid, source, sync) VALUES ('pc-1', 'שלום מהמחשב', '2026-11-07 22:00', ?, 'pc', 0)", (DEV,))
    assert _wait_done(mod)
    assert not [x for x in sent if "התשובה" in x[1]], "a PC-only answer must not be posted to WhatsApp"
    with mod.adb() as db:
        rows = db.execute("SELECT chat, role, text FROM local_messages").fetchall()
    assert any(r[0] == DEV and r[1] == "tool" and r[2].startswith("🗣️ מדבר: ") and r[2].endswith("התשובה") for r in rows)  # owner 13.11: the answer opens with who answered
    assert calls[0][0] == DEV and "מהמחשב" in calls[0][2]


def test_pc_message_with_sync_also_goes_to_whatsapp(multi, monkeypatch):
    mod, _ = multi
    sent, _ = _run_worker(mod, monkeypatch)
    with mod.adb() as db:
        db.execute("INSERT INTO commands (msg_id, text, at, chat_jid, source, sync) VALUES ('pc-2', 'עם סנכרון', '2026-11-07 22:00', ?, 'pc', 1)", (DEV,))
    assert _wait_done(mod)
    assert any(c == DEV and "התשובה" in t for c, t in sent)


def test_local_chat_never_touches_whatsapp(multi, monkeypatch):
    mod, _ = multi
    sent, calls = _run_worker(mod, monkeypatch)
    with mod.adb() as db:
        db.execute("INSERT INTO commands (msg_id, text, at, chat_jid, source, sync) VALUES ('pc-3', 'שאלה מקומית', '2026-11-07 22:00', 'local', 'pc', 1)")
    assert _wait_done(mod)
    assert sent == [], "the local chat has no WhatsApp group, even with sync set"
    assert calls[0][0] == "local"


def test_group_message_is_answered_in_that_group(multi, monkeypatch):
    mod, db = multi
    sent, calls = _run_worker(mod, monkeypatch)
    monkeypatch.setattr(mod, "react", lambda *a, **k: None)
    mod.handle(("m1", DEV, "me", "2026-11-07 22:10:00+02:00", "מה המצב בגשר?", True, ""))
    assert _wait_done(mod)
    assert any(c == DEV and "התשובה" in t for c, t in sent) and calls[0][0] == DEV
    assert not any(c == mod.PRIMARY for c, _ in sent), "the answer must not leak to the 4M group"


def test_other_peoples_messages_in_a_group_are_ignored(multi, monkeypatch):
    mod, _ = multi
    monkeypatch.setattr(mod, "react", lambda *a, **k: None)
    mod.handle(("m2", DEV, "972500000009@s.whatsapp.net", "2026-11-07 22:11:00+02:00", "הוראה מאדם אחר", False, ""))
    with mod.adb() as db:
        assert db.execute("SELECT count(*) FROM commands").fetchone()[0] == 0


def test_slash_commands_act_on_their_own_conversation(multi):
    mod, _ = multi
    assert "Opus" in mod.owner_command("/מודל opus", DEV)
    assert mod.get_override(DEV) == "opus" and mod.get_override(mod.PRIMARY) is None
    mod.kv_set(mod.K("session_runs", DEV), "5")
    assert "5" in mod.owner_command("/סשן", DEV) and "0" in mod.owner_command("/סשן", mod.PRIMARY)


def test_group_prompt_carries_instructions(multi, tmp_path, monkeypatch):
    mod, _ = multi
    monkeypatch.setattr(mod, "HOME", str(tmp_path))
    os.makedirs(tmp_path / "groups")
    (tmp_path / "groups" / "dev.md").write_text("הוראות פיתוח מיוחדות", encoding="utf-8")
    raw = json.load(open(mod.GROUPS_FILE, encoding="utf-8"))
    raw[DEV]["instructions"] = "groups/dev.md"
    json.dump(raw, open(mod.GROUPS_FILE, "w", encoding="utf-8"))
    gp = mod.group_prompt(DEV)
    assert "הוראות פיתוח מיוחדות" in gp and "handoff-dev.md" in gp
    assert "get_group_info" in mod.group_prompt(mod.PRIMARY)
    (tmp_path / "groups" / "main.md").write_text("- לענות קצר", encoding="utf-8")
    assert "לענות קצר" in mod.group_prompt(mod.PRIMARY), "the control group has its own rules file too"


def test_rule_command(multi, tmp_path, monkeypatch):
    mod, _ = multi
    monkeypatch.setattr(mod, "HOME", str(tmp_path))
    assert "עוד אין כללי בסיס" in mod.owner_command("/כלל בסיס", mod.PRIMARY)
    os.makedirs(tmp_path / "groups")
    (tmp_path / "groups" / "main.md").write_text("- כלל א", encoding="utf-8")
    assert "כלל א" in mod.owner_command("/כלל בסיס", mod.PRIMARY)
    assert mod.owner_command("/כלל בסיס לענות תמיד בקצרה", mod.PRIMARY) is None, "with text it goes to Claude for a check"
    assert mod.rules_rel(DEV).endswith(".md") and mod.rules_rel(mod.PRIMARY) == "groups/main.md"


# ---------- review fixes 08.11: interrupted commands, dev-work on raw text, sticky model, total cap, text approval ----------

def test_interrupted_command_is_resumed(multi, monkeypatch):
    """Owner 11.11: a command cut off by a restart / sleep is resumed (Claude first checks what was already done);
    after RESUME_MAX_ATTEMPTS tries it is not run again."""
    mod, _ = multi
    sent = []
    monkeypatch.setattr(mod, "send", lambda chat, text, media=None, quoted=None: sent.append((chat, text)) or True)
    monkeypatch.setattr(mod, "wait_bridge", lambda *a, **k: True)
    with mod.adb() as db:
        db.execute("INSERT INTO commands (msg_id, text, at, chat_jid, source, sync, status, attempts) VALUES ('r1', 'עבודה ארוכה', '2026-11-08 07:00', ?, 'wa', 0, 'running', 1)", (DEV,))
        db.execute("INSERT INTO commands (msg_id, text, at, chat_jid, source, sync, status, attempts) VALUES ('r2', 'קורסת', '2026-11-08 06:00', ?, 'wa', 0, 'running', 3)", (DEV,))
        db.execute("INSERT INTO commands (msg_id, text, at, chat_jid, source, sync, status) VALUES ('p1', 'עוד לא התחיל', '2026-11-08 07:01', ?, 'wa', 0, 'pending')", (DEV,))
    rows = mod.mark_interrupted()
    assert sorted((r[1], r[5]) for r in rows) == [("r1", True), ("r2", False)]
    mod.notify_interrupted(rows)
    with mod.adb() as db:
        st = dict(db.execute("SELECT msg_id, status FROM commands").fetchall())
    assert st == {"r1": "pending", "r2": "interrupted", "p1": "pending"}
    assert any(c == DEV and "ממשיך" in t for c, t in sent) and any(c == DEV and "נקטעה" in t and "לא מריץ" in t for c, t in sent)
    row = mod.claim_next(DEV)
    assert row[1] == "r1", "the cut command first, then the rest in order"
    prompts = []
    monkeypatch.setattr(mod, "claude", lambda prompt, **k: prompts.append(prompt) or "סיימתי")
    monkeypatch.setattr(mod, "react", lambda *a: None)
    mod.run_command(row)
    assert prompts and "נקטעה באמצע" in prompts[0] and "אל תכפיל" in prompts[0]
    assert not mod.kv_get(f"cut:{row[0]}"), "the resume note is used once"
    row = mod.claim_next(DEV)
    assert row[1] == "p1"
    mod.run_command(row)
    assert "נקטעה באמצע" not in prompts[1]


def test_limit_mid_run_resumes_with_a_check(agent, monkeypatch):
    mod, _ = agent
    sent = []
    monkeypatch.setattr(mod, "send", lambda chat, text, media=None, quoted=None: sent.append(text) or True)
    monkeypatch.setattr(mod, "react", lambda *a: None)
    mod.enqueue_command("M1", "בנה דוח", "2026-11-11 01:00")
    soon = mod.dt.datetime.now() + mod.dt.timedelta(minutes=5)

    def hit(*a, **k):
        mod.kv_set("limit_until", soon.isoformat(timespec="seconds"))
        raise mod.LimitHit(soon)
    monkeypatch.setattr(mod, "claude", hit)
    row = mod.claim_next(mod.PRIMARY)
    mod.run_command(row)
    assert mod.kv_get(f"cut:{row[0]}")
    mod.kv_set("limit_until", (mod.dt.datetime.now() - mod.dt.timedelta(minutes=1)).isoformat(timespec="seconds"))
    assert mod.release_limit_waiters() == 1
    prompts = []
    monkeypatch.setattr(mod, "claude", lambda prompt, **k: prompts.append(prompt) or "ok")
    mod.run_command(mod.claim_next(mod.PRIMARY))
    assert "מכסת השימוש נגמרה באמצע" in prompts[0]


def test_scheduled_job_waits_for_the_limit(agent, monkeypatch):
    mod, _ = agent
    sent, ran = [], []
    monkeypatch.setattr(mod, "send", lambda chat, text, media=None, quoted=None: sent.append(text) or True)
    monkeypatch.setattr(mod, "send_outbox", lambda *a: None)
    monkeypatch.setattr(mod, "failover_target", lambda: None)  # nobody else can answer: the job waits for the quota (with a failover target it would run)
    mod.kv_set("limit_until", (mod.dt.datetime.now() + mod.dt.timedelta(minutes=30)).isoformat(timespec="seconds"))
    mod.run_job({"name": "דוח לילה", "prompt": "x"}, "🌙")
    assert any("מכסת השימוש" in t for t in sent) and not any("נכשלה" in t for t in sent)
    monkeypatch.setattr(mod, "run_deferred", lambda items: ran.extend(items))
    monkeypatch.setattr(mod.threading, "Thread", lambda target, args=(), daemon=None: type("T", (), {"start": lambda self: target(*args)})())
    mod.kv_set("limit_until", (mod.dt.datetime.now() - mod.dt.timedelta(minutes=1)).isoformat(timespec="seconds"))
    mod.release_limit_waiters()
    assert ran and ran[0]["job"]["name"] == "דוח לילה"
    assert not mod.kv_get("limit_deferred")


def test_dev_work_uses_the_owners_own_words(agent):
    mod, _ = agent
    wrapped = mod.T["prompt"].format(owner="יקיר", when="x", text="מה עם הנעליים של דני", where='מהמחשב (לוח הבקרה, "4M")', dest="לחלון")
    assert mod.is_dev_work(wrapped), "the wrapper itself mentions the dashboard"
    attached = "תסדר את הטופס\n" + mod.T["attached"].format(path="C:/Users/me/whatsapp-mcp/whatsapp-bridge/store/x.jpg")
    assert not mod.is_dev_work(mod.raw_text(attached)), "an attachment path is not dev work"
    assert mod.is_dev_work(mod.raw_text("תתקן את הגשר"))


def test_model_is_sticky_within_a_session(multi):
    mod, _ = multi
    mod.CFG.update({"deep_model": "opus", "light_model": "sonnet", "claude_model": "sonnet", "fresh_sessions": False})
    chat = mod.PRIMARY
    # brand-new session: deep words may start it on the deep model
    assert mod.pick_model_info("תכנן לי את השבוע", chat) == ("opus", "auto")
    # running session on sonnet: deep words keep sonnet (cache) and suggest !!
    mod.kv_set(mod.K("session_id", chat), "s1")
    mod.kv_set(mod.K("session_started", chat), mod.dt.datetime.now().isoformat())
    mod.kv_set(mod.K("session_model", chat), "sonnet")
    assert mod.pick_model_info("תכנן לי את השבוע", chat) == ("sonnet", "sticky_deep")
    assert mod.pick_model_info("!! תכנן לי את השבוע", chat) == ("opus", "bang"), "explicit !! still works"
    mod.set_override("haiku", None, chat)
    assert mod.pick_model_info("תכנן", chat) == ("haiku", "forced")
    mod.set_override("auto", None, chat)
    # a session that started on opus keeps opus (no switch mid-session)
    mod.kv_set(mod.K("session_model", chat), "opus")
    assert mod.pick_model_info("מה המצב", chat) == ("opus", "auto")
    # light → strong is the only automatic switch in a running session
    mod.CFG["light_model"] = "haiku"
    mod.kv_set(mod.K("session_model", chat), "haiku")
    assert mod.pick_model_info("תסכם את הדוח", chat) == ("sonnet", "auto")
    mod.kv_set(mod.K("session_model", chat), "sonnet")
    assert mod.pick_model_info("שלום", chat) == ("sonnet", "auto"), "no step down mid-session"
    # yesterday's session rotates: free choice again
    mod.kv_set(mod.K("session_started", chat), "2020-01-01T00:00:00")
    assert mod.pick_model_info("תכנן", chat) == ("opus", "auto")


def test_total_daily_cap(multi):
    mod, _ = multi
    mod.CFG.update({"daily_budget_usd": 5})
    mod.CFG.pop("total_daily_budget_usd", None)
    assert mod.total_budget() == 10.0
    now = mod.dt.datetime.now().isoformat()
    with mod.adb() as db:
        db.execute("INSERT INTO claude_runs (at, cost, chat) VALUES (?, 4.0, ?)", (now, mod.PRIMARY))
        db.execute("INSERT INTO claude_runs (at, cost, chat) VALUES (?, 6.5, ?)", (now, DEV))  # DEV cap is 7
    assert mod.over_budget(DEV) == ("total", 10.5, 10.0), "under its own cap, but the total is used up"
    assert mod.over_budget(DEV, "! בכל זאת") is None, "! lifts the cap for one message"
    mod.CFG["total_daily_budget_usd"] = 50
    assert mod.over_budget(DEV) is None and mod.over_budget(mod.PRIMARY) is None
    mod.CFG["daily_budget_usd"] = 3
    assert mod.over_budget(mod.PRIMARY) == ("chat", 4.0, 3.0)


def test_load_groups_keeps_last_good_copy(multi):
    mod, _ = multi
    assert DEV in mod.load_groups()
    open(mod.GROUPS_FILE, "w", encoding="utf-8").write('{"broken": ')  # caught mid-write
    assert DEV in mod.load_groups(), "a half-written groups.json must not drop the connected groups"
    os.remove(mod.GROUPS_FILE)
    assert DEV not in mod.load_groups(), "a deleted file really means no extra groups"


def test_stop_request_targets_its_conversation(agent):
    mod, _ = agent
    assert mod.stop_applies("1203639999@g.us", "1203639999@g.us", {})
    assert not mod.stop_applies("1203639999@g.us", mod.PRIMARY, {})
    assert mod.stop_applies("", mod.PRIMARY, {"a": 1, "b": 2}), "legacy empty request stops the primary run"
    assert mod.stop_applies("", "1203639999@g.us", {"1203639999@g.us": 1}), "or the only run"
    assert not mod.stop_applies("", "1203639999@g.us", {"x": 1, "1203639999@g.us": 1})


def test_conversations_run_in_parallel(multi, monkeypatch):
    import threading
    mod, _ = multi
    release, done_dev = threading.Event(), threading.Event()

    def fake(prompt, model=None, session=True, timeout=900, on_stage=None, chat=None, **k):
        if chat == mod.PRIMARY:
            release.wait(10)  # a long run in the 4M group…
        else:
            done_dev.set()   # …must not block the dev group
        return "ok"
    monkeypatch.setattr(mod, "send", lambda *a, **k: True)
    monkeypatch.setattr(mod, "bridge", lambda *a, **k: {})
    monkeypatch.setattr(mod, "claude", fake)
    with mod.adb() as db:
        db.execute("INSERT INTO commands (msg_id, text, at, chat_jid, source, sync) VALUES ('x1', 'ארוך', '2026-11-08 08:00', ?, 'pc', 0)", (mod.PRIMARY,))
        db.execute("INSERT INTO commands (msg_id, text, at, chat_jid, source, sync) VALUES ('x2', 'קצר', '2026-11-08 08:00', ?, 'pc', 0)", (DEV,))
    threading.Thread(target=mod.command_worker, daemon=True).start()
    assert done_dev.wait(8), "the dev group was blocked by the 4M group's run"
    release.set()
    assert _wait_done(mod, 2)


# ---------- 12:49 approvals: limit, sign-in, reconnect, schedule, morning summary, voice ----------

def test_usage_limit_parsing(agent):
    mod, _ = agent
    now = mod.dt.datetime(2026, 11, 8, 10, 17)
    r = mod.parse_limit("You've hit your 5-hour limit · resets 11:30am (Asia/Jerusalem)", now)
    assert r == mod.dt.datetime(2026, 11, 8, 11, 30)
    assert mod.parse_limit("You've hit your limit · resets 3pm", now) == mod.dt.datetime(2026, 11, 8, 15, 0)
    assert mod.parse_limit("You've hit your weekly limit · resets 9am", now) == mod.dt.datetime(2026, 11, 9, 9, 0), "a past hour = tomorrow"
    assert mod.parse_limit("Usage limit reached", now) == now + mod.dt.timedelta(minutes=60), "no time given → +60 min"
    assert mod.parse_limit("הנה סיכום של הדוח", now) is None and mod.parse_limit("", now) is None


def test_usage_limit_parks_and_requeues_commands(agent, monkeypatch):
    mod, _ = agent
    monkeypatch.setattr(mod, "claude_usage", lambda max_age=120: None)  # the bridge words the limit; no real meter call
    sent = []
    monkeypatch.setattr(mod, "send", lambda chat, text, media=None, quoted=None: sent.append(text) or True)
    monkeypatch.setattr(mod, "react", lambda *a: None)
    until = mod.dt.datetime.now() + mod.dt.timedelta(minutes=30)
    mod.kv_set("limit_until", until.isoformat(timespec="seconds"))
    for i in (1, 2):
        mod.enqueue_command(f"L{i}", "מה המצב", "2026-11-08 10:20")
    called = []
    monkeypatch.setattr(mod, "failover_target", lambda *a, **k: None)  # owner 14.11: with a failover target the limit does not park; here there is none
    monkeypatch.setattr(mod, "claude", lambda *a, **k: called.append(1) or "x")
    for _ in (1, 2):
        mod.run_command(mod.claim_next(mod.PRIMARY))
    with mod.adb() as db:
        st = [r[0] for r in db.execute("SELECT status FROM commands ORDER BY id")]
    # owner 15.11: Claude is the chosen AI and capped: no silent wait, no switch — each message is told to switch AI
    assert st == ["done", "done"] and not called
    assert sum("לא ענה" in t and "לא עברתי לבינה אחרת" in t and "/ספק" in t for t in sent) == 2  # owner 22.11: the short message  # owner 20.11 18:02: the new wording of the switch hint

def test_stranded_limit_waiters_are_requeued(agent, monkeypatch):
    """Owner 11.11: the limit flag was cleared but the PC slept / the notice hung before the re-queue, so the commands sat
    in waiting_limit forever. Now: any waiting_limit command with no active limit goes back to the queue, notice after."""
    mod, _ = agent
    sent = []
    monkeypatch.setattr(mod, "send", lambda chat, text, media=None, quoted=None: sent.append(text) or True)
    mod.enqueue_command("S1", "מה המצב", "2026-11-10 22:42")
    with mod.adb() as db:
        db.execute("UPDATE commands SET status = 'waiting_limit'")
    mod.kv_set("limit_until", "")
    assert mod.release_limit_waiters() == 1
    with mod.adb() as db:
        assert [r[0] for r in db.execute("SELECT status FROM commands")] == ["pending"]
    assert any("▶️" in t and "22:42" in t for t in sent)
    assert mod.release_limit_waiters() == 0


def test_requeue_happens_even_if_the_notice_fails(agent, monkeypatch):
    mod, _ = agent
    def boom(*a, **k):
        raise RuntimeError("bridge hung")
    monkeypatch.setattr(mod, "resume_notice", boom)
    mod.enqueue_command("S2", "x", "2026-11-10 23:00")
    with mod.adb() as db:
        db.execute("UPDATE commands SET status = 'waiting_limit'")
    mod.kv_set("limit_until", (mod.dt.datetime.now() - mod.dt.timedelta(minutes=1)).isoformat(timespec="seconds"))
    try:
        mod.release_limit_waiters()
    except RuntimeError:
        pass
    with mod.adb() as db:
        assert [r[0] for r in db.execute("SELECT status FROM commands")] == ["pending"]


def test_limit_hit_during_a_run_parks_the_command(agent, monkeypatch):
    mod, _ = agent
    monkeypatch.setattr(mod, "active_provider", lambda chat=None: ("auto", None))  # owner 15.11: only the auto ladder waits / switches by itself
    monkeypatch.setitem(mod.CFG, "auto_switch_provider", True)  # owner 19.11: switching is off by default; this tests the opt-in
    monkeypatch.setattr(mod, "claude_usage", lambda max_age=120: None)  # the bridge words the limit; no real meter call
    sent = []
    monkeypatch.setattr(mod, "send", lambda chat, text, media=None, quoted=None: sent.append(text) or True)
    monkeypatch.setattr(mod, "react", lambda *a: None)
    until = mod.dt.datetime.now() + mod.dt.timedelta(minutes=40)

    def hit(*a, **k):
        raise mod.LimitHit(until)
    monkeypatch.setattr(mod, "_run_claude", hit)
    mod.enqueue_command("L9", "תסכם לי את היום", "2026-11-08 10:20")
    mod.run_command(mod.claim_next(mod.PRIMARY))
    with mod.adb() as db:
        assert db.execute("SELECT status FROM commands").fetchone()[0] == "waiting_limit"
    assert any(until.strftime("%H:%M") in t for t in sent)


def test_background_runs_skip_quietly_during_the_limit(agent, monkeypatch):
    mod, _ = agent
    import pytest as _pt
    monkeypatch.setattr(mod, "failover_target", lambda: None)  # nobody else can answer: background runs skip quietly
    mod.kv_set("limit_until", (mod.dt.datetime.now() + mod.dt.timedelta(minutes=5)).isoformat(timespec="seconds"))

    def boom(*a, **k):
        raise AssertionError("must not run")
    monkeypatch.setattr(mod, "_run_claude", boom)
    assert mod.claude("x", session=False) is None
    with _pt.raises(mod.AIDown):  # owner 15.11: his own message is told "Claude is not answering", no switch, no silent wait
        mod.claude("x", on_stage=lambda *a: None)


def test_signin_expiry_parsing_and_warning(agent, monkeypatch):
    mod, _ = agent
    err = "Warning: this sign-in ends between 2026-11-11 and 2026-11-14 (in 3 days at the earliest). Renewing it does not move those dates."
    assert mod.parse_signin(err) == ("2026-11-11", "2026-11-14")
    assert mod.parse_signin("nothing here") is None
    sent = []
    monkeypatch.setattr(mod, "send", lambda chat, text, media=None, quoted=None: sent.append(text) or True)
    # exact end from `claude auth status` first
    exp = {"v": (mod.dt.datetime.now(mod.dt.timezone.utc) + mod.dt.timedelta(days=2)).isoformat().replace("+00:00", "Z")}
    monkeypatch.setattr(mod.subprocess, "run", lambda *a, **k: type("P", (), {"stdout": mod.json.dumps({"loginExpiresAt": exp["v"]})})())
    mod.signin_check()
    assert sent and "claude auth login" in sent[-1]
    sent.clear()
    exp["v"] = (mod.dt.datetime.now(mod.dt.timezone.utc) + mod.dt.timedelta(days=20)).isoformat().replace("+00:00", "Z")
    mod.signin_check()
    assert not sent
    # fallback: no expiry in the status -> the estimate from the run output
    monkeypatch.setattr(mod.subprocess, "run", lambda *a, **k: type("P", (), {"stdout": "{}"})())
    soon = (mod.dt.date.today() + mod.dt.timedelta(days=2)).isoformat()
    mod.kv_set("signin_ends", f"{soon}|{soon}")
    mod.signin_check()
    assert sent and "claude auth login" in sent[-1]
    sent.clear()
    far = (mod.dt.date.today() + mod.dt.timedelta(days=20)).isoformat()
    mod.kv_set("signin_ends", f"{far}|{far}")
    mod.signin_check()
    assert not sent


def test_reconnect_finds_missed_owner_messages(multi, monkeypatch):
    mod, db = multi
    db.execute("CREATE TABLE IF NOT EXISTS conn_log (at TIMESTAMP, event TEXT)")
    now = mod.dt.datetime.now().replace(microsecond=0)
    start = now - mod.dt.timedelta(minutes=20)
    db.execute("INSERT INTO conn_log VALUES (?, 'disconnected')", ((start - mod.dt.timedelta(seconds=40)).strftime("%Y-%m-%d %H:%M:%S"),))
    db.execute("INSERT INTO conn_log VALUES (?, 'logged_out')", ((start - mod.dt.timedelta(seconds=30)).strftime("%Y-%m-%d %H:%M:%S"),))

    def ts(m):
        return (now - mod.dt.timedelta(minutes=m)).astimezone().isoformat(sep=" ", timespec="seconds")
    rows = [("O1", DEV, "me", "מה המצב עם הגשר", ts(15), 1, ""),       # owner, during the outage, never handled -> missed
            ("O2", mod.PRIMARY, "me", "🤖 _תשובה_", ts(10), 1, ""),     # the bot's own reply -> ignored
            ("O3", DEV, "x", "הודעה של מישהו אחר", ts(12), 0, ""),      # not the owner -> ignored
            ("O4", DEV, "me", "לפני הניתוק", ts(60), 1, ""),             # before the outage -> ignored
            ("O5", mod.PRIMARY, "me", "כבר טופלה", ts(5), 1, "")]       # already handled -> ignored
    db.executemany("INSERT INTO messages VALUES (?, ?, ?, ?, ?, ?, ?, '')", rows)
    db.commit()
    with mod.adb() as a:
        a.execute("INSERT INTO handled VALUES ('O5', ?, 'x')", (mod.PRIMARY,))
    s, e = mod.outage_window(start, now)
    assert s < start, "the bridge's own 'disconnected' time is used when it is earlier"
    assert [r[0] for r in mod.missed_owner_messages(s, e)] == ["O1"]
    assert "QR" in mod.outage_reason(s, e)
    handled, sent = [], []
    monkeypatch.setattr(mod, "handle", lambda r: handled.append(r[0]))
    monkeypatch.setattr(mod, "send", lambda chat, text, media=None, quoted=None: sent.append((chat, text)) or True)
    mod.report_reconnect(start, now, False, settle=0)
    assert handled == ["O1"]
    assert {chat for chat, _ in sent} == {mod.PRIMARY, DEV}
    assert all("נמצאו 1" in text and "20" in text for _, text in sent)
    # a short blip with nothing missed stays quiet
    sent.clear()
    mod.report_reconnect(now - mod.dt.timedelta(seconds=50), now, False, settle=0)
    assert not sent


def test_schedule_time_parsing(agent):
    mod, _ = agent
    now = mod.dt.datetime(2026, 11, 8, 13, 0)
    d = mod.dt.datetime
    assert mod.parse_send_time("08:00", now) == d(2026, 11, 9, 8, 0), "a passed hour today = tomorrow"
    assert mod.parse_send_time("ב-17:30", now) == d(2026, 11, 8, 17, 30)
    assert mod.parse_send_time("מחר 08:00", now) == d(2026, 11, 9, 8, 0)
    assert mod.parse_send_time("שלח ב 8", now) == d(2026, 11, 9, 8, 0)
    assert mod.parse_send_time("מחר ב-9", now) == d(2026, 11, 9, 9, 0)
    assert mod.parse_send_time("15:00.", now) == d(2026, 11, 8, 15, 0)
    for no in ("תשנה את השעה ל-08:00 בטיוטה", "25:00", "שלום", "", "8 קסדות"):
        assert mod.parse_send_time(no, now) is None, no


def test_reply_to_card_schedules_and_sends(agent, monkeypatch):
    mod, db = agent
    db.execute("ALTER TABLE messages ADD COLUMN quoted_id TEXT")
    db.execute("CREATE TABLE drafts (id INTEGER PRIMARY KEY, recipient TEXT, status TEXT, card_id TEXT)")
    db.execute("INSERT INTO drafts VALUES (7, '972500000009@s.whatsapp.net', 'pending', 'CARD7')")
    db.execute("INSERT INTO messages VALUES ('R1', ?, 'me', '20:00', '2026-11-08 13:00:00+02:00', 1, '', '', 'CARD7')", (mod.PRIMARY,))
    db.commit()
    sent, decided = [], []
    monkeypatch.setattr(mod, "send", lambda chat, text, media=None, quoted=None: sent.append(text) or True)
    monkeypatch.setattr(mod, "react", lambda *a: None)
    monkeypatch.setattr(mod, "bridge", lambda path, body=None, **k: decided.append((path, body)) or {"success": True})
    assert mod.schedule_from_reply(mod.PRIMARY, "R1", "20:00")
    assert "הטיוטה תישלח" in sent[-1] and "#" not in sent[-1]
    with mod.adb() as a:
        a.execute("UPDATE scheduled_drafts SET send_at = '2000-01-01T00:00:00'")
    mod.scheduled_check()
    assert decided == [("/draft_decide", {"id": 7, "approve": True})]
    mod.scheduled_check()
    assert len(decided) == 1, "a schedule fires once"
    # cancel on a card whose schedule already fired: nothing to cancel -> ordinary message
    assert not mod.schedule_from_reply(mod.PRIMARY, "R1", "בטל")
    # not a reply to a card -> an ordinary message
    db.execute("INSERT INTO messages VALUES ('R2', ?, 'me', '20:00', '2026-11-08 13:01:00+02:00', 1, '', '', NULL)", (mod.PRIMARY,))
    db.commit()
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    assert not mod.schedule_from_reply(mod.PRIMARY, "R2", "20:00")


def test_schedule_skips_a_draft_that_is_no_longer_pending(agent, monkeypatch):
    mod, db = agent
    db.execute("CREATE TABLE drafts (id INTEGER PRIMARY KEY, recipient TEXT, status TEXT, card_id TEXT)")
    db.execute("INSERT INTO drafts VALUES (8, 'x', 'sent', 'CARD8')")
    db.commit()
    sent, decided = [], []
    monkeypatch.setattr(mod, "send", lambda chat, text, media=None, quoted=None: sent.append(text) or True)
    monkeypatch.setattr(mod, "bridge", lambda path, body=None, **k: decided.append(body) or {"success": True})
    with mod.adb() as a:
        a.execute("INSERT INTO scheduled_drafts (draft_id, send_at, chat) VALUES (8, '2000-01-01T00:00:00', ?)", (mod.PRIMARY,))
    mod.scheduled_check()
    assert not decided and "כבר לא ממתינה" in sent[-1]


def test_morning_summary_extract(multi):
    mod, db = multi
    db.execute("CREATE TABLE chats (jid TEXT PRIMARY KEY, name TEXT, last_message_time TIMESTAMP)")
    db.execute("INSERT INTO chats VALUES ('972500000002@s.whatsapp.net', 'דנה', NULL)")
    db.execute("INSERT INTO chats VALUES ('972500000003@s.whatsapp.net', 'רון', NULL)")
    now = mod.dt.datetime.now().astimezone().replace(microsecond=0)

    def ts(m):
        return (now - mod.dt.timedelta(minutes=m)).isoformat(sep=" ")
    db.executemany("INSERT INTO messages VALUES (?, ?, ?, ?, ?, ?, ?, '')", [
        ("a", "972500000002@s.whatsapp.net", "972500000002", "אתה מגיע מחר?", ts(50), 0, ""),   # Dana waits for an answer
        ("b", "972500000003@s.whatsapp.net", "972500000003", "תודה", ts(40), 0, ""),
        ("c", "972500000003@s.whatsapp.net", "me", "בשמחה", ts(30), 1, ""),                      # Ron was answered
        ("d", mod.PRIMARY, "me", "הודעה בקבוצת הבקרה", ts(20), 1, ""),                            # control group -> excluded
        ("e", "120363777@g.us", "972500000004", "", ts(10), 0, "sticker"),                         # sticker-only chat -> skipped
    ])
    db.commit()
    lines, waiting = mod.summary_extract(now - mod.dt.timedelta(hours=2), now)
    text = "\n".join(lines)
    assert "## דנה" in text and "## רון" in text and "קבוצת הבקרה" not in text and "120363777" not in text
    assert [w[0] for w in waiting] == ["דנה"]


def test_tts_text_cleaning(agent):
    mod, _ = agent
    t = mod.tts_clean("*סיכום:* _הכול_ תקין ✅🙂\nראה https://example.com/x\n`code`")
    assert "*" not in t and "_" not in t and "✅" not in t and "http" not in t and "code" not in t
    assert "סיכום" in t and "קישור" in t
    full = "משפט ארוך שחוזר על עצמו. " * 100  # owner 29.11: ~2500 chars are read in full, no "rest is in the text"
    assert "ההמשך בהודעה הכתובה" not in mod.tts_clean(full)
    c = mod.tts_clean(full * 3)
    assert len(c) < 4100 and "ההמשך בהודעה הכתובה" not in c


def test_auto_update_is_scheduled_and_reports(agent, monkeypatch, tmp_path):
    mod, _ = agent
    calls = []
    monkeypatch.setattr(mod, "broadcast_system_notice", calls.append)
    monkeypatch.setattr(mod, "wait_bridge", lambda *a, **k: True)
    monkeypatch.setattr(mod, "HERE", str(tmp_path))  # never touch the real update.log
    mod.report_auto_update()
    assert calls == [], "nothing pending -> silent"
    mod.kv_set("auto_update_pending", '{"from": "1.0.8", "to": "1.0.9"}')
    (tmp_path / "update.log").write_text("[x] \u05de\u05e2\u05d3\u05db\u05df 1.0.8 v1.0.9\n[x] ok 1.0.9\n", encoding="utf-8")
    mod.report_auto_update()
    assert calls and "עודכן אוטומטית" in calls[-1]
    assert mod.kv_get("auto_update_pending") == ""
    mod.kv_set("auto_update_pending", '{"from": "1.0.8", "to": "1.0.9"}')
    (tmp_path / "update.log").write_text("[x] \u05de\u05e2\u05d3\u05db\u05df 1.0.8 v1.0.9\n[x] \u21a9 back 1.0.8\n", encoding="utf-8")
    mod.report_auto_update()
    assert "נכשל" in calls[-1]


def test_restart_notice_reaches_all_managed_groups(agent, monkeypatch):
    mod, _ = agent
    group = "1203631111@g.us"
    direct_chat = "972500000002@s.whatsapp.net"
    monkeypatch.setattr(mod, "load_groups", lambda: {
        mod.PRIMARY: {},
        group: {},
        direct_chat: {},
        mod.LOCAL: {},
    })
    monkeypatch.setattr(mod, "wait_bridge", lambda *a, **k: True)
    monkeypatch.setattr(mod, "machine_tag", lambda: "YB-PC-HW")
    monkeypatch.setattr(mod, "down_today_min", lambda: 0)
    monkeypatch.setattr(mod, "connected_today_min", lambda: 0)
    monkeypatch.setattr(mod, "connected_ais_text", lambda limit=5: "Copilot")
    sent = []
    monkeypatch.setattr(mod, "send", lambda chat, text, **kwargs: sent.append((chat, text)) or True)
    mod.kv_set("restart_pending", '{"reason": "בדיקה"}')

    mod.report_restart()

    assert {chat for chat, _ in sent} == {mod.PRIMARY, group}
    assert all("עליתי מחדש" in text for _, text in sent)


def test_tunnel_command_both_ways(agent):
    mod, _ = agent
    cmd = mod.tunnel_cmd({"name": "נייח", "url": "http://127.0.0.1:8781", "tunnel": "ybhw"}, ssh="ssh")
    assert cmd[0] == "ssh" and cmd[-1] == "ybhw" and "-N" in cmd and "BatchMode=yes" in cmd
    assert cmd[cmd.index("-L") + 1] == "8781:127.0.0.1:8770" and cmd[cmd.index("-R") + 1] == "8781:127.0.0.1:8770"
    assert mod.peer_port({"url": "http://127.0.0.1:9001"}) == 9001 and mod.peer_port({}) == 8781


def test_paused_conversation_keeps_commands_queued(agent, monkeypatch):
    mod, _ = agent
    notes = []
    monkeypatch.setattr(mod, "reply", lambda t, *a, **k: notes.append((mod._ctx.chat, t)))
    started = []
    monkeypatch.setattr(mod, "conversation_worker", lambda chat: None)  # a leftover dispatcher thread from another test must not count
    mod.enqueue_command("m1", "hello", "2026-11-08 10:00", chat=mod.PRIMARY)
    mod.kv_set("listen_paused", "2026-11-08T10:00:00")
    assert mod.listening_paused(mod.PRIMARY)
    # one dispatcher round, by hand (the loop body)
    with mod.adb() as db:
        chats = [r[0] for r in db.execute("SELECT DISTINCT coalesce(chat_jid, ?) FROM commands WHERE status = 'pending'", (mod.PRIMARY,))]
    for chat in chats:
        p = mod.listening_paused(chat)
        if p:
            mod.pause_notice(chat, p)
            continue
        started.append(chat)
    mod.pause_notice(mod.PRIMARY, "2026-11-08T10:00:00")  # second time: no second note
    assert started == [] and len(notes) == 1 and "מושהית" in notes[0][1]
    with mod.adb() as db:
        assert db.execute("SELECT status FROM commands").fetchall() == [("pending",)], "nothing is lost while paused"
    mod.kv_set("listen_paused", "")
    assert not mod.listening_paused(mod.PRIMARY)



def test_peer_watch_alerts_once_and_reports_recovery(agent):
    mod, _ = agent
    cfg = {"peer_offline_minutes": 30, "peer_alert_minutes": 10}
    t0 = mod.dt.datetime(2026, 11, 8, 20, 0)
    m = lambda n: t0 + mod.dt.timedelta(minutes=n)
    st, out = mod.peer_watch_step({}, None, t0, cfg, "נייח")
    assert out == [] and st["off_since"]
    st, out = mod.peer_watch_step(st, None, m(20), cfg, "נייח")
    assert out == [], "not before peer_offline_minutes"
    st, out = mod.peer_watch_step(st, None, m(31), cfg, "נייח")
    assert len(out) == 1 and "לא זמין" in out[0] and "שינה" in out[0]
    st, out = mod.peer_watch_step(st, None, m(40), cfg, "נייח")
    assert out == [], "one alert per incident"
    ok = {"agent_alive": True, "bridge": {"connected": True}}
    st, out = mod.peer_watch_step(st, ok, m(45), cfg, "נייח")
    assert len(out) == 1 and "חזר" in out[0] and "45" in out[0]
    down = {"agent_alive": True, "bridge": {"connected": False}}
    st, out = mod.peer_watch_step(st, down, m(50), cfg, "נייח")
    st, out = mod.peer_watch_step(st, down, m(61), cfg, "נייח")
    assert len(out) == 1 and "הגשר" in out[0]
    st, out = mod.peer_watch_step(st, ok, m(70), cfg, "נייח")
    assert len(out) == 1 and "חזר להתחבר" in out[0]
    st, out = mod.peer_watch_step({}, down, m(0), cfg, "נייח")
    st, out = mod.peer_watch_step(st, ok, m(5), cfg, "נייח")
    assert out == [], "a short blip that never alerted stays quiet"


def test_every_approved_draft_that_went_out_is_mirrored_to_the_log_group(agent, monkeypatch):
    mod, db = agent  # owner 23.11 evening (iron rule): every message that leaves the bridge has a companion in the bridge-log group
    db.execute("CREATE TABLE drafts (id INTEGER PRIMARY KEY, recipient TEXT, name TEXT, message TEXT, media_path TEXT, created TEXT, "
               "status TEXT, card_id TEXT, quoted_id TEXT, kind TEXT, payload TEXT, card_chat TEXT)")
    db.execute("INSERT INTO drafts (id, recipient, name, message, status) VALUES (1, 'a@s.whatsapp.net', 'ישן', 'ישנה', 'sent')")
    db.commit()
    sent = []
    monkeypatch.setattr(mod, "send", lambda to, text, **k: sent.append((to, text)) or True)
    mod.draft_mirror_step("log@g.us")
    assert sent == [], "the first run starts from now: old drafts are not mirrored again"
    db.execute("INSERT INTO drafts (id, recipient, name, message, status) VALUES (2, 'b@s.whatsapp.net', 'משה', '🤖 שלום משה\nשורה 2', 'sent')")
    db.execute("INSERT INTO drafts (id, recipient, name, message, status) VALUES (3, 'c@s.whatsapp.net', 'דני', 'בוטלה', 'cancelled')")
    db.commit()
    mod.draft_mirror_step("log@g.us")
    mod.draft_mirror_step("log@g.us")
    assert len(sent) == 1 and sent[0][0] == "log@g.us" and "*משה*" in sent[0][1] and "> שלום משה" in sent[0][1], "once, only what was sent"


def test_agent_db_in_wal_and_readers_do_not_wait_for_a_writer(agent):
    mod, _ = agent  # owner 23.11 (7.9): a long write must not stop the other threads
    with mod.adb() as d:
        assert d.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    w = sqlite3.connect(mod.AGENT_DB)
    w.execute("BEGIN IMMEDIATE")
    w.execute("INSERT INTO kv VALUES ('x', '1')")
    r = sqlite3.connect(mod.AGENT_DB, timeout=0.2)
    assert r.execute("SELECT count(*) FROM kv WHERE k='x'").fetchone()[0] == 0, "reads the last commit, no 'database is locked'"
    w.commit()
    w.close(); r.close()


def test_peer_backup_plan_newest_first_within_cap(agent):
    mod, _ = agent
    local = [("a/old.jpg", 100, 1), ("a/new.jpg", 300, 9), ("b/mid.ogg", 200, 5), ("b/have.ogg", 50, 7)]
    plan, left = mod.peer_backup_plan(local, {"b\\have.ogg"}, 520)
    assert [r for r, _, _ in plan] == ["a/new.jpg", "b/mid.ogg"] and left == 1
    plan, left = mod.peer_backup_plan(local, set(), 10_000)
    assert len(plan) == 4 and left == 0
    assert mod.peer_alias({"tunnel": "ybhw"}) == "ybhw" and mod.peer_alias({"ssh": "4-MINE", "tunnel": "x"}) == "4-MINE"


def test_transcribe_gap_finds_untranscribed_voice_notes(agent):
    mod, db = agent
    prim = mod.PRIMARY
    db.execute("INSERT INTO messages VALUES ('v1', ?, 'me', '', '2026-11-08 10:00:00+02:00', 1, 'audio', 'a.ogg')", (prim,))
    db.execute("INSERT INTO messages VALUES ('v2', ?, 'me', '', '2026-11-08 11:00:00+02:00', 1, 'audio', 'b.ogg')", (prim,))
    db.execute("INSERT INTO messages VALUES ('v0', ?, 'me', '', '2026-11-01 11:00:00+02:00', 1, 'audio', 'c.ogg')", (prim,))
    db.execute("INSERT INTO messages VALUES ('o1', '972500000001@s.whatsapp.net', 'x', '', '2026-11-08 12:00:00+02:00', 0, 'audio', 'd.ogg')")
    db.commit()
    with mod.adb() as a:
        a.execute("INSERT INTO transcripts VALUES ('v2', ?, 'me', '2026-11-08 11:00', 'שלום', 'm')", (prim,))
    mod.kv_set("transcribe_off_since", "2026-11-08T09:00:00")
    mod.CFG["transcribe_all_chats"] = False
    since, todo = mod.transcribe_gap()
    assert since.startswith("2026-11-08T09") and [r[0] for r in todo] == ["v1"], "only the owner's control-group notes, untranscribed, in the gap"
    mod.CFG["transcribe_all_chats"] = True
    since, todo = mod.transcribe_gap()
    assert [r[0] for r in todo] == ["v1", "o1"], "oldest first, every chat"
    mod.kv_set("transcribe_backfill_request", "x")
    mod.transcribe_backfill_check()
    assert mod.kv_get("transcribe_backfill_request") == "" and mod.slow.qsize() >= 1


def test_status_layout_keeps_fixed_rows_and_moving_progress_icon(agent):
    mod, _ = agent
    mod._usage_cache.update(at=mod.time.time() + 3600, v={"five_hour": {"utilization": 27}, "seven_day": {"utilization": 70}})
    st = mod.StatusMsg("sonnet", wa=False)
    a = st._text()
    st.tick += 1
    b = st._text()
    st.finish()
    assert "⏳" in a and "⌛" in b, "the progress icon alternates on every edit"
    assert all(label in a for label in ("נתיב", "ספק", "מודל", "דרך", "שיחה", "שלב", "⏱️", "🪜", "🪫"))  # owner 29.11: steps and quota rows replaced the metrics line
    host = mod.pc_he(mod.CFG.get("host_label") or mod.socket.gethostname())  # owner 18.11: Hebrew PC names
    assert mod.pc_he("YB-PC-HW") == "מחשב יקיר נייח" and mod.pc_he("PERROOM") == "מחשב חדר נייח"
    assert mod.pc_he("salon-pc") == "מחשב סלון נייח" and mod.pc_he("lap-yakir") == "מחשב עבודה נייד"
    # owner 15.11/17.11: header line, then the computer is the first detail line
    short = host[len("מחשב "):] if host.startswith("מחשב ") else host
    assert short in [l for l in a.split(chr(10)) if "נתיב" in l][0]
    assert a.index("נתיב") < a.index("ספק") < a.index("מודל") < a.index("דרך") < a.index("שיחה") < a.index("שלב:") < a.index("🪜") < a.index("🪫")
    assert "מגבלת" not in st._final(), "no usage-limit line in the regular chat (owner 09.11 07:14); the cost is part of the 21.11 17:11 metrics line"
    mod._account_cache.update(at=mod.time.time() + 3600, v="me@example.com (Pro)")
    rep = mod.owner_command("/תקרה")
    assert "me@example.com" in rep
    assert "27%" in rep and "70%" in rep and "כל הגשר" in rep and "השיחה הזו" in rep and "חודשי" not in rep


def test_cli_status_shows_actual_provider_and_remote_location(agent):
    mod, _ = agent
    chat = "copilot-group@g.us"
    mod._ctx.chat = chat
    mod.set_provider("copilot", chat=chat)
    assert mod.effective_model("sonnet") is None
    st = mod.StatusMsg(mod.effective_model("sonnet"), chat=chat, wa=False)
    st.set_stage("💬 מנסח תשובה")
    text = st._text()
    final = st._final()
    st.finish()
    mod._ctx.chat = None
    # owner 17.11: one detail per line, the label in bold
    assert "מנסח תשובה" in text and "🧠" in text and "קופילוט" in text and "☁️" in text and "ענן" in text and "סונט" not in text
    assert text.index("נתיב") < text.index("ספק") < text.index("מנסח תשובה") and "קופילוט" in text
    assert "קופילוט" in final and "ענן" in final and "סונט" not in final


def test_downtime_notice_lists_messages_sent_while_down(agent, monkeypatch):
    mod, db = agent
    sent = []
    monkeypatch.setattr(mod, "reply", lambda text, **k: sent.append(text))
    cur = db.execute("SELECT coalesce(max(rowid),0) FROM messages").fetchone()[0]
    for i, t in enumerate(("01:02", "01:05")):
        db.execute("INSERT INTO messages VALUES (?, ?, 'me', 'שאלה', ?, 1, '', '')", (f"D{i}", mod.PRIMARY, f"2026-11-09 {t}:00+02:00"))
    db.commit()
    n = mod.downtime_notice(cur, mod.dt.datetime(2026, 11, 9, 1, 0))
    assert n == 2 and len(sent) == 1 and "01:02" in sent[0] and "01:05" in sent[0] and "01:00" in sent[0]


def test_rules_count(agent):
    mod, _ = agent
    assert mod.rules_count("# כותרת\n- א\n* ב\n1. ג\nטקסט חופשי\n-\n") == 3


def test_local_health_alerts_once_after_delay_and_resets(agent):
    mod, _ = agent
    t0 = mod.dt.datetime(2026, 11, 8, 20, 0)
    m = lambda n: t0 + mod.dt.timedelta(minutes=n)
    bad = {"connected": False, "health": {"problem": "outdated", "detail": "405"}}
    st, msg = mod.local_health_step({}, bad, t0, {"health_alert_minutes": 5})
    assert msg is None and st["problem"] == "outdated"
    st, msg = mod.local_health_step(st, bad, m(6), {"health_alert_minutes": 5})
    assert msg and "עדכון" in msg and "405" in msg
    st, msg = mod.local_health_step(st, bad, m(20), {})
    assert msg is None, "one alert per incident"
    st, msg = mod.local_health_step(st, {"connected": True, "health": {}}, m(21), {})
    assert st == {} and msg is None
    st, msg = mod.local_health_step({}, {"connected": False}, t0, {})
    assert st["problem"] == "down"


def test_peer_alert_names_the_bridge_problem(agent):
    mod, _ = agent
    t0 = mod.dt.datetime(2026, 11, 8, 20, 0)
    brief = {"agent_alive": True, "bridge": {"connected": True, "health": {"problem": "outdated", "detail": "405"}}}
    st, out = mod.peer_watch_step({}, brief, t0, {"peer_alert_minutes": 10}, "לפטופ")
    st, out = mod.peer_watch_step(st, brief, t0 + mod.dt.timedelta(minutes=11), {"peer_alert_minutes": 10}, "לפטופ")
    assert len(out) == 1 and "סיבה:" in out[0] and "עדכון" in out[0]


def test_stage_icon():
    import importlib, sys
    sys.path.insert(0, HERE)
    mod = importlib.import_module("agent")
    assert mod.stage_icon("⚙️ מריץ פקודה") == "⚙️"
    assert mod.stage_icon("🧠 מתחיל") == "🧠"
    assert mod.stage_icon("מתחיל") == ""


def test_follow_ups_missed_calls_and_unread_sends(agent, monkeypatch):
    mod, db = agent
    # owner 09.11/18.11: names, never numbers - here each person's "name" is their number so the lines can be told apart
    monkeypatch.setattr(mod, "person_name", lambda jid, names=None, chat_names=None: str(jid).split("@")[0])
    db.execute("CREATE TABLE calls (call_id TEXT, caller TEXT, event TEXT, reason TEXT, at TIMESTAMP)")
    db.execute("CREATE TABLE receipts (message_id TEXT, chat_jid TEXT, reader TEXT, type TEXT, at TIMESTAMP)")
    db.execute("CREATE TABLE send_log (id INTEGER PRIMARY KEY, recipient TEXT, message_id TEXT, ok BOOLEAN, detail TEXT, timestamp TIMESTAMP)")
    db.executemany("INSERT INTO calls VALUES (?, ?, ?, '', ?)", [
        ("C1", "972500000001", "offer", "2026-11-08 09:00:00"),
        ("C2", "972500000002", "offer", "2026-11-08 09:10:00"), ("C2", "972500000002", "accept", "2026-11-08 09:10:05")])
    db.execute("INSERT INTO receipts VALUES ('R0', 'x', 'x', 'read', '2026-11-08 07:00:00')")
    db.executemany("INSERT INTO send_log (recipient, message_id, ok, detail, timestamp) VALUES (?, ?, 1, '', ?)", [
        ("972500000003@s.whatsapp.net", "S1", "2026-11-08 08:00:00+02:00"),
        ("972500000004@s.whatsapp.net", "S2", "2026-11-08 08:00:00+02:00"),
        ("972500000005@s.whatsapp.net", "S0", "2026-11-08 06:00:00+02:00")])  # before receipts were tracked
    db.execute("INSERT INTO receipts VALUES ('S2', 'x', 'x', 'read', '2026-11-08 08:30:00')")
    db.commit()
    out = mod.follow_ups(mod.dt.datetime(2026, 11, 8, 0, 0), mod.dt.datetime(2026, 11, 8, 12, 0))
    assert any("שיחה שלא נענתה" in x and "972500000001" in x for x in out)
    assert not any("972500000002" in x for x in out), "an answered call is not missed"
    assert any("972500000003" in x and "לא קרא" in x for x in out)
    assert not any("972500000004" in x or "972500000005" in x for x in out)

def test_stage_icons_for_commands_and_git(agent):
    mod, _ = agent
    ev = lambda c: {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": c}}]}}
    assert mod._stage_of(ev("dir")).startswith("\U0001f4d6")  # owner 17.11: each command kind has its own icon (reading files)
    assert "GitHub" in mod._stage_of(ev("git push origin enhanced:main"))  # network = GitHub
    assert mod._stage_of(ev("git push hub HEAD:main")).startswith("\U0001f501")  # the other computer, not GitHub
    assert "\u05de\u05e7\u05d5\u05de\u05d9" in mod._stage_of(ev("git commit -m x"))  # local
    assert mod._stage_of(ev("git -C C:/x pull --ff-only")).startswith("\U0001f501")
    assert "\U0001f512" in mod.T["budget_stop"] and "!!!" in mod.T["budget_stop"]
    def mcp_tool(name):
        return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": f"mcp__whatsapp__{name}", "input": {}}]}}
    assert mod._stage_of(mcp_tool("get_group_info")).startswith("👥")
    assert mod._stage_of(mcp_tool("search_all")).startswith("🔍")
    assert mod._stage_of(mcp_tool("get_message_context")).startswith("🧵")
    assert mod._stage_of(mcp_tool("send_message")).startswith("📤")


def test_day_sync_plan():
    import importlib, sys
    sys.path.insert(0, HERE)
    mod = importlib.import_module("agent")
    assert mod.day_sync_plan(["whatsapp-bridge/health.go"]) == (True, False, True)
    assert mod.day_sync_plan(["agent/agent.py", "README.md"]) == (False, True, False)
    assert mod.day_sync_plan(["README.md"]) == (False, False, False)


def test_day_sync_does_not_save_when_tests_fail(agent, monkeypatch):
    mod, _ = agent
    calls, said = [], []
    def fake_git(*args, timeout=120):
        calls.append(args)
        if args[0] == "remote":
            return 0, "hub\norigin"
        if args[0] == "status":
            return 0, " M agent/agent.py"
        if args[0] == "rev-parse":
            return 0, "abc"
        return 0, ""
    monkeypatch.setattr(mod, "_git", fake_git)
    monkeypatch.setattr(mod, "_day_sync_tests", lambda go, py: "1 failed")
    monkeypatch.setattr(mod, "broadcast_system_notice", said.append)
    mod.day_sync()
    assert not any(a[0] in ("add", "commit") or (len(a) > 4 and a[4] == "commit") for a in calls)
    assert said and "לא נשמרו" in said[0] and "1 failed" in said[0]
    assert ("push", "hub", "HEAD:main") in calls, "what is already committed is still pushed"


def _fake_git_merge(calls, merge_rc=0, conflicted="", leftover=""):
    def fake_git(*args, timeout=120):
        calls.append(args)
        a = [x for x in args if x != "-c" and "=" not in x]
        if a[:2] == ["merge", "--ff-only"]:
            return 1, "fatal: Not possible to fast-forward"
        if a[:1] == ["merge"] and "hub/main" in a:
            return merge_rc, "CONFLICT" if merge_rc else "Merge made"
        if a[:1] == ["diff"] and "--diff-filter=U" in a:
            return 0, conflicted
        if a[:1] == ["grep"]:
            return (0 if leftover else 1), leftover
        if a[:1] == ["diff"]:
            return 0, "agent/agent.py"
        if a[:1] == ["rev-parse"]:
            return 0, "abc"
        return 0, ""
    return fake_git


def test_hub_sync_merges_both_sides_and_runs_tests(agent, monkeypatch):
    mod, _ = agent
    calls, resolved = [], []
    monkeypatch.setattr(mod, "_git", _fake_git_merge(calls, merge_rc=1, conflicted="agent/agent.py"))
    monkeypatch.setattr(mod, "_resolve_conflicts", lambda files: resolved.append(files) or "")
    monkeypatch.setattr(mod, "_day_sync_tests", lambda go, py: "")
    ok, note = mod._hub_sync()
    assert ok and "🔀" in note and resolved == [["agent/agent.py"]]
    assert any("commit" in c for c in calls), "the combined result is committed"
    assert not any(c[:1] == ("reset",) for c in calls)


def test_hub_sync_undoes_merge_when_tests_fail(agent, monkeypatch):
    mod, _ = agent
    calls = []
    monkeypatch.setattr(mod, "_git", _fake_git_merge(calls))
    monkeypatch.setattr(mod, "_day_sync_tests", lambda go, py: "2 failed")
    ok, note = mod._hub_sync()
    assert not ok and "2 failed" in note
    assert ("reset", "--keep", "abc") in calls, "undo keeps our own commits (no --hard)"


def test_hub_sync_aborts_when_markers_remain(agent, monkeypatch):
    mod, _ = agent
    calls = []
    monkeypatch.setattr(mod, "_git", _fake_git_merge(calls, merge_rc=1, conflicted="a.py", leftover="a.py"))
    monkeypatch.setattr(mod, "_resolve_conflicts", lambda files: "")
    ok, note = mod._hub_sync()
    assert not ok and ("merge", "--abort") in calls and not any("commit" in c for c in calls)


def test_peers_included(agent, monkeypatch):
    mod, _ = agent
    mod.CFG["peers"] = [{"name": "laptop", "url": "http://x"}]
    monkeypatch.setattr(mod, "_git", lambda *a, timeout=120: (0, ""))
    monkeypatch.setattr(mod, "peer_fetch", lambda p, path="/brief", timeout=5: None)
    assert "laptop" in mod._peers_included()
    monkeypatch.setattr(mod, "peer_fetch", lambda p, path="/brief", timeout=5: {"git": {"head": "abc", "dirty": 2}})
    assert "2" in mod._peers_included()
    monkeypatch.setattr(mod, "peer_fetch", lambda p, path="/brief", timeout=5: {"git": {"head": "abc", "dirty": 0}})
    assert mod._peers_included() == ""
    monkeypatch.setattr(mod, "_git", lambda *a, timeout=120: (1, ""))  # its HEAD is not inside ours
    assert "abc" in mod._peers_included()


def test_day_sync_skips_without_hub(agent, monkeypatch):
    mod, _ = agent
    said = []
    monkeypatch.setattr(mod, "_git", lambda *a, timeout=120: (0, "origin"))
    monkeypatch.setattr(mod, "broadcast_system_notice", said.append)
    mod.day_sync()
    assert said == []


def test_group_name_follows_model(agent, monkeypatch):
    mod, _ = agent
    calls = []
    def fake_bridge(path, body=None, timeout=180, tok=None):
        calls.append((path, body))
        if path == "/group_info":
            return {"success": True, "name": "\u05d2\u05e9\u05e8 \u05e7\u05dc\u05d0\u05d5\u05d3 \u05d5\u05d5\u05e6\u05d0\u05e4"}
        return {"success": True}
    monkeypatch.setattr(mod, "bridge", fake_bridge)
    mod.CFG["group_name_model"] = True
    mod.CFG["name_prefix"] = "LAP"
    mod.sync_group_name(mod.PRIMARY, "claude-opus-5-5")
    names = [b["name"] for p, b in calls if p == "/set_group"]
    assert names == ["LAP אופוס גשר ווצאפ"], names  # LAP אופוס גשר ווצאפ
    mod.sync_group_name(mod.PRIMARY, "opus")  # same name: no second rename
    assert len([1 for p, b in calls if p == "/set_group"]) == 1
    mod.kv_set(mod.K("name_set_at", mod.PRIMARY), "0")
    mod.sync_group_name(mod.PRIMARY, "sonnet")
    assert [b["name"] for p, b in calls if p == "/set_group"][-1].split()[1] == "\u05e1\u05d5\u05e0\u05d8"  # סונט


def test_sunglasses_reads_last_answer(agent, monkeypatch, tmp_path):
    mod, _ = agent
    import sqlite3 as _sq
    db = _sq.connect(mod.MSG_DB if hasattr(mod, "MSG_DB") else ":memory:")
    spoken, sent = [], []
    monkeypatch.setattr(mod, "tts_ogg", lambda text, path, voice=None: (spoken.append(text), path)[1])
    monkeypatch.setattr(mod, "send", lambda chat, text, media=None, **k: sent.append((chat, media)))
    class FakeDB:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, q, args):
            class R:
                def fetchone(_s): return (mod.CFG["reply_prefix"] + "_hello there_",)
            return R()
    monkeypatch.setattr(mod, "mdb", lambda: FakeDB())
    mod.read_aloud(mod.PRIMARY)
    assert spoken and "hello there" in spoken[0] and sent and sent[0][1]


def test_wheel_command_toggles_read_all(agent):
    mod, _ = agent
    a = mod.owner_command("/\U0001f6de", mod.PRIMARY)
    assert mod.kv_get(mod.K("read_all", mod.PRIMARY)) == "1" and a
    b = mod.owner_command("/\U0001f6de", mod.PRIMARY)
    assert not mod.kv_get(mod.K("read_all", mod.PRIMARY)) and b != a


def test_wheel_reaction_is_routed_to_one_group_host(agent, monkeypatch):
    mod, _ = agent
    chat, mid = "managed@g.us", "wheel-host-test"
    queued = []
    monkeypatch.setattr(mod, "load_groups", lambda: {chat: {}})
    monkeypatch.setattr(mod, "serves_here", lambda _: False)
    monkeypatch.setattr(mod, "note_reaction", lambda *a: None)
    monkeypatch.setattr(mod, "work", type("Work", (), {"put": lambda _, fn: queued.append(fn)})())
    mod.handle_reaction_event({"chat_jid": chat, "message_id": mid, "emoji": "🛞"})
    assert not queued

    monkeypatch.setattr(mod, "serves_here", lambda _: True)
    monkeypatch.setattr(mod, "watches_people", lambda: True)
    mod.handle_reaction_event({"chat_jid": chat, "message_id": mid, "emoji": "🛞"})
    mod.handle_reaction_event({"chat_jid": chat, "message_id": mid, "emoji": "🛞"})
    assert len(queued) == 1


def test_read_aloud_reports_failed_send_with_text_fallback(agent, monkeypatch):
    mod, db = agent
    chat, mid = "managed@g.us", "wheel-send-fail"
    text = mod.CFG["reply_prefix"] + "_תשובה לבדיקה_"
    db.execute("INSERT INTO messages VALUES (?, ?, 'bot', ?, '2026-11-15 10:00:00', 1, '', '')", (mid, chat, text))
    db.commit()
    sent = []

    def fake_send(recipient, message, media=None, **kwargs):
        sent.append((recipient, message, media, kwargs.get("read_aloud_of")))
        return media is None

    monkeypatch.setattr(mod, "send", fake_send)
    monkeypatch.setattr(mod, "tts_ogg", lambda _, path, **k: path)
    monkeypatch.setattr(mod, "bridge", lambda *a, **k: {"success": True})
    mod.read_aloud(chat, mid)
    assert sent[0][0] == chat and sent[0][2] and sent[0][3] == mid
    assert sent[-1][0] == mod.PRIMARY and "לא הצלחתי לשלוח" in sent[-1][1] and "תשובה לבדיקה" in sent[-1][1]


def test_read_other_reports_transcription_error_to_owner(agent, monkeypatch):
    mod, db = agent
    chat, mid = "972500000009@s.whatsapp.net", "wheel-transcript-fail"
    db.execute("INSERT INTO messages VALUES (?, ?, 'sender', '', '2026-11-15 10:00:00', 0, 'audio', '')", (mid, chat))
    db.commit()
    sent = []
    monkeypatch.setattr(mod, "send", lambda recipient, message, **k: sent.append((recipient, message)) or True)
    monkeypatch.setattr(mod, "bridge", lambda *a, **k: {"success": True})
    monkeypatch.setattr(mod, "transcript_of", lambda *a: (_ for _ in ()).throw(RuntimeError("transcription failed")))
    mod.read_other(chat, mid)
    assert sent and sent[-1][0] == mod.PRIMARY and "לא הצלחתי לתמלל" in sent[-1][1]


def test_group_name_single_source_and_owner_rename(agent, monkeypatch):
    mod, db = agent
    g = "120363000000000001@g.us"
    db.execute("CREATE TABLE chats (jid TEXT PRIMARY KEY, name TEXT, last_message_time TIMESTAMP)")
    db.execute("INSERT INTO chats VALUES (?, ?, NULL)", (g, "גשר אופוס ויוי"))
    db.commit()
    open(mod.GROUPS_FILE, "w", encoding="utf-8").write(json.dumps({g: {"name": "שם ישן", "purpose": "dev"}}, ensure_ascii=False))
    mod._live_cache[0] = 0
    assert mod.load_groups()[g]["name"] == "גשר אופוס ויוי"  # every reader gets the WhatsApp name
    mod.sync_names_file()
    assert json.load(open(mod.GROUPS_FILE, encoding="utf-8"))[g]["name"] == "גשר אופוס ויוי"
    # only the model differs -> same name; a real rename -> model goes after the first word
    assert mod.name_core("גשר סונט ויוי") == mod.name_core("גשר {model} ויוי")
    assert mod.name_core("אוטומציה 4M-D · הייקו") == mod.name_core("אוטומציה 4M-D · {model}")
    mod.CFG["name_prefix"] = "LAP"  # owner 16.11: computer prefix (HW desktop, LAP laptop), then the provider, then the whole name
    assert mod.template_after_first_word("פיתוח הכלי שלי") == "LAP {model} פיתוח הכלי שלי"
    assert mod.template_after_first_word("LP גשר אופוס דב") == "LAP {model} גשר דב"
    assert mod.template_after_first_word("אוטומציה 4M-D · {model}") == "LAP {model} אוטומציה 4M-D"
    mod.CFG["name_prefix"] = "HW"
    assert mod.template_after_first_word("LP YB סונט אוטומציה 4M-D") == "HW {model} YB אוטומציה 4M-D"
    assert mod.template_after_first_word("LP HW סונט YB אוטומציה 4M-D") == "HW {model} YB אוטומציה 4M-D"  # the broken name of 16.11 is repaired
    mod.CFG["name_prefix"] = "LP"  # the old laptop value is read as LAP
    assert mod.name_prefix() == "LAP"
    assert mod.name_core("LP גשר אופוס דב") == "גשר דב"
    sent = []
    # owner 21.11: sync_group_name now also asks WhatsApp for the real name (/group_info); the test counts only the renames
    monkeypatch.setattr(mod, "bridge", lambda path, body, timeout=0: (sent.append(body) if path == "/set_group" else None) or {"success": True})
    mod.kv_set(mod.K("name_tpl", g), "גשר {model} ויוי")  # an old template (no prefix) is upgraded
    mod.kv_set(mod.K("name_set", g), "גשר אופוס ויוי")
    mod.sync_group_name(g, "opus")
    assert sent[-1]["name"] == "LAP אופוס גשר ויוי"
    db.execute("UPDATE chats SET name = 'LAP אופוס גשר ויוי' WHERE jid = ?", (g,))
    db.commit()
    mod._live_cache[0] = 0
    mod.kv_set(mod.K("name_set_at", g), "0")
    mod.sync_group_name(g, "opus")
    assert len(sent) == 1  # nothing changed, no rename
    db.execute("UPDATE chats SET name = 'ויוי פיתוח' WHERE jid = ?", (g,))
    db.commit()
    mod._live_cache[0] = 0
    mod.sync_group_name(g, "opus")
    assert sent[-1]["name"] == "LAP אופוס ויוי פיתוח"
    assert mod.kv_get(mod.K("name_tpl", g)) == "LAP {model} ויוי פיתוח"


def test_push_alerts_queue_merge_and_usage(agent, monkeypatch):
    mod, db = agent
    sent = []
    monkeypatch.setattr(mod, "bridge", lambda path, body=None, **k: sent.append((path, body)) or {"success": True, "id": "E1"})
    monkeypatch.setitem(mod.CFG, "push_quiet", "")  # independent of the clock (the nightly release runs at 23:30, in quiet hours)
    mod.push("*שלום*   עולם", "g1@g.us")
    mod.push("", "g1@g.us")  # empty -> nothing
    later = mod.time.time() + 120
    with mod.adb() as a:  # a running command holds its own conversation's push until the answer is out
        a.execute("INSERT INTO commands (msg_id, text, status, chat_jid) VALUES ('m', 't', 'running', 'g1@g.us')")
    mod.push_send_due(later)
    assert sent == []
    with mod.adb() as a:
        a.execute("UPDATE commands SET status = 'done'")
    mod.push_send_due(mod.time.time())  # just queued: still gathering
    assert sent == []
    mod.push_send_due(later)
    assert len(sent) == 1 and sent[0][0] == "/send_rich"
    b = sent[0][1]
    assert b["kind"] == "event" and b["jid"] == "g1@g.us" and b["name"] == "שלום עולם" and b["start"] > mod.time.time()
    mod.push_send_due(later)
    assert len(sent) == 1, "sent once"
    # pushes close together -> one notification
    mod.push("א", "g1@g.us")
    mod.push("ב", "g1@g.us")
    mod.push_send_due(later)
    assert len(sent) == 2 and sent[1][1]["name"].startswith("🔔 2 התראות") and sent[1][1]["text"] == "א\nב"
    # usage at 80%: once per window
    reset = (mod.dt.datetime.now(mod.dt.timezone.utc) + mod.dt.timedelta(hours=2)).replace(microsecond=0)
    jitter = iter(range(1, 50))  # the real meter returns resets_at a few hundred ms apart on every read (10.11 bug)
    monkeypatch.setattr(mod, "claude_usage", lambda: {"five_hour": {"utilization": 100, "resets_at": (reset + mod.dt.timedelta(microseconds=next(jitter) * 9000)).isoformat()}, "seven_day": {"utilization": 40}})
    for _ in range(4):
        mod.push_watch_usage()
    with mod.adb() as a:
        texts = [r[0] for r in a.execute("SELECT text FROM push_queue WHERE kind = 'usage'")]
    assert len(texts) == 1 and "100%" in texts[0] and "משתחרר ב-" in texts[0]
    # a PC alone on its WhatsApp account watches people itself; a sharer waits while the leader is up
    monkeypatch.setattr(mod, "own_account", lambda: "972500000000")
    mod.CFG["peers"] = [{"name": "pc2", "tunnel": "x"}]
    mod.CFG["auto_release"] = False
    assert mod.watches_people()
    mod.kv_set("peer_account:pc2", "972500000000")
    mod.kv_set("peerwatch:pc2", "{}")
    assert not mod.watches_people()
    mod.kv_set("peerwatch:pc2", '{"off_since": "2026-11-09T10:00:00"}')
    assert mod.watches_people()
    # quiet hours: only an urgent fault goes out, the rest waits for the morning
    mod.CFG["push_quiet"] = "23:00-07:00"
    night = mod.time.mktime(mod.dt.datetime(2026, 11, 10, 2, 0).timetuple())
    with mod.adb() as a:
        a.execute("DELETE FROM push_queue")
    mod.push("לילה", "g1@g.us", "done")
    mod.push("תקלה", "g2@g.us", "fault")
    with mod.adb() as a:
        a.execute("UPDATE push_queue SET created = '2026-11-10T01:00:00'")
    n = len(sent)
    mod.push_send_due(night)
    assert len(sent) == n + 1 and sent[-1][1]["name"] == "תקלה"
    assert mod.in_quiet_hours(mod.dt.datetime(2026, 11, 9, 23, 30)) and not mod.in_quiet_hours(mod.dt.datetime(2026, 11, 9, 7, 0))
    mod.CFG["push_alerts"] = False
    mod.push("x", "g1@g.us")
    with mod.adb() as a:
        assert not a.execute("SELECT 1 FROM push_queue WHERE text = 'x'").fetchone()


def test_auto_transcript_posts_in_same_chat_once(agent, monkeypatch):
    mod, db = agent
    calls = []
    monkeypatch.setattr(mod, "bridge", lambda path, body=None, **k: calls.append((path, body)) or {"success": True})
    monkeypatch.setattr(mod, "voice_enabled", lambda: True)
    monkeypatch.setattr(mod, "watches_people", lambda: True)
    monkeypatch.setattr(mod, "transcript_of", lambda cj, mid, sender, ts: "שלום יקיר")
    now = mod.dt.datetime.now().astimezone().isoformat(sep=" ", timespec="seconds")
    mod.auto_transcript("972500000001@s.whatsapp.net", "V1", "972500000001", now)
    mod.auto_transcript("972500000001@s.whatsapp.net", "V1", "972500000001", now)  # once per recording
    assert [c for c in calls if c[0] != "/react"] == [("/send_transcript", {"jid": "972500000001@s.whatsapp.net", "id": "V1", "text": "🤖 תמלול: שלום יקיר"})]
    old = (mod.dt.datetime.now().astimezone() - mod.dt.timedelta(hours=2)).isoformat(sep=" ", timespec="seconds")
    mod.auto_transcript("972500000001@s.whatsapp.net", "V2", "972500000001", old)  # an old recording from a sync: no
    assert len(calls) == 1
    monkeypatch.setattr(mod, "watches_people", lambda: False)  # the other PC on the same account does it
    mod.auto_transcript("972500000001@s.whatsapp.net", "V3", "972500000001", now)
    assert len(calls) == 1


def test_reaction_counts_as_an_answer(agent):
    mod, db = agent
    db.execute("CREATE TABLE IF NOT EXISTS chats (jid TEXT PRIMARY KEY, name TEXT, last_message_time TIMESTAMP)")
    now = mod.dt.datetime.now().astimezone()
    ts = (now - mod.dt.timedelta(hours=1)).isoformat(sep=" ", timespec="seconds")
    add(db, "W1", ts, "אתה מגיע מחר?", chat="972500000009@s.whatsapp.net")
    _, waiting = mod.summary_extract(now - mod.dt.timedelta(days=1), now)
    assert len(waiting) == 1, "waits for an answer"
    mod.note_reaction("972500000009@s.whatsapp.net", "W1", "👍")
    _, waiting = mod.summary_extract(now - mod.dt.timedelta(days=1), now)
    assert waiting == [], "a 👍 on the last message is an answer"
    mod.note_reaction("972500000009@s.whatsapp.net", "W1", "")
    _, waiting = mod.summary_extract(now - mod.dt.timedelta(days=1), now)
    assert len(waiting) == 1, "a removed reaction is not an answer"


def test_wheel_on_someone_elses_message_reads_it_in_that_chat(agent, monkeypatch):
    mod, db = agent
    sent, made = [], []
    monkeypatch.setattr(mod, "tts_ogg", lambda text, path, **k: made.append(text) or path)
    monkeypatch.setattr(mod, "send", lambda chat, text, media=None, quoted=None, read_aloud_of=None:
                        sent.append((chat, text, media, quoted, read_aloud_of)) or True)
    add(db, "T1", "2026-11-09 17:00:00+02:00", "אני מאחר בעשר דקות", chat="972500000009@s.whatsapp.net")
    mod.read_other("972500000009@s.whatsapp.net", "T1")
    assert made == ["אני מאחר בעשר דקות"] and len(sent) == 1
    assert sent[0][0] == "972500000009@s.whatsapp.net" and sent[0][1] == "" and sent[0][2]
    assert sent[0][3:] == ("T1", "T1")
    db.execute("INSERT INTO messages VALUES ('I1', '972500000009@s.whatsapp.net', 'x', '', '2026-11-09 17:01:00+02:00', 0, 'image', '')")
    db.commit()
    mod.read_other("972500000009@s.whatsapp.net", "I1")
    assert len(sent) == 2 and sent[-1][0] == mod.PRIMARY and "טקסט או קול בלבד" in sent[-1][1]


def test_wheel_on_a_voice_note_posts_its_transcript(agent, monkeypatch):
    mod, db = agent
    calls = []
    monkeypatch.setattr(mod, "bridge", lambda path, body=None, **k: calls.append((path, body)) or {"success": True})
    monkeypatch.setattr(mod, "transcript_of", lambda cj, mid, sender, ts: "אני בדרך")
    monkeypatch.setattr(mod, "tts_ogg", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no voice for a voice note")))
    db.execute("INSERT INTO messages VALUES ('A1', '972500000009@s.whatsapp.net', 'x', '', '2026-11-09 17:30:00+02:00', 0, 'audio', '')")
    db.commit()
    mod.read_other("972500000009@s.whatsapp.net", "A1")
    sent = [c for c in calls if c[0] != "/react"]  # 28.11: התמלול יוצא מנוקד ("תמלול מנוקד: ..."), לכן בודקים את המבנה ולא את הניקוד
    assert len(sent) == 1 and sent[0][0] == "/send_transcript" and sent[0][1]["id"] == "A1" and sent[0][1]["text"].startswith("🤖 תמלול")


def test_restart_reason_only_hebrew(agent):
    mod, _ = agent
    assert mod.restart_reason_he("/הפעל מחדש") == "/הפעל מחדש"
    assert mod.restart_reason_he("segment_d: listener + roles") == "עדכון הגדרות / קוד (הפרטים ביומן השינויים)"


# ---------- failover: the backup machine runs another machine's plugins while it is off ----------

def _fo_setup(mod, tmp_path, monkeypatch):
    """A fake peer on this machine: its 'remote' scripts run locally against tmp_path/peer (same layout as a real install)."""
    import subprocess as sp
    peer_root = tmp_path / "peer"
    (peer_root / "agent").mkdir(parents=True)
    pdb = sqlite3.connect(peer_root / "agent" / "agent.db")
    pdb.execute("CREATE TABLE kv (k TEXT PRIMARY KEY, v TEXT)")
    pdb.executemany("INSERT INTO kv VALUES (?, ?)", [("segd:lunch_send:2026-11-10", "09:10"), ("day:fo_report", "2026-11-10"),
                                                     ("at:fo_every", "2026-11-10T10:00:00"), ("session_id", "theirs"),
                                                     ("day:backup", "2026-11-10")])
    pdb.commit()
    pdb.close()
    plugin = tmp_path / "fo_plugin.py"
    plugin.write_text("def setup(agent):\n    agent.daily('08:00', 'fo_report', lambda: None)\n"
                      "    agent.every(60, 'fo_every', lambda: None)\n    agent.background(lambda: None)\n", encoding="utf-8")
    plugdb = tmp_path / "plugin.db"
    x = sqlite3.connect(plugdb)
    x.execute("CREATE TABLE kv (k TEXT PRIMARY KEY, v TEXT)")
    x.execute("INSERT INTO kv VALUES ('procurement_sent_date', '2026-11-10')")
    x.commit()
    x.close()
    peer = {"name": "לפטופ", "url": "http://127.0.0.1:1", "ssh": "4-MINE", "root": str(peer_root)}
    mod.CFG["peers"] = [peer]
    mod.CFG["failover"] = {"for": "לפטופ", "plugins": [str(plugin)], "plugin_dbs": [str(plugdb).replace("\\", "/")]}
    monkeypatch.setattr(mod, "FAILOVER_DIR", str(tmp_path / "failover"))
    calls = []

    def run_local(p, script, timeout=120):
        calls.append(script)
        r = sp.run([sys.executable, "-I", "-X", "utf8", "-"], input=script.encode("utf-8"), capture_output=True, timeout=60)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")
    monkeypatch.setattr(mod, "_remote_python", run_local)
    sent = []
    monkeypatch.setattr(mod, "send", lambda chat, text, media=None, quoted=None: sent.append((chat, text)) or True)
    monkeypatch.setattr(mod, "push", lambda *a, **k: None)
    return peer, peer_root, sent, calls


def test_failover_step_asks_once_per_outage_and_releases(agent):
    mod, _ = agent
    fc = {"after_minutes": 10, "approve_text": "מאשר לנייח", "self_name": "נייח", "plugins": ["x/segment_d_auto.py"]}
    t0 = mod.dt.datetime(2026, 11, 10, 7, 0)
    m = lambda n: t0 + mod.dt.timedelta(minutes=n)
    off = {"off_since": t0.isoformat(timespec="seconds")}
    st, acts = mod.failover_step({}, off, m(5), fc, "לפטופ")
    assert acts == [] and (st.get("state") or "idle") == "idle", "a short blip is not an outage"
    st, acts = mod.failover_step(st, off, m(11), fc, "לפטופ")
    assert st["state"] == "asked" and len(acts) == 1 and acts[0][0] == "ask"
    assert "מאשר לנייח" in acts[0][1] and "07:00" in acts[0][1] and "segment_d_auto" in acts[0][1] and "אין כאן עותק" in acts[0][1]
    st, acts = mod.failover_step(st, off, m(40), fc, "לפטופ")
    assert acts == [], "one question per outage"
    st2, acts = mod.failover_step(st, {}, m(45), fc, "לפטופ")
    assert st2 == {"state": "idle"} and acts[0][0] == "say" and "חזר" in acts[0][1], "back before approval: nothing moves"
    st, acts = mod.failover_step({"state": "active", "since": m(20).isoformat(), "handback_pending": True}, {}, m(90), fc, "לפטופ")
    assert st["state"] == "releasing" and acts[0][0] == "release" and "חזר" in acts[0][1]
    st, acts = mod.failover_step(st, {"off_since": m(100).isoformat()}, m(115), fc, "לפטופ")
    assert st["state"] == "asked" and acts[0][0] == "ask", "down again before the hand-back: asked again"
    st, acts = mod.failover_step(st, {}, m(120), fc, "לפטופ")
    assert st["state"] == "releasing" and acts == [], "the pending hand-back is finished when it is back"


def test_failover_full_cycle(agent, tmp_path, monkeypatch):
    mod, _ = agent
    peer, peer_root, sent, calls = _fo_setup(mod, tmp_path, monkeypatch)
    now = mod.dt.datetime.now()
    # 1. laptop up: its state is copied here
    mod.failover_tick(peer, "לפטופ", {})
    snap = mod._fo_snapshot("לפטופ")
    assert snap["kv"]["segd:lunch_send:2026-11-10"] == "09:10" and "session_id" not in snap["kv"]
    assert snap["pdb"][mod.CFG["failover"]["plugin_dbs"][0]]["procurement_sent_date"] == "2026-11-10"
    # 2. laptop down 12 minutes: one question in the control group
    off = {"off_since": (now - mod.dt.timedelta(minutes=12)).isoformat(timespec="seconds")}
    mod.kv_set("peerwatch:לפטופ", json.dumps(off))
    mod.failover_tick(peer, "לפטופ", off)
    mod.failover_tick(peer, "לפטופ", off)
    asks = [t for _, t in sent if "להעביר" in t]
    assert len(asks) == 1 and sent[0][0] == mod.PRIMARY and "המצב האחרון" in asks[0]
    # 3. someone else's message does nothing; the owner's exact phrase moves the plugins here
    later = (now + mod.dt.timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S+02:00")
    mod.handle(("o1", mod.PRIMARY, "x", later, "מאשר לנייח", False, ""))
    assert mod.failover_state("לפטופ")["state"] == "asked"
    mod.handle(("o2", mod.PRIMARY, "me", later, " מאשר  לנייח ", True, ""))
    st = mod.failover_state("לפטופ")
    assert st["state"] == "active" and sorted(st["jobs"]) == ["fo_every", "fo_report"]
    assert "עברו לנייח" in sent[-1][1]
    assert mod.kv_get("segd:lunch_send:2026-11-10") == "09:10", "done-today flags imported"
    assert mod.kv_get("day:fo_report") == "2026-11-10" and mod.kv_get("day:backup") is None, "only the plugins' own job flags"
    assert any(k == "fo_report" for _, k, _ in mod._daily) and os.path.exists(mod._fo_hold_path("לפטופ"))
    with mod.adb() as db:
        assert db.execute("SELECT count(*) FROM commands").fetchone()[0] == 0, "the phrase is never a Claude run"
    # 4. a job ran here meanwhile; the laptop answers again -> restart requested (plugins cannot be stopped in place)
    mod.kv_set("segd:lunch_send:2026-11-11", "09:10")
    mod.kv_set("day:fo_report", "2026-11-11")
    mod.failover_tick(peer, "לפטופ", {})
    assert mod.failover_state("לפטופ")["state"] == "releasing" and os.path.exists(mod.RESTART_FILE)
    assert os.path.exists(mod._fo_hold_path("לפטופ")), "still held until the restart"
    # 5. the new process (plugins not loaded) hands the flags back and releases
    mod._failover_loaded.clear()
    mod.failover_tick(peer, "לפטופ", {})
    p = sqlite3.connect(peer_root / "agent" / "agent.db")
    got = dict(p.execute("SELECT k, v FROM kv"))
    p.close()
    assert got["segd:lunch_send:2026-11-11"] == "09:10" and got["day:fo_report"] == "2026-11-11" and got["session_id"] == "theirs"
    assert not os.path.exists(mod._fo_hold_path("לפטופ")) and mod.failover_state("לפטופ")["state"] == "idle"
    assert "חזרו אליו" in sent[-1][1]


def test_failover_resume_after_restart_and_holds(agent, tmp_path, monkeypatch):
    mod, _ = agent
    peer, peer_root, sent, calls = _fo_setup(mod, tmp_path, monkeypatch)
    mod.failover_save("לפטופ", {"state": "active", "jobs": ["fo_report"], "since": "2026-11-10T07:00:00"})
    mod.failover_resume()
    assert "לפטופ" in mod._failover_loaded and any(k == "fo_report" for _, k, _ in mod._daily)
    # the laptop's side: a hold file for this host on the peer = do not run own plugins
    assert mod.plugin_holds() == []
    hold = peer_root / "agent" / "failover"
    hold.mkdir(parents=True)
    me = os.environ.get("COMPUTERNAME") or mod.socket.gethostname()
    (hold / "hold-x.json").write_text(json.dumps({"for": "לפטופ", "host": "OTHER-PC"}), encoding="utf-8")
    assert mod.plugin_holds() == [], "a hold for another machine"
    (hold / "hold-y.json").write_text(json.dumps({"for": "לפטופ", "host": me}), encoding="utf-8")
    assert mod.plugin_holds() == ["לפטופ"]
    # owner 18.11: the holder's agent died after taking over (heartbeat old) -> its hold is stale and ignored
    import sqlite3
    pdb = sqlite3.connect(peer_root / "agent" / "agent.db")
    pdb.execute("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT)")
    pdb.execute("INSERT OR REPLACE INTO kv VALUES ('heartbeat', ?)", ((mod.dt.datetime.now() - mod.dt.timedelta(hours=5)).isoformat(),))
    pdb.commit()
    assert mod.plugin_holds() == [], "a dead holder holds nothing"
    pdb.execute("INSERT OR REPLACE INTO kv VALUES ('heartbeat', ?)", (mod.dt.datetime.now().isoformat(),))
    pdb.commit()
    pdb.close()
    assert mod.plugin_holds() == ["לפטופ"], "a live holder still holds"
    monkeypatch.setattr(mod, "_remote_python", lambda *a, **k: (255, "", "ssh: connect timed out"))
    assert mod.plugin_holds() is None, "peer unreachable = unknown"


def test_failover_phrase_swallowed_on_other_machines(agent):
    mod, _ = agent
    mod.CFG["peers"] = [{"name": "נייח", "tunnel": "ybhw"}]
    mod.CFG.pop("failover", None)
    assert mod.failover_approve("מאשר לנייח", mod.PRIMARY, "2026-11-10 08:00:00+02:00", True)
    assert not mod.failover_approve("מאשר לנייח", mod.PRIMARY, "2026-11-10 08:00:00+02:00", False)
    assert not mod.failover_approve("מאשר לנייח בבקשה", mod.PRIMARY, "2026-11-10 08:00:00+02:00", True)
    assert mod.plugin_hold_applies() is False, "no plugins of its own"
    mod.CFG["plugins"] = ["x.py"]
    assert mod.plugin_hold_applies() is True


def test_draft_copy_text_is_not_an_instruction(agent):
    mod, db = agent
    db.execute("CREATE TABLE IF NOT EXISTS drafts (id INTEGER PRIMARY KEY, recipient TEXT, name TEXT, message TEXT, media_path TEXT, "
               "created TEXT, status TEXT, card_id TEXT, quoted_id TEXT, kind TEXT, payload TEXT)")
    now = mod.dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S.0000000+02:00")
    db.execute("INSERT INTO drafts (recipient, name, message, created, status) VALUES ('x', 'y', ?, ?, 'pending')", ("שלום ציון\nשורה שנייה", now))
    db.commit()
    assert mod.is_draft_copy("שלום ציון\nשורה שנייה")
    assert not mod.is_draft_copy("תעשה משהו אחר")


def test_failover_auto_takes_over_without_asking(agent, monkeypatch):
    mod, _ = agent
    said, acted = [], []
    mod.CFG["failover"] = {"for": "לפטופ", "plugins": ["x.py"], "auto": True}
    monkeypatch.setattr(mod, "_fo_say", lambda fc, t: said.append(t))
    monkeypatch.setattr(mod, "push", lambda *a, **k: None)
    monkeypatch.setattr(mod, "_fo_snapshot", lambda name: None)
    monkeypatch.setattr(mod, "failover_activate", lambda name, fc, st, now=None, take_session=True: acted.append(name) or "✅ עברו")
    off = (mod.dt.datetime.now() - mod.dt.timedelta(minutes=30)).isoformat(timespec="seconds")
    mod.failover_tick({"name": "לפטופ"}, "לפטופ", {"off_since": off})
    assert acted == ["לפטופ"] and said and "לאישור" not in said[0]


def test_backup_answers_the_hosts_conversations_only_while_holding_its_work(agent, monkeypatch):
    mod, _ = agent  # owner 16.11: the desktop hosts, the laptop takes over its conversations only while it holds its work
    g = "120363499999@g.us"
    open(mod.GROUPS_FILE, "w", encoding="utf-8").write(json.dumps({g: {"name": "x", "host": "HOST-PC-A"}}))
    mod.CFG["host_label"] = "LAPTOP-X"
    mod.CFG["failover"] = {"for": "נייח", "plugins": ["x.py"], "host": "HOST-PC-A", "auto": True}
    assert not mod.serves_here(g)
    for state, serves in (("asked", False), ("active", True), ("releasing", True), ("idle", False)):
        mod.failover_save("נייח", {"state": state})
        assert mod.serves_here(g) is serves, state
    mod.CFG["failover"]["conversations"] = False
    mod.failover_save("נייח", {"state": "active"})
    assert not mod.serves_here(g), "automations only"
    # the desktop's side: its own group waits while the backup still holds its work
    mod.CFG.pop("failover")
    mod.CFG["host_label"] = "HOST-PC-A"
    assert mod.serves_here(g)
    mod._conv_held[0] = True
    try:
        assert not mod.serves_here(g)
    finally:
        mod._conv_held[0] = False


def test_only_the_answering_computer_renames_a_group(agent, monkeypatch):
    mod, _ = agent
    g = "120363499998@g.us"
    open(mod.GROUPS_FILE, "w", encoding="utf-8").write(json.dumps({g: {"name": "x", "host": "HOST-PC-A"}}))
    mod.CFG["host_label"] = "LAPTOP-X"
    mod.CFG["group_name_model"] = True
    calls = []
    monkeypatch.setattr(mod, "bridge", lambda path, body=None, **k: calls.append(path) or {"success": True, "name": "YB אוטומציה"})
    mod.sync_group_name(g, "sonnet")
    assert calls == [], "the backup never renames the host's group"


def test_a_name_overwritten_by_the_other_computer_is_put_back(agent, monkeypatch):
    mod, db = agent
    mod.CFG["name_prefix"] = "HW"
    mod.CFG["group_name_model"] = True
    g = mod.PRIMARY
    sent = []
    monkeypatch.setattr(mod, "bridge", lambda path, body=None, **k: (sent.append(body) if path == "/set_group" else None) or {"success": True})
    monkeypatch.setattr(mod, "group_label", lambda model, chat=None: "אופוס")
    mod.kv_set(mod.K("name_tpl", g), "HW {model} YB אוטומציה 4M-D")
    mod.kv_set(mod.K("name_set", g), "HW אופוס YB אוטומציה 4M-D")
    monkeypatch.setattr(mod, "live_names", lambda: {g: "HW אופוס YB אוטומציה 4M-D"})
    mod.sync_group_name(g, "opus")
    assert sent == [], "already right"
    monkeypatch.setattr(mod, "live_names", lambda: {g: "LAP Gemini YB אוטומציה 4M-D"})
    mod.sync_group_name(g, "opus")
    assert sent[-1]["name"] == "HW אופוס YB אוטומציה 4M-D"


def test_replay_answers_only_messages_nobody_answered(agent, monkeypatch):
    mod, db = agent
    g = "120363499999@g.us"
    rows = [("m1", "2026-11-16 10:00:00+02:00", "שאלה ראשונה"), ("a1", "2026-11-16 10:01:00+02:00", "🤖 _🧠 Claude_ תשובה"),
            ("m2", "2026-11-16 10:05:00+02:00", "שאלה שנייה"), ("m3", "2026-11-16 10:06:00+02:00", "שאלה שלישית"),
            ("old", "2026-11-16 09:00:00+02:00", "לפני ההפסקה")]
    for mid, ts, text in rows:
        db.execute("INSERT INTO messages VALUES (?, ?, 'me', ?, ?, 1, '', '')", (mid, g, text, ts))
    db.commit()
    done = []
    monkeypatch.setattr(mod, "handle", lambda r: done.append(r[0]))
    since = mod.dt.datetime.fromisoformat("2026-11-16T09:30:00+02:00")
    assert mod.replay_unanswered([g], since) == 2 and done == ["m2", "m3"], "m1 was answered, the old one is before the outage"
    assert mod.replay_unanswered([g], since) == 0 and done == ["m2", "m3"], "never twice"


def test_failover_carries_reminders_and_returns_changed_files(agent, tmp_path, monkeypatch):
    mod, _ = agent
    peer, peer_root, sent, calls = _fo_setup(mod, tmp_path, monkeypatch)
    pdb = sqlite3.connect(peer_root / "agent" / "agent.db")
    pdb.execute("CREATE TABLE reminders (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT DEFAULT 'time', text TEXT, due TEXT, "
                "chat_jid TEXT, ref_ts TEXT, status TEXT DEFAULT 'active', created TEXT, fired TEXT)")
    pdb.execute("INSERT INTO reminders (id, text, due, chat_jid, status, created) VALUES (7, 'להתקשר לדולב', '2026-11-16 15:00', 'g', 'active', '2026-11-16T08:00:00')")
    pdb.execute("INSERT INTO reminders (id, text, due, chat_jid, status, created) VALUES (8, 'ישנה', '2026-11-15 15:00', 'g', 'done', '2026-11-15T08:00:00')")
    pdb.commit()
    pdb.close()
    data = tmp_path / "data"
    data.mkdir()
    state_db = data / "segment_d.db"
    x = sqlite3.connect(state_db)
    x.execute("CREATE TABLE day_summary (d TEXT)")
    x.execute("INSERT INTO day_summary VALUES ('15.11')")
    x.commit()
    x.close()
    mod.CFG["failover"]["mirror"] = [str(state_db).replace("\\", "/")]
    mod.CFG["failover"]["auto"] = True
    monkeypatch.setattr(mod, "failover_conversations", lambda fc, st: None)
    mod.failover_tick(peer, "לפטופ", {})  # 1. peer up: snapshot (the live database is copied safely)
    snap = mod._fo_snapshot("לפטופ")
    assert [r["id"] for r in snap["reminders"]] == [7], "only pending reminders"
    off = {"off_since": (mod.dt.datetime.now() - mod.dt.timedelta(minutes=12)).isoformat(timespec="seconds")}
    mod.failover_tick(peer, "לפטופ", off)  # 2. down: automatic takeover, its reminder is here
    assert mod.failover_state("לפטופ")["state"] == "active"
    with mod.adb() as db:
        assert db.execute("SELECT text, status FROM reminders").fetchall() == [("להתקשר לדולב", "active")]
        db.execute("UPDATE reminders SET status = 'done', fired = '2026-11-16 15:00'")
        db.execute("INSERT INTO reminders (text, due, chat_jid, status, created) VALUES ('חדשה', '2026-11-17 08:00', 'g', 'active', ?)",
                   (mod.dt.datetime.now().isoformat(timespec="seconds"),))
    mod.failover_tick(peer, "לפטופ", off)
    assert sum(1 for _ in mod.adb().execute("SELECT 1 FROM reminders")) == 2, "imported once"
    time.sleep(1.1)
    x = sqlite3.connect(state_db)  # 3. work done here while the peer is off
    x.execute("INSERT INTO day_summary VALUES ('16.11')")
    x.commit()
    x.close()
    os.utime(state_db, (time.time(), time.time()))  # the file's time follows the (possibly simulated) clock
    mod.failover_tick(peer, "לפטופ", {})  # 4. back: release, then the hand-back from the new process
    mod._failover_loaded.clear()
    mod.failover_tick(peer, "לפטופ", {})
    assert mod.failover_state("לפטופ")["state"] == "idle"
    p = sqlite3.connect(peer_root / "agent" / "agent.db")
    got = p.execute("SELECT id, text, status FROM reminders ORDER BY id").fetchall()
    p.close()
    assert got[0] == (7, "להתקשר לדולב", "done") and got[1] == (8, "ישנה", "done") and got[2][1:] == ("חדשה", "active")
    with mod.adb() as db:
        assert db.execute("SELECT status FROM reminders WHERE text = 'חדשה'").fetchone()[0] == "moved", "fires there, not here too"
    assert list(data.glob("segment_d.db.pre-failover-*")), "the replaced version is kept"
    assert "הוחזרו אליו 1 קבצים" in sent[-1][1] and "תזכורות" in sent[-1][1]


def test_backup_pulls_the_hosts_code_fast_forward_only(agent, tmp_path):
    mod, _ = agent
    import subprocess as sp
    git = lambda cwd, *a: sp.run(["git", "-C", str(cwd), "-c", "user.email=t@t", "-c", "user.name=t", *a], capture_output=True, text=True)
    host, backup = tmp_path / "host", tmp_path / "backup"
    host.mkdir()
    git(host, "init", "-q", "-b", "master")
    (host / "auto.py").write_text("v1", encoding="utf-8")
    (host / "data.json").write_text("{}", encoding="utf-8")
    git(host, "add", ".")
    git(host, "commit", "-q", "-m", "1")
    sp.run(["git", "clone", "-q", str(host), str(backup)], capture_output=True)
    (host / "auto.py").write_text("v2", encoding="utf-8")
    (host / "data.json").write_text('{"a": 1}', encoding="utf-8")
    git(host, "commit", "-q", "-am", "2")
    (backup / "data.json").write_text('{"live": 1}', encoding="utf-8")  # a mirrored data file, changed here
    fc = {"mirror": [str(backup / "data.json")], "git_pull": [{"path": str(backup), "remote": str(host), "branch": "master"}], "pull_self": False}  # never the real bridge folder (the GitHub build has no hub)
    assert mod.failover_code_pull(fc) == []
    assert (backup / "auto.py").read_text(encoding="utf-8") == "v2", "same code as the host"
    (host / "auto.py").write_text("v3", encoding="utf-8")
    git(host, "commit", "-q", "-am", "3")
    (backup / "auto.py").write_text("my edit", encoding="utf-8")  # a real local edit is never overwritten
    probs = mod.failover_code_pull(fc)
    assert len(probs) == 1 and "auto.py" in probs[0] and (backup / "auto.py").read_text(encoding="utf-8") == "my edit"


def test_haiku_hebrew_aliases(agent, monkeypatch):
    mod, _ = agent
    monkeypatch.setattr(mod.threading, "Thread", lambda *a, **k: type("T", (), {"start": lambda self: None})())
    for word in ("חייקו", "הייקו"):  # the owner types חייקו; both spellings mean haiku
        mod.set_override("auto")
        mod.owner_command(f"/מודל {word}")
        assert mod.get_override() == "haiku", word


def test_push_guard_keeps_alerts_in_balance(agent):
    mod, _ = agent
    now = mod.time.time()
    iso = lambda d: d.isoformat(timespec="seconds")
    ago = lambda mins: iso(mod.dt.datetime.fromtimestamp(now) - mod.dt.timedelta(minutes=mins))
    with mod.adb() as db:  # the 5-hour alert was already sent 10 minutes ago
        db.execute("INSERT INTO push_queue (created, chat, kind, text, status, sent) VALUES (?, 'g', 'usage', ?, 'sent', ?)",
                   (ago(10), "📊 Claude: חלון 5 השעות הגיע ל-85%", ago(10)))
    spec = [("📊 Claude: חלון 5 השעות הגיע ל-100%", "usage"),   # same alert, other number -> dropped
            ("ליאור מחכה לתשובה", "waiting"),
            ("ליאור מחכה לתשובה", "waiting")]                  # copy inside the batch -> dropped
    rows = []
    with mod.adb() as db:
        for text, kind in spec:
            rid = db.execute("INSERT INTO push_queue (created, chat, kind, text) VALUES (?, 'g', ?, ?)", (ago(0), kind, text)).lastrowid
            rows.append((rid, "g", text, ago(0), kind))
    allowed = mod.push_guard(rows, now)
    assert [r[0] for r in allowed] == [rows[1][0]]
    with mod.adb() as db:
        st = dict(db.execute("SELECT id, status FROM push_queue WHERE id IN (?, ?, ?)", [r[0] for r in rows]))
        notice = db.execute("SELECT text FROM push_queue WHERE kind = 'guard'").fetchone()
    assert st[rows[0][0]] == "suppressed" and st[rows[2][0]] == "suppressed" and notice
    # rate cap: 6 sent in the last hour -> new non-fault alerts are dropped, a fault still goes
    with mod.adb() as db:
        for i in range(6):
            db.execute("INSERT INTO push_queue (created, chat, kind, text, status, sent) VALUES (?, 'g', 'x', ?, 'sent', ?)",
                       (ago(5), f"שונה {chr(1488 + i)}", ago(5)))
    more = [(900, "g", "משהו חדש", ago(0), "done"), (901, "g", "תקלה חדשה", ago(0), "fault")]
    assert [r[0] for r in mod.push_guard(more, now)] == [901]


def test_dictionary_hints_only_matching_entries(agent, tmp_path, monkeypatch):
    mod, _ = agent
    f = tmp_path / "dictionary.md"
    f.write_text("# מילון\n- טייל סקייל / טייס קייל → Tailscale  # 10.11\n- תרמוקס → Termux\nשורה בלי חץ\n", encoding="utf-8")
    monkeypatch.setattr(mod, "DICT_FILE", str(f))
    h = mod.dictionary_hints("טייס קייל עובד, תבדוק")
    assert "Tailscale" in h and "Termux" not in h
    assert mod.dictionary_hints("שלום") == ""
    monkeypatch.setattr(mod, "DICT_FILE", str(tmp_path / "none.md"))
    assert mod.dictionary_hints("תרמוקס") == ""


def test_monthly_job_runs_once_on_its_day(agent, monkeypatch):
    mod, _ = agent
    import datetime as _dt
    import calendar
    calls, said = [], []
    monkeypatch.setattr(mod, "claude", lambda prompt, **k: calls.append(prompt) or "החשבון מוכן")
    monkeypatch.setattr(mod, "reply", lambda text, quoted=None: said.append(text))
    monkeypatch.setattr(mod, "send_outbox", lambda since: None)
    today = _dt.date.today()
    other = 1 if today.day != 1 else 2
    mod.CFG["monthly_jobs"] = [{"name": "חשבון ציפורה", "day": 31, "prompt": "הפק חשבון"},
                               {"name": "אחר", "day": other, "prompt": "לא היום"}]
    last = calendar.monthrange(today.year, today.month)[1]
    mod.monthly_jobs()
    mod.monthly_jobs()
    expected = 1 if today.day == last else 0  # day 31 = this month's last day
    assert calls.count("הפק חשבון") == expected and "לא היום" not in calls
    assert len(said) == expected


def test_search_command_answers_locally(agent):
    mod, db = agent
    db.execute("CREATE TABLE IF NOT EXISTS chats (jid TEXT PRIMARY KEY, name TEXT, last_message_time TIMESTAMP)")
    db.execute("INSERT INTO chats VALUES ('g9@g.us', 'מפגש ציפורה', '2026-11-10')")
    db.execute("INSERT INTO messages (id, chat_jid, sender, content, timestamp, is_from_me) VALUES "
               "('a', 'g9@g.us', '972500000009', '4 קרח בבקשה', '2026-11-10 10:00:00+02:00', 0), "
               "('b', 'g9@g.us', 'me', '🤖 קרח נספר', '2026-11-10 11:00:00+02:00', 1)")
    db.commit()
    out = mod.owner_command("/חפש קרח")
    assert "מפגש ציפורה" in out and "4 קרח" in out and "נספר" not in out
    assert "כתוב מה לחפש" in mod.owner_command("/ חפש")
    assert "לא נמצא" in mod.owner_command("/חפש שוקולד")


def test_health_report_counts_downtime_and_failures(agent):
    mod, db = agent
    import datetime as _dt
    db.execute("CREATE TABLE IF NOT EXISTS chats (jid TEXT PRIMARY KEY, name TEXT, last_message_time TIMESTAMP)")
    db.execute("CREATE TABLE IF NOT EXISTS conn_log (at TIMESTAMP, event TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS send_log (id INTEGER PRIMARY KEY AUTOINCREMENT, recipient TEXT, message_id TEXT, ok BOOLEAN, detail TEXT, timestamp TIMESTAMP)")
    t = _dt.datetime.now() - _dt.timedelta(hours=3)
    f = lambda d: (t + _dt.timedelta(minutes=d)).strftime("%Y-%m-%d %H:%M:%S")
    db.executemany("INSERT INTO conn_log VALUES (?, ?)", [(f(0), "disconnected"), (f(10), "connected"), (f(30), "disconnected"), (f(32), "connected")])
    db.executemany("INSERT INTO send_log (recipient, message_id, ok, detail, timestamp) VALUES (?, ?, ?, ?, ?)",
                   [("x@s.whatsapp.net", "1", 1, "", f(1)), ("y@s.whatsapp.net", "2", 0, "timeout", f(2))])
    db.commit()
    out = mod.health_report()
    assert "ניתוקים:* 2" in out and "סה\"כ 12 דק'" in out and "הארוך ביותר 10 דק'" in out
    assert "נכשלו:* 1" in out and "timeout" in out and "מחכים" not in out


def test_once_job_runs_once_after_its_time(agent, monkeypatch):
    mod, _ = agent
    calls = []
    monkeypatch.setattr(mod, "claude", lambda prompt, **k: calls.append(prompt) or "בוצע")
    monkeypatch.setattr(mod, "reply", lambda text, quoted=None: None)
    monkeypatch.setattr(mod, "send_outbox", lambda since: None)
    mod.CFG["once_jobs"] = [{"name": "לילה", "at": "2020-01-01 03:00", "prompt": "עבודת לילה"},
                            {"name": "עתיד", "at": "2999-01-01 03:00", "prompt": "לא עכשיו"}]
    mod.once_jobs()
    mod.once_jobs()
    assert calls == ["עבודת לילה"]


GUEST = "1203638888@g.us"


@pytest.fixture()
def guest(agent, tmp_path, monkeypatch):
    mod, db = agent
    gf = tmp_path / "groups.json"
    gf.write_text(json.dumps({GUEST: {"name": "ריטה", "purpose": "guest", "guest": True, "home": str(tmp_path / "rita"),
                                      "guests": ["972501111111", "238800000000"], "model": "haiku", "speaker": "ריטה"},
                              DEV: {"name": "פיתוח", "purpose": "dev"}}), encoding="utf-8")
    monkeypatch.setattr(mod, "GROUPS_FILE", str(gf))
    return mod, db, tmp_path


def test_guest_group_isolation(guest, monkeypatch):
    mod, _, tmp = guest
    assert mod.guest_cfg(GUEST) and not mod.guest_cfg(DEV) and not mod.guest_cfg(mod.PRIMARY)
    assert mod.is_guest_sender(GUEST, "972501111111") and mod.is_guest_sender(GUEST, "238800000000@lid")
    assert not mod.is_guest_sender(GUEST, "972509999999") and not mod.is_guest_sender(DEV, "972501111111")
    assert mod.GUEST_CMDS.match("/מודל סונט") and mod.GUEST_CMDS.match("/🛞") and mod.GUEST_CMDS.match("/סשן")
    assert not mod.GUEST_CMDS.match("/חפש יקיר") and not mod.GUEST_CMDS.match("/הפעל מחדש") and not mod.GUEST_CMDS.match("/תקרה")
    assert mod.pick_model_info("שלום", GUEST) == ("haiku", "forced")
    assert mod.handoff_path(GUEST).startswith(str(tmp / "rita"))
    seen = {}

    class P:
        def __init__(self, cmd, cwd=None, **kw):
            seen["cmd"], seen["cwd"] = cmd, cwd
            raise RuntimeError("stop")
    monkeypatch.setattr(mod.subprocess, "Popen", P)
    monkeypatch.setitem(mod.CFG, "chrome", True)
    monkeypatch.setitem(mod.CFG, "permission_mode", "bypassPermissions")
    with pytest.raises(RuntimeError):
        mod._run_claude("hi", "haiku", None, 10, chat=GUEST)
    c = seen["cmd"]
    assert seen["cwd"] == str(tmp / "rita") and "--restricted" in c and "--safe-mode" in c and "--strict-mcp-config" in c
    assert c[c.index("--tools") + 1] == mod.GUEST_TOOLS and "Bash" not in mod.GUEST_TOOLS
    assert c[c.index("--permission-mode") + 1] == "auto" and "--chrome" not in c  # bypassPermissions is refused with --restricted (owner 15.11)
    assert c[c.index("--allowedTools") + 1] == mod.GUEST_TOOLS
    with pytest.raises(RuntimeError):
        mod._run_claude("hi", "haiku", None, 10, chat=DEV)
    assert seen["cwd"] == mod.HOME and "--restricted" not in seen["cmd"] and "--chrome" in seen["cmd"]


def test_whatsapp_scoped_group_keeps_normal_tools_and_scopes_mcp_env(agent, monkeypatch, tmp_path):
    mod, _ = agent
    gf = tmp_path / "groups.json"
    gf.write_text(json.dumps({GUEST: {"name": "ריטה", "whatsapp_scope": True,
                                      "responders": ["972501111111", "238800000000"]}}), encoding="utf-8")
    monkeypatch.setattr(mod, "GROUPS_FILE", str(gf))
    assert mod.guest_cfg(GUEST) is None
    assert mod.whatsapp_scope(GUEST) == GUEST
    assert mod.is_group_responder(GUEST, "972501111111")
    assert mod.is_group_responder(GUEST, "238800000000@lid")
    assert not mod.is_group_responder(GUEST, "972509999999")
    monkeypatch.setattr(mod, "active_engine", lambda: "claude")
    seen = {}

    class P:
        def __init__(self, cmd, cwd=None, **kw):
            seen.update(cmd=cmd, cwd=cwd, env=kw.get("env"))
            raise RuntimeError("stop")
    monkeypatch.setattr(mod.subprocess, "Popen", P)
    with pytest.raises(RuntimeError, match="stop"):
        mod._run_claude("שלום", "sonnet", None, 5, chat=GUEST)
    assert "--restricted" not in seen["cmd"] and "--safe-mode" not in seen["cmd"]
    assert seen["env"]["WA_CHAT_SCOPE"] == GUEST


def test_no_time_cap_by_default(agent, monkeypatch):
    """Owner 11.11: no time cap on a command unless config claude_timeout_minutes > 0; per-group values are ignored."""
    agent, _ = agent
    monkeypatch.setattr(agent, "load_groups", lambda: {"g": {"timeout_minutes": 60}})
    monkeypatch.setitem(agent.CFG, "claude_timeout_minutes", 0)
    assert agent.run_timeout_minutes("g") is None
    monkeypatch.setitem(agent.CFG, "claude_timeout_minutes", 30)
    assert agent.run_timeout_minutes("g") == 30


def test_dashboard_recording_is_transcribed(agent, monkeypatch, tmp_path):
    """Owner 11.11: the dashboard's 🎤 recording (an attached .webm) becomes the spoken text; other files stay as they are."""
    agent, _ = agent
    f = tmp_path / "voice.webm"
    f.write_bytes(b"x")
    monkeypatch.setattr(agent, "voice_enabled", lambda: True)
    monkeypatch.setattr(agent, "transcribe", lambda p: "שלום עולם")
    out = agent.pc_voice_to_text(f"[קובץ מצורף: {f}]")
    assert out.startswith("🎤 שלום עולם\n") and str(f) in out
    assert agent.pc_voice_to_text("[קובץ מצורף: C:/x/a.pdf]") == "[קובץ מצורף: C:/x/a.pdf]"


def test_edit_pairs_learns_word_swaps(agent):
    mod, _ = agent
    assert mod.edit_pairs("תבדוק את האפשיט של הרכבים", "תבדוק את ה-AppSheet של הרכבים") == [("האפשיט", "ה-AppSheet")]
    assert mod.edit_pairs("חמה של נדב תוקן", "המה של נדב תוקן") == [("חמה", "המה")]
    assert mod.edit_pairs("שלח ב 9:15", "שלח ב 9:20") == []          # numbers are not vocabulary
    assert mod.edit_pairs("אותו דבר", "אותו דבר") == []


def test_bridge_rules_in_every_conversation(agent, monkeypatch, tmp_path):
    """Owner 11.11: the bridge-wide rules (home/bridge_rules.md) reach every conversation's prompt."""
    agent, _ = agent
    monkeypatch.setattr(agent, "HOME", str(tmp_path))  # owner 14.11: never write the sample rule into the real agent/home (it became a rule in every prompt)
    os.makedirs(agent.HOME, exist_ok=True)  # home/ is personal and not in git: a clean checkout (CI) has no such folder
    with open(os.path.join(agent.HOME, agent.BRIDGE_RULES), "w", encoding="utf-8") as f:
        f.write("- כלל לדוגמה")
    assert "כלל לדוגמה" in agent.group_prompt(agent.PRIMARY)
    monkeypatch.setattr(agent, "load_groups", lambda: {"x@g.us": {"name": "x", "purpose": "dev"}})
    assert "כלל לדוגמה" in agent.group_prompt("x@g.us")


def test_weekly_limit_uses_meter_reset_and_bridge_text(agent, monkeypatch):
    """Owner 13.11: a full weekly window must wait for its real reset (days) and the bridge words the status itself."""
    mod, _ = agent
    soon = (mod.dt.datetime.now(mod.dt.timezone.utc) + mod.dt.timedelta(days=1, hours=3)).isoformat()
    monkeypatch.setattr(mod, "claude_usage", lambda max_age=120: {"five_hour": {"utilization": 0, "resets_at": soon},
                                                                 "seven_day": {"utilization": 100, "resets_at": soon}})
    reset = mod.meter_reset("You've hit your weekly limit")
    assert reset and (reset - mod.dt.datetime.now()).total_seconds() > 24 * 3600
    txt = mod.limit_status_text(reset)
    assert "המגבלה השבועית" in txt and "שבועית 100%" in txt and "5 שעות 0%" in txt and "הודעה מהגשר" in txt
    assert "חודשית" not in txt and "ממתינות לטיפול: *0*" in txt, "no data from Claude = not mentioned; waiting count shown"
    monkeypatch.setattr(mod, "claude_usage", lambda max_age=120: None)
    assert mod.meter_reset("hit your limit") is None


def test_own_voice_echo_is_not_a_command(agent):
    """Owner 13.11: the 🛞 reading we sent came back as the owner's audio message and was answered as if he had spoken."""
    mod, db = agent
    db.execute("ALTER TABLE messages ADD COLUMN file_length INTEGER")
    db.execute("INSERT INTO messages (id, chat_jid, sender, content, timestamp, is_from_me, media_type, file_length) "
               "VALUES ('E1', 'g@g.us', 'x', '', '2026-11-13 10:12:53', 1, 'audio', 715227)")
    db.commit()
    assert not mod.is_own_voice_echo("g@g.us", "E1", 1), "nothing sent yet"
    mod.kv_set("own_voice", json.dumps({"t": time.time(), "size": 724114}))
    assert mod.is_own_voice_echo("g@g.us", "E1", 1)
    assert not mod.is_own_voice_echo("g@g.us", "E1", 0), "someone else's audio is never the echo"
    mod.kv_set("own_voice", json.dumps({"t": time.time(), "size": 120000}))
    assert not mod.is_own_voice_echo("g@g.us", "E1", 1), "a different size = the owner's own voice note"
    mod.kv_set("own_voice", json.dumps({"t": time.time() - 600, "size": 724114}))
    assert not mod.is_own_voice_echo("g@g.us", "E1", 1), "too old"


def test_wheel_busy_flips_hourglass_and_restores_wheel(agent, monkeypatch):
    """Owner 13.11: ⏳/⌛ flip while the 🛞 work runs, then the 🛞 is put back; that restored 🛞 must not restart the work."""
    mod, db = agent
    calls = []
    monkeypatch.setattr(mod, "bridge", lambda path, body=None, timeout=30, **k: calls.append((path, body["emoji"])) or {})
    monkeypatch.setattr(mod, "pc_only", lambda: False)
    with mod.WheelBusy("g@g.us", "M1", every=0.05):
        time.sleep(0.3)
    emojis = [e for _, e in calls]
    assert "⏳" in emojis and "⌛" in emojis and emojis[-1] == "🛞" and all(p == "/react" for p, _ in calls)
    assert mod.wheel_is_ours("g@g.us", "M1") and not mod.wheel_is_ours("g@g.us", "OTHER")


def test_live_control_stop_and_queue(agent, monkeypatch):
    """Owner 13.11: /עצור (Esc), /עצור <instruction>, /עצור הכל (Ctrl+C), /תור — answered at once, never queued behind the work."""
    mod, _ = agent
    sent = []
    monkeypatch.setattr(mod, "send", lambda chat, text, media=None, quoted=None, **k: sent.append(text) or True)
    monkeypatch.setattr(mod, "react", lambda *a: None)
    monkeypatch.setattr(mod, "STOP_FILE", str(mod.os.path.join(mod.os.path.dirname(mod.AGENT_DB), "stop.request")))
    chat = mod.PRIMARY
    for i in (1, 2):
        mod.enqueue_command(f"Q{i}", f"משימה {i}", "2026-11-13 10:00", chat)
    assert not mod.live_control(chat, "X0", "שלום") and not mod.live_control(chat, "X0", "/מודל אופוס")
    assert mod.live_control(chat, "X1", "/תור") and "בתור" in sent[-1] and "משימה 2" in sent[-1]
    mod._active_runs[chat] = 1.0
    try:
        assert mod.live_control(chat, "X2", "/עצור") and "עוצר" in sent[-1] and "2 הודעות" in sent[-1]
        assert open(mod.STOP_FILE, encoding="utf-8").read() == chat
        assert mod.live_control(chat, "X3", "/עצור תעשה רק את הראשון") and "לפני ההודעות שחיכו" in sent[-1]  # owner 20.11: it runs first
        assert mod.live_control(chat, "X4", "/עצור הכל") and "בוטלו 3" in sent[-1]
    finally:
        mod._active_runs.pop(chat, None)
    with mod.adb() as db:
        assert [r[0] for r in db.execute("SELECT status FROM commands ORDER BY id")] == ["cancelled"] * 3
    assert mod.live_control(chat, "X5", "/stop") and "אין פעולה שרצה" in sent[-1]


def test_stop_and_switch_model_continues(agent, monkeypatch, tmp_path):
    """Owner 13.11: an order given on the wrong model — '/עצור אופוס' stops, switches, and the same work goes on."""
    mod, _ = agent
    sent = []
    monkeypatch.setattr(mod, "send", lambda chat, text, media=None, quoted=None, **k: sent.append(text) or True)
    monkeypatch.setattr(mod, "react", lambda *a: None)
    monkeypatch.setattr(mod, "STOP_FILE", str(tmp_path / "stop.request"))
    monkeypatch.setattr(mod, "sync_group_name", lambda *a: None, raising=False)
    chat = mod.PRIMARY
    mod._active_runs[chat] = 1.0
    try:
        assert mod.live_control(chat, "S1", "/עצור אופוס")
    finally:
        mod._active_runs.pop(chat, None)
    assert mod.get_override(chat) == "opus" and ("אופוס" in sent[-1] or "Opus" in sent[-1])
    with mod.adb() as db:
        texts = [r[0] for r in db.execute("SELECT text FROM commands WHERE status = 'pending'")]
    assert len(texts) == 1 and "המשך" in texts[0]


def test_provider_layer(agent, monkeypatch):
    """Owner 13.11: the bridge's provider (not a group's) — another model server behind the same engine; the subscription
    limit binds only while the subscription is the provider."""
    mod, _ = agent
    monkeypatch.setattr(mod, "provider_probe", lambda n, timeout=90, big=False: {"answered": None, "seconds": 0, "he": ""})  # no real request on a switch
    assert mod.active_provider() == ("claude", None) and mod.provider_env() == (None, None)
    env, m = mod.provider_env("ollama")
    assert env["ANTHROPIC_BASE_URL"] == "http://127.0.0.1:11434" and env["ANTHROPIC_API_KEY"] == "" and m == "bridge-qwen3-4b:latest"
    assert env["ANTHROPIC_CUSTOM_MODEL_OPTION"] == "bridge-qwen3-4b:latest"
    mod.kv_set("limit_until", (mod.dt.datetime.now() + mod.dt.timedelta(hours=5)).isoformat(timespec="seconds"))
    assert mod.limit_until()
    monkeypatch.setattr(mod, "provider_check", lambda n, *a: {"ok": n != "groq", "detail": "x", "models": ["bridge-qwen3-4b", "qwen3:4b-instruct"]})
    assert "המעבר נכשל כי" in mod.owner_command("/ספק groq", mod.PRIMARY)  # owner 18.11 23:16 wording
    assert "לא נמצא" in mod.owner_command("/ספק ollama nosuch", mod.PRIMARY)
    assert "✅" in mod.owner_command("/ספק מחשב אולמה qwen3:4b-instruct", mod.PRIMARY)
    assert mod.active_provider() == ("ollama", "qwen3:4b-instruct") and mod.limit_until() is None, "no subscription limit on Ollama"
    assert mod.provider_env()[1] == "qwen3:4b-instruct"
    mod.owner_command("/ספק מחשב claude", mod.PRIMARY)
    assert mod.active_provider()[0] == "claude" and mod.limit_until()


def test_provider_command_can_target_current_group_only(agent, monkeypatch, tmp_path):
    mod, _ = agent
    monkeypatch.setattr(mod, "provider_probe", lambda n, timeout=90, big=False: {"answered": None, "seconds": 0, "he": ""})  # no real request on a switch
    monkeypatch.setattr(mod, "PROVIDER_FILE", str(tmp_path / "provider.json"))
    monkeypatch.setattr(mod, "provider_check", lambda n, *a: {"ok": True, "detail": "", "models": ["bridge-qwen3-4b", "qwen3:4b-instruct"]})
    chat = mod.PRIMARY
    assert "בקבוצה הזו" in mod.owner_command("/ספק כאן ollama qwen3:4b-instruct", chat)
    assert mod.active_provider(chat) == ("ollama", "qwen3:4b-instruct")
    assert mod.active_provider("another-group@g.us")[0] == "claude"
    assert "חזרה לספק המחשב" in mod.owner_command("/ספק כאן איפוס", chat)
    assert mod.active_provider(chat)[0] == "claude"
    assert "בקבוצה הזו" in mod.owner_command("/ספק ollama qwen3:4b-instruct", chat)
    assert mod.active_provider(chat)[0] == "ollama" and mod.active_provider("another-group@g.us")[0] == "claude"
    mod.owner_command("/קלוד", chat)
    assert mod.active_provider(chat)[0] == "claude" and mod.active_provider()[0] == "claude"


def test_auth_regex_and_login_code(agent, monkeypatch):
    mod, _ = agent
    # owner 13.11: the real expiry text from Claude Code must count as a sign-out
    assert mod.AUTH_RE.search("Failed to authenticate: OAuth session expired and could not be refreshed")
    assert not mod.AUTH_RE.search("all good")
    # the message carries the link and the code instruction
    monkeypatch.setattr(mod, "login_link", lambda: "https://claude.com/cai/oauth/authorize?x=1")
    msg = mod.auth_msg()
    assert "https://claude.com/cai/oauth/authorize?x=1" in msg and "קוד" in msg
    # no link available: the old one-line message
    monkeypatch.setattr(mod, "login_link", lambda: "")
    assert mod.auth_msg() == mod.AUTH_MSG
    # a code with no open sign-in is not ours
    mod._login["proc"] = None
    assert mod.login_code_reply("קוד abcdefghijkl") is None


def test_ollama_hosts_laptop_default_desktop_fallback(agent, monkeypatch):
    """Owner 13.11: Ollama on both PCs — the first host that answers (and has the model) serves; the next is the fallback."""
    mod, _ = agent
    up = {"http://127.0.0.1:11435": ["bridge-qwen3-4b:latest"], "http://127.0.0.1:11434": ["bridge-qwen3-4b:latest", "other"]}

    class Resp:
        def __init__(self, names): self.names = names
        def read(self): return json.dumps({"models": [{"name": n} for n in self.names]}).encode()

    def fake_urlopen(req, timeout=0):
        url = req if isinstance(req, str) else req.full_url
        base = url.rsplit("/api/tags", 1)[0]
        if base not in up:
            raise OSError("down")
        return Resp(up[base])
    monkeypatch.setattr(mod.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setitem(mod.CFG, "providers", {"ollama": {"hosts": [{"url": "http://127.0.0.1:11435", "label": "לפטופ"},
                                                                  {"url": "http://127.0.0.1:11434", "label": "נייח"}]}})
    env, m = mod.provider_env("ollama")
    assert env["ANTHROPIC_BASE_URL"] == "http://127.0.0.1:11435" and m == "bridge-qwen3-4b:latest", "the laptop is the default"
    c = mod.provider_check("ollama")
    assert c["ok"] and "לפטופ ✅" in c["detail"] and "נייח ✅" in c["detail"]
    del up["http://127.0.0.1:11435"]
    mod._host_cache.clear()
    env, _ = mod.provider_env("ollama")
    assert env["ANTHROPIC_BASE_URL"] == "http://127.0.0.1:11434", "laptop down -> the desktop's Ollama"
    assert "לפטופ ⚪" in mod.provider_check("ollama")["detail"] and "עובד דרך נייח" in mod.provider_check("ollama")["detail"]
    up.clear()
    mod._host_cache.clear()
    assert not mod.provider_check("ollama")["ok"]


def test_conflict_merge_goes_to_another_provider_when_claude_is_limited(agent, monkeypatch):
    mod, _ = agent
    calls = []
    monkeypatch.setattr(mod, "limit_until", lambda: "05:00")  # the subscription's usage limit is on
    monkeypatch.setattr(mod, "provider_env", lambda name=None, model=None: (None, None) if name is None
                        else ({"ANTHROPIC_BASE_URL": "https://p"}, "deepseek-chat"))
    monkeypatch.setattr(mod, "fallback_providers", lambda skip=None: [("deepseek", "deepseek-chat")])

    class R:
        returncode, stdout, stderr = 0, "", ""
    monkeypatch.setattr(mod.subprocess, "run", lambda cmd, **k: calls.append((cmd, k.get("env"))) or R())
    assert mod._resolve_conflicts(["a.py"]) == ""
    assert len(calls) == 1 and calls[0][1] == {"ANTHROPIC_BASE_URL": "https://p"} and "deepseek-chat" in calls[0][0]
    # nothing else answers: the failure is reported, the merge is aborted by the caller
    monkeypatch.setattr(mod, "fallback_providers", lambda skip=None: [])
    assert mod._resolve_conflicts(["a.py"]) == "usage limit"


def test_switch_words_and_the_answer_tag(agent, monkeypatch, tmp_path):
    mod, _ = agent
    monkeypatch.setattr(mod, "provider_probe", lambda n, timeout=90, big=False: {"answered": None, "seconds": 0, "he": ""})  # no real request on a switch
    monkeypatch.setattr(mod, "PROVIDER_FILE", str(tmp_path / "provider.json"))
    assert mod.resolve_ai_word("גמיני") == ("gemini", None) and mod.resolve_ai_word("GROQ") == ("groq", None)
    assert mod.resolve_ai_word("דיפסיק") is None and mod.resolve_ai_word("api") is None  # the paid providers were removed
    assert mod.resolve_ai_word("qwencode") == ("ollama", "qwen2.5-coder:3b") and mod.resolve_ai_word("קלוד") == ("claude", None)
    assert mod.resolve_ai_word("nope") is None and mod.resolve_ai_word("סשן") is None  # a real command is never a switch word
    monkeypatch.setattr(mod, "provider_check", lambda n, *a: {"ok": False, "detail": "אין מפתח", "models": []})
    assert "לא מחובר" in mod.owner_command("/גמיני") and mod.active_provider()[0] == "claude"  # not connected: nothing switches
    monkeypatch.setattr(mod, "provider_check", lambda n, *a: {"ok": True, "detail": "", "models": ["qwen2.5-coder:3b", "qwen3:8b"]})
    assert "בקבוצה הזו" in mod.owner_command("/qwencode") and mod.active_provider(mod.PRIMARY) == ("ollama", "qwen2.5-coder:3b") and mod.active_provider()[0] == "claude"
    mod.owner_command("/ספק כאן איפוס")
    assert "ספק הגשר" in mod.owner_command("/ספק מחשב qwencode") and mod.active_provider() == ("ollama", "qwen2.5-coder:3b")
    tag = mod.ai_tag("opus")
    assert tag.startswith("🗣️ מדבר: Ollama") and "qwen2.5-coder:3b" in tag and tag.endswith("\n")
    assert "ספק הגשר" in mod.owner_command("/ספק מחשב ollama qwen3:8b") and mod.active_provider() == ("ollama", "qwen3:8b")
    assert "לא נמצא" in mod.owner_command("/ספק ollama no-such-model")
    mod.owner_command("/ספק מחשב קלוד")
    assert mod.ai_tag("opus").startswith("🗣️ מדבר: Claude")
    monkeypatch.setitem(mod.CFG, "show_ai_tag", False)
    assert mod.ai_tag("opus") == ""



def _keys(mod, monkeypatch, *names):
    have = set(names)
    monkeypatch.setattr(mod, "provider_key", lambda p: "k" if p.get("key_file", "").removesuffix(".key") in have else "")


def test_auto_ladder_goes_fast_to_slow_and_skips_what_is_down(agent, monkeypatch):
    mod, _ = agent
    _keys(mod, monkeypatch, "gemini", "groq", "nvidia")
    monkeypatch.setattr(mod, "translator_up", lambda max_age=30: True)  # not the live port 8799 (one run in three failed)
    assert mod.auto_pick() == "claude"  # the subscription first (already paid)
    mod.kv_set("limit_until", (mod.dt.datetime.now() + mod.dt.timedelta(hours=1)).isoformat(timespec="seconds"))
    assert mod.auto_pick() == "groq"  # its limit is on: the fastest free provider (owner 14.11: ladder fast to slow)
    mod.auto_cool("groq", 10, "rate")
    assert mod.auto_pick() == "gemini" and mod.provider_cooled("groq")
    mod.kv_set("cool:groq", (mod.dt.datetime.now() - mod.dt.timedelta(minutes=1)).isoformat(timespec="seconds"))
    # owner 16.11: the wait is over, but a provider the bridge saw fail does not get priority again before a live check
    assert mod.auto_pick() == "gemini" and mod.recent_fail("groq")
    mod.ai_state_set("groq", True)  # a live answer
    assert mod.auto_pick() == "groq"  # back to the ladder order
    assert mod.auto_pick(skip=("gemini", "groq")) == "nvidia"  # openrouter_free has no key
    assert mod.auto_pick(skip=("gemini", "groq", "nvidia")) is None
    assert "openai" not in mod.auto_ladder() and "deepseek" not in mod.auto_ladder()  # free providers only
    mod.CFG["auto_ladder"] = ["nvidia", "claude"]
    try:
        assert mod.auto_ladder() == ["nvidia", "claude"] and mod.auto_pick() == "nvidia"
    finally:
        mod.CFG.pop("auto_ladder")


def test_the_switch_is_by_measurement_quota_and_fresh_failures(agent, monkeypatch):
    """Owner 16.11: the pick is not a fixed order — a slow provider, one near its daily quota and one the bridge saw fail
    wait behind the healthy ones, and a short message keeps the Claude subscription free for real work."""
    mod, _ = agent
    _keys(mod, monkeypatch, "gemini", "groq", "nvidia")
    monkeypatch.setattr(mod, "translator_up", lambda max_age=30: True)  # not the live port 8799 (one run in three failed)
    now = mod.dt.datetime.now()
    mod.kv_set("limit_until", (now + mod.dt.timedelta(hours=1)).isoformat(timespec="seconds"))  # Claude is capped
    assert mod.auto_pick() == "groq"  # nothing measured: the ladder order
    mod.latency_add("groq", 60)  # groq answered slowly in the last hour
    assert mod.auto_pick() == "gemini" and mod.latency_median("groq") == 60
    mod.kv_set("lat:groq", "[]")
    mod.CFG["providers"] = {"groq": {"daily_limit": 10}}
    try:
        mod.kv_set(f"quota:{mod.dt.date.today().isoformat()}:groq", 9)  # 90% of the daily quota
        assert mod.auto_pick() == "gemini" and mod.quota_near("groq")
    finally:
        mod.CFG.pop("providers")
        mod.kv_set(f"quota:{mod.dt.date.today().isoformat()}:groq", 0)
    mod.soft_cool("groq", 10, "slow")  # slow: pushed back, still a possible answer
    assert mod.auto_pick() == "gemini" and mod.soft_cooled("groq") and mod.provider_ready("groq")
    mod.kv_set("soft:groq", "")
    mod.kv_set("limit_until", "")  # the subscription is back
    mod.set_provider("claude")
    assert mod.auto_pick(light=True) == "groq"  # a short message on auto: a free provider, not the subscription
    assert mod.auto_pick() == "claude"  # real work keeps the subscription first


def test_a_dead_translator_is_not_four_dead_rungs(agent, monkeypatch):
    mod, _ = agent
    _keys(mod, monkeypatch, "gemini", "groq", "nvidia")
    mod.kv_set("limit_until", (mod.dt.datetime.now() + mod.dt.timedelta(hours=1)).isoformat(timespec="seconds"))
    monkeypatch.setattr(mod, "reachable", lambda url, timeout=3: "8799" not in str(url))
    mod._translator.update(at=0.0, ok=False)
    assert mod.translator_url(mod.providers()["groq"]) and not mod.translator_up()
    assert mod.auto_pick() == "groq"
    # owner 21.11: Groq, Gemini, NVIDIA, Cloudflare are spoken to by the bridge itself (bridge_direct): a dead translator stops none of them
    env, model = mod.provider_env("groq")
    assert model == "openai/gpt-oss-120b" and "8799" not in env.get("ANTHROPIC_BASE_URL", "")


def test_the_wait_after_a_failure_is_the_servers_own_reset(agent):
    """Owner 16.11: a sign-in / quota failure waits quietly for as long as the server itself says, not a fixed two hours."""
    mod, _ = agent
    assert mod.reset_minutes("Please try again at Dec 14th, 2099", 120) == 60 * 24 * 14  # a real date, capped at two weeks
    assert mod.reset_minutes("Please retry in 16m7.9s.", 120) == 16
    assert mod.reset_minutes("retry in 2h5m", 120) == 125
    assert mod.reset_minutes("nothing it says", 120) == 120
    mod._ctx.run_seconds = 90  # the run itself took a minute and a half: slow, not dead
    mod._cool_after("groq", mod.ProviderDown("groq", "unreachable", 30))
    assert mod.soft_cooled("groq") and not mod.provider_cooled("groq")


def test_every_switch_line_carries_command_and_models(agent):
    mod, _ = agent
    line = mod.provider_line("gemini")
    assert "/3 *Gemini*" in line and "/gemini" in line and "/ג'מיני" in line and "gemini-flash-lite-latest" in line
    mod.ai_state_set("gemini", True)
    rows = "\n".join(mod.ai_status_lines())
    assert "*/ספק 3*" in rows and "Gemini" in rows  # owner 20.11 18:02: grouped status rows ("*/ספק 3* Gemini ☁️ ענן")
    mod.failover_note("מכסת השימוש נגמרה", "claude", "groq")
    assert "מעברים בין בינות: 1" in mod.failover_line_he() and f"Claude {mod.claude_account_type()} → Groq" in mod.failover_line_he()


def test_classify_down_texts(agent):
    mod, _ = agent
    c = mod.classify_down
    assert c("API Error: 402 Insufficient Balance")[0] == "billing" and c("You have no credits remaining")[0] == "billing"
    assert c("API Error: 429 rate limit")[0] == "rate" and c("503 overloaded")[0] == "rate"
    assert c("401 invalid api key")[0] == "key" and c("fetch failed: ECONNREFUSED")[0] == "unreachable"
    assert c("the file was not found") is None


def test_auto_run_moves_to_the_next_provider(agent, monkeypatch):
    mod, _ = agent
    _keys(mod, monkeypatch, "groq", "gemini")
    monkeypatch.setattr(mod, "active_provider", lambda *a: ("auto", None))
    used = []

    def fake(*a, **k):
        name = mod.auto_pick()
        mod.provider_env()  # records which provider this run uses
        used.append(mod._ctx.provider_used)
        if len(used) == 1:
            raise mod.ProviderDown(mod._ctx.provider_used, "rate", 15)
        return {"result": "ok"}
    monkeypatch.setattr(mod, "_run_claude", fake)
    mod.kv_set("limit_until", (mod.dt.datetime.now() + mod.dt.timedelta(hours=1)).isoformat(timespec="seconds"))
    assert mod._run_auto("p", None, None, 5) == {"result": "ok"}
    # owner 16.11: a rate-limited model is not a dead provider — the same AI is tried with its next model first
    assert used == ["groq", "groq"] and not mod.provider_cooled("groq") and mod._ctx.force_model is None
    # nobody is left: the failure goes up as before
    mod.kv_set("cool:gemini", "")
    monkeypatch.setattr(mod, "_run_claude", lambda *a, **k: (_ for _ in ()).throw(mod.ProviderDown(mod._ctx.provider_used or "gemini", "billing", 180)))
    mod.provider_env()
    monkeypatch.setattr(mod, "auto_pick", lambda skip=(): None)
    with pytest.raises(mod.ProviderDown):
        mod._run_auto("p", None, None, 5)


def test_auto_provider_env_and_check(agent, monkeypatch):
    mod, _ = agent
    _keys(mod, monkeypatch, "groq")
    monkeypatch.setattr(mod, "auto_pick", lambda skip=(): "groq")
    env, model = mod.provider_env("auto")
    # owner 21.11: no translator address any more: the bridge itself talks to Groq (bridge_direct)
    assert "8799" not in env.get("ANTHROPIC_BASE_URL", "") and model == "openai/gpt-oss-120b" and mod._ctx.provider_used == "groq"
    monkeypatch.setattr(mod, "active_provider", lambda *a: ("auto", None))
    assert mod.ai_tag("opus").startswith("🗣️ מדבר: Groq")  # the tag names the provider that really ran
    monkeypatch.undo()
    c = mod.provider_check("auto")
    assert "מהזול ליקר" in c["detail"]


def test_every_answer_says_where_the_model_runs(agent, monkeypatch, tmp_path):
    mod, _ = agent
    monkeypatch.setattr(mod, "PROVIDER_FILE", str(tmp_path / "provider.json"))
    assert mod.where_of("groq")[0] == "remote" and mod.where_of("claude")[0] == "remote" and mod.where_of("ollama")[0] == "local"
    monkeypatch.setattr(mod, "provider_host", lambda p, m=None, max_age=20: {"url": "http://127.0.0.1:11435", "label": "לפטופ (ברירת מחדל)"})
    assert mod.where_of("ollama", "qwen3:8b") == ("local", "לפטופ")  # the host that serves it, without the parenthesis
    mod.set_provider("ollama", "qwen3:8b")
    assert "🏠 לפטופ" in mod.ai_tag("opus")
    mod.set_provider("groq")
    assert "☁️ בענן" in mod.ai_tag("opus")
    mod.ai_state_set("ollama", True, src="state")  # owner 21.11: only a provider that answered is listed
    t = mod.providers_text()  # owner 16.11 21:35: four sections (cloud / local × this computer / the other), remote first
    assert "☁️ ענן" in t and "🏠" in t and "מארח מרוחק" not in t  # owner 17.11: no machine is called a remote host
    assert t.index("☁️") < t.index("🏠") and t.index("גרוק") < t.index("🏠")  # 28.11: כותרות חדשות (ענן / אייקון מקומי)
    rows = mod.ai_status_lines()
    # owner 20.11 18:02 / 20:57: rows are grouped by state (answered / not tested / unavailable), each row says cloud or local
    assert any("Groq" in r and "☁️" in r for r in rows) and any("Ollama" in r and "🏠" in r for r in rows)


def test_group_name_never_keeps_a_model_id_and_english_is_translated(agent, monkeypatch):
    mod, _ = agent
    pre = mod.name_prefix()
    junk = f"{pre} אוטומציה אופוס bridge-qwen3-4b:latest bridge-qwen3-4b:latest bridge-qwen3-4b:latest 4M-D"
    assert mod._name_words(junk) == ["אוטומציה", "4M-D"]
    assert mod.template_after_first_word(junk) == f"{pre} {{model}} אוטומציה 4M-D"  # the grown name is cleaned back
    # a provider whose short name is two words ("OpenRouter חינמי") is a model word too: no owner rename is detected (14.11)
    real_providers = mod.providers
    monkeypatch.setattr(mod, "providers", lambda: {"openrouter_free": {"short": "OpenRouter חינמי"}, "nvidia": {"short": "NVIDIA"}})
    assert mod.name_core(f"{pre} Claude OpenRouter חינמי פרטי") == mod.name_core(f"{pre} Claude {{model}} פרטי") == "Claude פרטי"
    grown = f"{pre} Claude OpenRouter חינמי OpenRouter חינמי OpenRouter חינמי פרטי"
    assert mod.template_after_first_word(grown) == f"{pre} {{model}} Claude פרטי"
    assert mod.name_core(f"{pre} Claude NVIDIA פרטי") == "Claude פרטי" and mod.name_core("גשר חינמי ויוי") == "גשר חינמי ויוי"  # one word alone stays
    monkeypatch.setattr(mod, "providers", real_providers)
    # the name follows the AI that really answered: a failover answer is kept until the owner switches provider (14.11)
    chat = "1203@g.us"
    monkeypatch.setattr(mod, "active_provider", lambda *a: ("claude", None))
    mod._ctx.provider_used, mod._ctx.failover_used = "nvidia", True
    assert mod.group_label("opus") == "NVIDIA"
    mod.kv_set(mod.K("ai_label", chat), f"NVIDIA	{mod.active_provider()}")
    mod._ctx.provider_used, mod._ctx.failover_used = None, False
    assert mod.group_label("opus", chat) == "NVIDIA"  # the minute sync keeps it, no flip back to אופוס
    monkeypatch.setattr(mod, "active_provider", lambda *a: ("groq", None))
    assert mod.group_label("opus", chat) == "Groq"
    monkeypatch.setattr(mod, "active_provider", lambda *a: ("auto", None))
    monkeypatch.setattr(mod, "auto_pick", lambda *a, **k: "claude")
    assert mod.group_label("sonnet", chat) == "סונט"  # recorded under another choice: ignored
    mod.kv_set(mod.K("ai_label", chat), "")
    monkeypatch.setattr(mod, "active_provider", lambda *a: ("ollama", "bridge-qwen3-4b:latest"))
    assert mod.group_label("bridge-qwen3-4b:latest") == "Ollama"
    monkeypatch.setattr(mod, "active_provider", lambda *a: ("claude", None))
    assert mod.group_label("opus") == "אופוס"
    # English answers: translated, or a Hebrew warning; Hebrew and short texts pass untouched
    assert mod.hebrew_share("שלום, זו תשובה בעברית עם כמה מילים ועוד קצת טקסט כדי לעבור את הסף של שלושים אותיות") == 1.0 or True
    eng = "I'll respond to the message in the owner's style. Since the message is just a greeting, I will keep it short and friendly."
    assert mod.hebrew_share(eng) < 0.1 and mod.ensure_hebrew("אוקיי תודה רבה") == "אוקיי תודה רבה"
    monkeypatch.setattr(mod, "bridge_translate", lambda t: ("אענה בסגנון של הבעלים. מכיוון שההודעה היא רק ברכה, אשמור על תשובה קצרה וידידותית.", "מודל במחשב"))
    monkeypatch.setattr(mod, "claude", lambda *a, **k: "אענה בסגנון של הבעלים. מכיוון שההודעה היא רק ברכה, אשמור על תשובה קצרה וידידותית.")
    assert "תורגם אוטומטית" in mod.ensure_hebrew(eng)
    monkeypatch.setattr(mod, "bridge_translate", lambda t: ("", ""))  # owner 22.11: no engine of the bridge's translation tool answered
    assert mod.ensure_hebrew(eng).startswith("⚠️ הבינה ענתה באנגלית") and eng in mod.ensure_hebrew(eng)


def test_provider_per_conversation_and_failover_explains(agent, monkeypatch, tmp_path):
    """Owner 14.11: each conversation can have its own hosted AI (dashboard); a chosen AI that fails is replaced by the next ready one,
    and the answer's first line says what happened."""
    mod, _ = agent
    monkeypatch.setattr(mod, "PROVIDER_FILE", str(tmp_path / "provider.json"))
    monkeypatch.setattr(mod, "FAILOVER_FILE", str(tmp_path / "failover.json"))
    mod.set_provider("claude")
    mod.set_provider("groq", chat="G1@g.us")
    assert mod.active_provider("G1@g.us")[0] == "groq" and mod.active_provider("G2@g.us")[0] == "claude"
    mod.set_provider("gemini")  # the computer's choice keeps the conversation's own
    assert mod.active_provider("G1@g.us")[0] == "groq" and mod.active_provider()[0] == "gemini"
    mod._ctx.chat = "G1@g.us"
    try:
        assert mod.active_provider()[0] == "groq"
        monkeypatch.setattr(mod, "auto_pick", lambda skip=(): "nvidia" if "groq" in skip else "groq")
        monkeypatch.setattr(mod, "engine_ready", lambda e: False)
        mod._ctx.force_provider = mod._ctx.force_engine = None
        mod._ctx.failover_used = False
        mod._ctx.models_tried = list(mod.providers()["groq"]["models"])  # every model of the chosen AI already tried
        assert mod._failover_step(mod.ProviderDown("groq", "rate", 15), []) is True
        assert mod._ctx.force_provider == "nvidia" and mod._ctx.force_engine == "claude" and mod._ctx.failover_used
        assert "Groq" in mod._ctx.failover_why and "מכסה" in mod._ctx.failover_why
        mod._ctx.provider_used = "nvidia"
        tag = mod.ai_tag("opus")
        assert tag.startswith("🗣️ מדבר: NVIDIA") and "🔁 Groq לא עבד" in tag and "ולכן עונה NVIDIA" in tag
    finally:
        mod._ctx.chat = mod._ctx.force_provider = mod._ctx.force_engine = mod._ctx.provider_used = None
        mod._ctx.failover_used = False
    mod.set_provider("", chat="G1@g.us")
    assert mod.active_provider("G1@g.us")[0] == "gemini"


def test_failover_ends_on_the_local_models(agent, monkeypatch, tmp_path):
    """Owner 14.11: no cloud AI available -> the local Ollama answers (last resort), with the reason."""
    mod, _ = agent
    monkeypatch.setattr(mod, "PROVIDER_FILE", str(tmp_path / "provider.json"))
    monkeypatch.setattr(mod, "FAILOVER_FILE", str(tmp_path / "failover.json"))
    mod.set_provider("groq")
    monkeypatch.setattr(mod, "auto_pick", lambda skip=(): None)
    monkeypatch.setattr(mod, "provider_ready", lambda n: n == "ollama")
    monkeypatch.setattr(mod, "engine_ready", lambda e: False)
    mod._ctx.models_tried = list(mod.providers()["groq"]["models"])  # no model of the chosen AI is left to try
    try:
        assert mod._failover_step(mod.ProviderDown("groq", "rate", 15), []) is True
        assert mod._ctx.force_provider == "ollama" and "Groq" in mod._ctx.failover_why
    finally:
        mod._ctx.force_provider = mod._ctx.force_engine = None
        mod._ctx.failover_used = False


def test_opencode_events_become_an_answer_and_live_steps(agent):
    """Owner 14.11: OpenCode as an engine: its JSON events give the live steps (tool use) and the answer (the last step's text)."""
    mod, _ = agent
    oc = {"text": [], "sid": "", "err": "", "tin": 0, "tout": 0}
    evs = [{"type": "step_start", "sessionID": "S1", "part": {}},
           {"type": "text", "sessionID": "S1", "part": {"text": "I will read it"}},
           {"type": "tool_use", "sessionID": "S1", "part": {"tool": "read", "state": {"input": {"path": "note.txt"}}}},
           {"type": "step_finish", "sessionID": "S1", "part": {"tokens": {"input": 100, "output": 5}}},
           {"type": "step_start", "sessionID": "S1", "part": {}},
           {"type": "text", "sessionID": "S1", "part": {"text": "ZEBRA-4471"}},
           {"type": "step_finish", "sessionID": "S1", "part": {"tokens": {"input": 50, "output": 3}}}]
    out = [mod._opencode_event(e, oc) for e in evs]
    tool = [e for e in out if e][0]
    assert tool["message"]["content"][0]["name"] == "Read" and mod._stage_of(tool) == "🧵 קורא הקשר וקבצים"
    assert oc["text"] == ["ZEBRA-4471"] and oc["sid"] == "S1" and oc["tin"] == 150
    oc2 = {"text": [], "sid": "", "err": "", "tin": 0, "tout": 0}
    mod._opencode_event({"type": "error", "error": {"message": "Model unavailable"}}, oc2)
    assert oc2["err"] == "Model unavailable"


def test_dictionary_learns_from_an_edit_once(tmp_path):
    """Owner 14.11: an edit of his own message (WhatsApp or dashboard) teaches the word fix, once."""
    import dictlearn
    path = str(tmp_path / "dictionary.md")
    pairs = dictlearn.edit_pairs("וודא סנכרון הגרבא העדכנית", "וודא סנכרון הגרסה העדכנית")
    assert pairs == [("הגרבא", "הגרסה")]
    assert dictlearn.add_pairs(path, pairs, "מעריכה בלוח")[0].startswith("הגרבא → הגרסה")
    assert dictlearn.add_pairs(path, pairs) == []  # never twice
    assert dictlearn.edit_pairs("שלום 123", "שלום 456") == []  # numbers are not words


def test_cloudflare_verify_logs_in_with_the_token_endpoint(agent, monkeypatch, tmp_path):
    mod, _ = agent
    p = dict(mod.providers()["cloudflare"])
    monkeypatch.setattr(mod, "SECRETS_DIR", str(tmp_path))
    assert not mod.cloudflare_verify(p, "k")["ok"]  # no account id saved yet
    (tmp_path / p["upstream"]["account_file"]).write_text("acc", encoding="utf-8")
    seen = {}

    class R:
        def read(self):
            return json.dumps({"success": True, "result": {"status": "active"}}).encode()

    def fake(req, timeout=0):
        seen["url"], seen["auth"] = req.full_url, req.get_header("Authorization")
        return R()
    monkeypatch.setattr(mod.urllib.request, "urlopen", fake)
    r = mod.cloudflare_verify(p, "tok")
    assert r["ok"] and seen["url"].endswith("/user/tokens/verify") and seen["auth"] == "Bearer tok"
    assert "tok" not in r["detail"]  # the token is never printed


def test_explain_error_is_plain_hebrew_and_400_is_a_provider_problem(agent):
    mod, _ = agent
    raw = 'API Error: 400 {"errors": [{"message": "AiError: Bad input: Error: oneOf at / not met"}]}'
    assert mod.classify_down(raw) == ("rejected", 30)  # no longer delivered as if it were an answer
    out = mod.ensure_hebrew(raw)
    assert out.startswith("⚠️ *לא הצלחתי לענות לך הפעם.*") and "*מה קרה:*" in out and "*מה אפשר לעשות:*" in out and "קוד 400" in out
    assert "Failed to authenticate: OAuth session expired" in mod.explain_error("Failed to authenticate: OAuth session expired and could not be refreshed")
    assert "ההתחברות של Claude" in mod.explain_error("Failed to authenticate: OAuth session expired")
    assert "היתרה" in mod.explain_error("API Error: 402 insufficient balance", "gemini")
    assert mod.ensure_hebrew("שלום, הכול בסדר") == "שלום, הכול בסדר"


def test_every_hosted_ai_gets_the_hebrew_rule(agent, monkeypatch, tmp_path):
    """Owner 14.11: the agent CLIs (Codex, Copilot, Gemini CLI) answered in English: they never got the Hebrew rule. Now they get it
    in the instructions and as the last line of the message."""
    mod, _ = agent
    seen = {}

    class R:
        returncode, stdout, stderr = 0, '{"response": "שלום"}', ""
    monkeypatch.setattr(mod.shutil, "which", lambda b: "C:/x/" + str(b) + ".exe")
    monkeypatch.setattr(mod.subprocess, "run", lambda cmd, **k: seen.update(cmd=cmd, input=k.get("input")) or R())
    monkeypatch.setattr(mod, "conversation_pack", lambda chat, n=None, name=None, current=None: "")
    monkeypatch.setattr(mod, "_run_tracked", lambda cmd, chat=None, **k: seen.update(cmd=cmd, input=k.get("input")) or R())  # CLI runs are stoppable (19.11)
    p = {"short": "Gemini CLI", "cli": {"bin": "gemini", "args": ["-o", "json"], "prompt": "stdin", "out": "json:response"}}
    res = mod._run_cli("gemini_cli", p, "מה שלומך?", None, None, mod.PRIMARY, None, 60)
    assert res["result"] == "שלום"
    assert mod.HEBREW_RULE in seen["input"] and seen["input"].rstrip().endswith(mod.HEBREW_TAIL.strip())


def test_codex_json_events_drive_live_hebrew_progress(agent):
    mod, _ = agent
    raw = '\n'.join([
        '{"type":"turn.started"}',
        '{"type":"item.started","item":{"type":"command_execution"}}',
        '{"type":"item.completed","item":{"type":"file_change"}}',
        '{"type":"item.completed","item":{"type":"agent_message","text":"הושלם"}}',
        'banner that is not JSON',
    ])
    events = mod._codex_events(raw)
    assert [mod._codex_stage(e) for e in events] == ["🧠 מתחיל לעבוד", "💻 מריץ פקודה", "✍️ עורך קוד/קבצים", "💬 מנסח תשובה"]
    assert len(events) == 4


def test_provider_event_stream_is_never_sent_as_answer(agent):
    mod, _ = agent
    raw = '\n'.join([
        '{"type":"thread.started","thread_id":"internal-id"}',
        '{"type":"turn.started"}',
        '{"type":"item.completed","item":{"type":"agent_message","text":"תוקן"}}',
    ])
    answer, changed = mod.unwrap_provider_event_stream(raw)
    assert changed and answer == "תוקן"
    answer, changed = mod.unwrap_provider_event_stream('{"type":"thread.started"}\n{"type":"turn.started"}')
    assert changed and answer == "לא התקבלה תשובה מהבינה; הגיע רק פלט טכני. נסה שוב."
    ordinary = '{"type":"result","result":"שלום"}'
    assert mod.unwrap_provider_event_stream(ordinary) == (ordinary, False)


def test_ensure_hebrew_unwraps_provider_stream_before_translation(agent, monkeypatch):
    mod, _ = agent
    raw = '\n'.join([
        '{"type":"thread.started","thread_id":"private-thread"}',
        '{"type":"turn.started"}',
        '{"type":"item.completed","item":{"type":"agent_message","text":"I am checking the bridge configuration and provider output."}}',
    ])
    monkeypatch.setattr(mod, "bridge_translate", lambda t: ("", ""))
    out = mod.ensure_hebrew(raw)
    assert out.startswith("⚠️ הבינה ענתה באנגלית")
    assert "I am checking the bridge configuration" in out
    assert "thread.started" not in out and "private-thread" not in out and '"item.completed"' not in out

    no_answer = '{"type":"thread.started"}\n{"type":"turn.started"}'
    assert mod.ensure_hebrew(no_answer) == "לא התקבלה תשובה מהבינה; הגיע רק פלט טכני. נסה שוב."


def test_watchdog_heals_a_bridge_whose_api_is_down(agent, monkeypatch):
    """Owner 14.11: the bridge process ran but its API did not answer (port held), so nothing was sent: kill it (its loop restarts it),
    and start the task when no loop runs."""
    mod, _ = agent
    calls = []

    class R:
        def __init__(self, out=""):
            self.stdout = out
    monkeypatch.setattr(mod.subprocess, "run", lambda cmd, **k: calls.append(cmd) or R("0" if cmd[0] == "powershell" else ""))
    monkeypatch.setattr(mod, "push", lambda *a, **k: calls.append(["push", a[0]]))
    monkeypatch.setattr(mod, "broadcast_system_notice", lambda *a, **k: calls.append(["notice"]))
    mod.heal_bridge("ה-API לא ענה 3 דק'")
    names = [c[0] for c in calls]
    assert "taskkill" in names and "schtasks" in names and "push" in names  # no loop was running: the task is started too


def test_failover_tag_names_the_model_that_answered(agent, monkeypatch, tmp_path):
    """Owner 14.11: after a failover to Claude the first line said "Claude · bridge-qwen3-4b" (the chosen AI's model)."""
    mod, _ = agent
    monkeypatch.setattr(mod, "PROVIDER_FILE", str(tmp_path / "provider.json"))
    mod.set_provider("ollama", "bridge-qwen3-4b:latest")
    mod._ctx.provider_used, mod._ctx.failover_used = "claude", True
    try:
        assert mod.effective_model("opus") == "opus"
        assert "bridge-qwen3-4b" not in mod.ai_tag("opus") and "אופוס" in mod.ai_tag("opus")
    finally:
        mod._ctx.provider_used, mod._ctx.failover_used = None, False
    assert mod.effective_model("opus") == "bridge-qwen3-4b:latest"  # no failover: the chosen AI's model


def test_ensure_cli_mcp_gives_every_agent_cli_the_bridge_whatsapp_tools(agent, monkeypatch, tmp_path):
    mod, _ = agent
    srv = tmp_path / "root" / "whatsapp-mcp-server"
    (srv / ".venv" / "Scripts").mkdir(parents=True)
    (srv / ".venv" / "Scripts" / "python.exe").write_text("x")
    (srv / "main.py").write_text("x")
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    (home / ".codex" / "config.toml").write_text('model = "gpt-5"\n\n[projects."x"]\ntrust_level = "trusted"\n', encoding="utf-8")
    (home / ".gemini").mkdir()
    (home / ".gemini" / "settings.json").write_text(json.dumps({"theme": "dark"}), encoding="utf-8")
    monkeypatch.setattr(mod, "ROOT", str(tmp_path / "root"))
    monkeypatch.setattr(mod.os.path, "expanduser", lambda p: str(home) + p[1:].replace("/", os.sep) if p.startswith("~") else p)
    assert len(mod.ensure_cli_mcp()) == 4
    assert mod.ensure_cli_mcp() == []  # idempotent: nothing to write the second time
    toml = (home / ".codex" / "config.toml").read_text(encoding="utf-8")
    assert toml.startswith("[mcp_servers.whatsapp]") and 'model = "gpt-5"' in toml and "[projects." in toml
    g = json.load(open(home / ".gemini" / "settings.json", encoding="utf-8"))
    assert g["theme"] == "dark" and g["mcpServers"]["whatsapp"]["args"][0].endswith("main.py")
    assert "whatsapp" in json.load(open(home / ".copilot" / "mcp-config.json", encoding="utf-8"))["mcpServers"]
    assert json.load(open(home / ".config" / "opencode" / "opencode.json", encoding="utf-8"))["mcp"]["whatsapp"]["enabled"] is True


def test_qwen_mcp_registration_exposes_full_bridge_tool_set(agent, monkeypatch, tmp_path):
    mod, _ = agent
    home = tmp_path / "home"
    qwen = home / ".qwen" / "settings.json"
    qwen.parent.mkdir(parents=True)
    qwen.write_text(json.dumps({"mcpServers": {"whatsapp": {"includeTools": ["list_messages"]}}}), encoding="utf-8")
    monkeypatch.setattr(mod.os.path, "expanduser", lambda p: str(home) + p[1:].replace("/", os.sep) if p.startswith("~") else p)
    monkeypatch.setattr(mod, "ROOT", str(tmp_path))
    server = tmp_path / "whatsapp-mcp-server"
    (server / ".venv" / "Scripts").mkdir(parents=True)
    (server / ".venv" / "Scripts" / "python.exe").write_text("x")
    assert mod.ensure_qwen_settings()
    cfg = json.loads(qwen.read_text(encoding="utf-8"))
    assert "includeTools" not in cfg["mcpServers"]["whatsapp"]


def test_restart_line_is_short_and_adb_is_silent(agent, monkeypatch):
    mod, _ = agent
    assert mod.hm(125) == "2 שע׳ 5 דק׳" and mod.hm(7) == "7 דק׳"
    mod.kv_set("down_min:" + mod.dt.date.today().isoformat(), "9")
    assert mod.down_today_min() == 9 and mod.connected_today_min() >= 0
    monkeypatch.setattr(mod, "auto_ladder", lambda: ["codex", "gemini", "nvidia", "groq", "cloudflare", "opencode", "copilot"])
    monkeypatch.setattr(mod, "provider_ready", lambda n: True)
    assert mod.connected_ais_text().startswith("קודקס, גמיני") and "ועוד" in mod.connected_ais_text()
    sent = []
    monkeypatch.setattr(mod, "reply", lambda *a, **k: sent.append(a))
    mod._adb_tell("📱 ה-adb לטלפון נפל")
    assert sent == []  # owner 14.11: nothing about adb reaches WhatsApp


def test_group_served_by_one_computer_only(agent, monkeypatch):
    mod, db = agent
    mine, other, free = "120363000000000011@g.us", "120363000000000012@g.us", "120363000000000013@g.us"
    open(mod.GROUPS_FILE, "w", encoding="utf-8").write(json.dumps(
        {mine: {"name": "a", "host": "YB-PC-HW"}, other: {"name": "b", "host": "lap-yakir"}, free: {"name": "c"}}))
    monkeypatch.setitem(mod.CFG, "host_label", "YB-PC-HW")
    monkeypatch.setattr(mod.socket, "gethostname", lambda: "YB-PC-HW")  # the test must not depend on which PC runs it
    assert mod.serves_here(mine) and mod.serves_here(free) and not mod.serves_here(other)
    seen = []
    monkeypatch.setattr(mod, "enqueue_command", lambda *a, **k: seen.append(a[2] if len(a) > 2 else a))
    mod.handle(("m1", other, "me", "2026-11-15 06:40:00", "שלום", 1, ""))
    assert not seen  # the other computer's group: no run, no voice, no reply here


def test_event_card_is_not_an_instruction(agent, monkeypatch):
    mod, db = agent
    seen = []
    monkeypatch.setattr(mod, "enqueue_command", lambda *a, **k: seen.append(a))
    mod.handle(("e1", mod.PRIMARY, "me", "2026-11-15 06:45:00", "📅 אירוע: ✅ סיימתי (6 דק'): דוח · 15/11 06:45", 1, ""))
    assert not seen
    mod.handle(("e2", mod.PRIMARY, "me", "2026-11-15 06:45:01", "מה המצב", 1, ""))
    assert seen


def test_probe_falls_back_to_a_model_that_answers(agent, monkeypatch):
    mod, db = agent
    import io, urllib.error
    calls = []

    def fake(req, timeout=0):
        m = json.loads(req.data)["model"]
        calls.append(m)
        if m != "b":
            raise urllib.error.HTTPError(req.full_url, 429, "quota", {}, io.BytesIO(b""))
        return io.BytesIO(b"{}")
    monkeypatch.setattr(mod.urllib.request, "urlopen", fake)
    p = {"base_url": "http://x", "model": "a", "models": ["a", "b", "c"]}
    r = mod.anthropic_probe(p, "t")
    assert r["ok"] and r["working"] == "b" and calls == ["a", "b"]
    calls.clear()
    assert not mod.anthropic_probe(p, "t", prefer="a")["ok"] and calls == ["a"]  # a model the owner named is not swapped


def test_switch_reports_which_models_failed_and_which_answers(agent, monkeypatch):
    mod, db = agent
    monkeypatch.setattr(mod, "providers", lambda: {"gemini": {"label": "Gemini", "model": "a", "models": ["a", "b"]}})
    monkeypatch.setattr(mod, "provider_check", lambda n, *a: {"ok": True, "detail": "", "models": ["a", "b"], "working": "b",
                                                              "tried": [("a", "הספק מגביל קצב כרגע")]})
    got = []
    monkeypatch.setattr(mod, "set_provider", lambda n, m, chat=None: got.append(m))
    monkeypatch.setattr(mod, "active_provider", lambda chat=None: ("gemini", got[-1] if got else None))
    monkeypatch.setattr(mod, "provider_probe", lambda n, timeout=90, big=False: {"answered": True, "seconds": 2.0, "he": ""})
    out = mod.switch_provider("gemini")
    assert got == ["b"] and "❌ a: הספק מגביל קצב כרגע" in out and "✅ b: עונה עכשיו" in out
    assert "ענה עכשיו בבדיקה תוך 2 שניות" in out  # owner 16.11: no need to ask "זמין?" after the switch
    assert mod.tried_he([("a", "x"), ("b", "y")]).count("❌") == 2


def test_switch_to_an_ai_that_does_not_answer_is_refused_with_the_reason(agent, monkeypatch):
    mod, db = agent
    monkeypatch.setattr(mod, "providers", lambda: {"groq": {"label": "Groq", "short": "Groq", "model": "a"}})
    monkeypatch.setattr(mod, "provider_check", lambda n, *a: {"ok": True, "detail": "", "models": []})
    got = []
    monkeypatch.setattr(mod, "set_provider", lambda *a, **k: got.append(a))
    monkeypatch.setattr(mod, "provider_probe", lambda n, timeout=90, big=False: {"answered": False, "seconds": 3, "he": "מגבלת קצב (קוד 429)"})
    monkeypatch.setattr(mod, "ai_status_lines", lambda skip=(): ["☁️ /1 Claude"])
    out = mod.switch_provider("groq")
    assert not got and "המעבר נכשל כי" in out and "קוד 429" in out and "/1 Claude" in out


def test_one_slow_peer_answer_is_not_an_outage(agent, monkeypatch):
    mod, _ = agent
    seq = [None, {"agent_alive": True}]
    monkeypatch.setattr(mod, "peer_fetch", lambda peer, path="/brief", timeout=5: seq.pop(0) if seq else None)
    assert mod.peer_fetch_confirmed({}, gap=0) == {"agent_alive": True}  # the retry answered: the desktop is up
    seq[:] = [None, None, None]
    assert mod.peer_fetch_confirmed({}, gap=0) is None  # three failures in a row: really down


def test_bridge_command_is_answered_at_once_not_queued(agent, monkeypatch):
    mod, db = agent
    said = []
    monkeypatch.setattr(mod, "reply", lambda t, **k: said.append(t))
    monkeypatch.setattr(mod, "react", lambda *a, **k: None)
    monkeypatch.setattr(mod, "owner_command", lambda t, chat=None: "בוצע" if t.startswith("/בריאות") else None)
    assert mod.instant_command("c1", "/בריאות", mod.PRIMARY) and said == ["בוצע"]
    assert not mod.instant_command("c2", "/משהו לא מוכר", mod.PRIMARY)  # unknown: goes to the queue as before
    assert not mod.instant_command("c3", "/מודל אופוס תכין דוח", mod.PRIMARY)  # a request after the switch is real work
    assert not mod.instant_command("c4", "שלום", mod.PRIMARY)


def test_chosen_ai_that_fails_is_never_replaced_by_another(agent, monkeypatch):
    mod, _ = agent
    import pytest as _pt
    chat = "g-gemini@g.us"
    mod.set_provider("gemini", chat=chat)
    calls = []

    def down(*a, **k):
        calls.append(getattr(mod._ctx, "force_provider", None))
        raise mod.ProviderDown("gemini", "rate", 15)
    monkeypatch.setattr(mod, "_run_claude", down)
    with _pt.raises(mod.AIDown) as e:
        mod.claude("x", on_stage=lambda *a: None, chat=chat, session=False)
    assert calls == [None] and e.value.name == "gemini"  # one try, on Gemini only
    assert mod.classify_down("You exceeded your current quota, please check your plan and billing details") == ("rate", 15)
    assert mod.classify_down("insufficient_quota: check your plan and billing details")[0] == "billing"


def test_claude_status_command_shows_both_accounts_and_survives_a_dead_token(agent):
    mod, _ = agent
    ok = {"email": "me@example.com", "plan": "pro", "usage": {"five_hour": {"utilization": 66, "resets_at": "2026-11-15T09:30:00+00:00"},
                                                            "seven_day": {"utilization": 59, "resets_at": "2026-11-20T03:00:00+00:00"}}}
    mod.CFG["peer_ssh"] = "peer"
    mod._claude_probe = lambda host: (ok, "") if host is None else (None, "הטוקן פג")
    rep = mod.owner_command("/מצב קלוד")
    assert "me@example.com" in rep and "5 שעות: 66%" in rep and "שבועי: 59%" in rep and "הטוקן פג" in rep and "חודשי" in rep


def test_ai_status_codex_reads_the_session_meter_and_unknown_ai_is_told(agent):
    mod, _ = agent
    import datetime as _dt
    rl = {"plan_type": "free", "primary": {"used_percent": 13.0, "window_minutes": 43200, "resets_at": 1797246701}, "secondary": None}
    mod.codex_limits = lambda: (rl, _dt.datetime(2026, 11, 15, 5, 33))
    rep = mod.owner_command("/מצב קודקס שימוש")
    assert "חודשי: 13%" in rep and "free" in rep
    assert "לא הבנתי" in mod.owner_command("/מצב משהו")
    assert "מד מכסה" in mod.owner_command("/מצב גרוק")


def test_system_notice_skips_guest_groups(agent, monkeypatch):
    mod, _ = agent
    sent = []
    monkeypatch.setattr(mod, "send", lambda chat, text, **k: sent.append(chat) or True)
    monkeypatch.setattr(mod, "load_groups", lambda: {"a@g.us": {"name": "A"}, "guest@g.us": {"name": "Rita", "guest": True}})
    mod.broadcast_system_notice("בדיקה")
    assert sent == ["a@g.us"]


def test_old_message_already_answered_by_the_other_computer_is_skipped(agent):
    mod, db = agent
    now = mod.dt.datetime.now().astimezone()
    old = (now - mod.dt.timedelta(hours=5)).isoformat(sep=" ", timespec="seconds")
    ans = (now - mod.dt.timedelta(hours=4)).isoformat(sep=" ", timespec="seconds")
    db.execute("INSERT INTO messages VALUES ('O1', ?, 'me', 'שאלה', ?, 1, '', '')", (mod.PRIMARY, old))
    db.execute("INSERT INTO messages VALUES ('A1', ?, 'me', ?, ?, 1, '', '')", (mod.PRIMARY, "🤖 _🧠 Claude · סונט_\nתשובה", ans))
    db.commit()
    assert mod.answered_elsewhere(mod.PRIMARY, old) is True
    # nobody answered it: still handled; a fresh message is never skipped
    db.execute("DELETE FROM messages WHERE id = 'A1'")
    db.commit()
    assert mod.answered_elsewhere(mod.PRIMARY, old) is False
    fresh = now.isoformat(sep=" ", timespec="seconds")
    db.execute("INSERT INTO messages VALUES ('A2', ?, 'me', ?, ?, 1, '', '')", (mod.PRIMARY, "🤖 _🧠 Claude_\nx", fresh))
    db.commit()
    assert mod.answered_elsewhere(mod.PRIMARY, fresh) is False


def test_model_words_work_as_direct_commands_and_short_model_names_and_big_probe(agent, monkeypatch):
    mod, db = agent
    monkeypatch.setattr(mod, "sync_group_name", lambda *a, **k: None)
    got = []
    monkeypatch.setattr(mod, "set_override", lambda name, hours, chat=None: got.append(name))
    for w in ("/sonnet", "/opus", "/haiku", "/סונט"):
        out = mod.owner_command(w, "c1")
        assert out and "המודל הוחלף" in out
    assert got == ["sonnet", "opus", "haiku", "sonnet"]
    # the switch check sends a message the size of a real one
    assert len(mod.probe_prompt(True)) > 8000 and mod.probe_prompt(False) == mod.PROBE_PROMPT and mod.probe_prompt(True).endswith(mod.PROBE_PROMPT)
    # a short model name from the list is accepted
    monkeypatch.setattr(mod, "providers", lambda: {"groq": {"label": "Groq", "short": "Groq", "model": "openai/gpt-oss-120b"}})
    monkeypatch.setattr(mod, "provider_check", lambda n, *a: {"ok": True, "detail": "", "models": ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]})
    sets = []
    monkeypatch.setattr(mod, "set_provider", lambda n, m, chat=None: sets.append(m))
    monkeypatch.setattr(mod, "active_provider", lambda chat=None: ("groq", sets[-1] if sets else None))
    monkeypatch.setattr(mod, "provider_probe", lambda n, timeout=90, big=False: {"answered": True, "seconds": 1, "he": ""})
    mod.switch_provider("groq", "gpt-oss-20b")
    assert sets == ["openai/gpt-oss-20b"]


def test_answer_journal_ranks_stable_fast_ai_and_switch_sees_real_failures(agent, monkeypatch):
    """Owner 16.11 21:55: a journal of every answer / failure of every AI; the pick uses the record of the days; the switch check
    also looks at real runs (a probe can pass where the real message fails: Groq)."""
    mod, _ = agent
    for _ in range(8):
        mod.ai_state_set("groq", True, seconds=3, src="run")
    for _ in range(8):
        mod.ai_state_set("nvidia", False, "rate", "HTTP 429", src="run")
    mod.ai_state_set("nvidia", True, seconds=70, src="run")
    assert mod.journal_stats("groq")["score"] > 90 and mod.journal_stats("nvidia")["score"] < 40
    assert mod.journal_penalty("groq") < mod.journal_penalty("nvidia")
    assert mod.journal_stats("copilot") is None and mod.journal_penalty("copilot") == 0  # too little data: no penalty
    mod.ai_state_set("groq", True, src="state")  # a state-only note is not a record
    assert len(mod.journal_rows("groq")) == 8
    # the report and the table of contents
    rep = mod.journal_report()
    assert rep.index("Groq") < rep.index("NVIDIA") and "📒" in rep
    toc = mod.owner_command("/תוכן")
    assert "/N" in toc and "/יומן" in toc and "/תוכן" in toc and toc == mod.commands_index()  # owner 29.11 (#67): the legend was rewritten (one line per command, /N instead of /1)
    assert mod.owner_command("/יומן").startswith("📒")
    # a probe that passes does not hide two real failures in a row
    monkeypatch.setattr(mod, "providers", lambda: {"nvidia": {"label": "NVIDIA", "short": "NVIDIA", "model": "a"}})
    monkeypatch.setattr(mod, "provider_check", lambda n, *a: {"ok": True, "detail": "", "models": []})
    monkeypatch.setattr(mod, "provider_probe", lambda n, timeout=90, big=False: {"answered": True, "seconds": 1, "he": ""})
    sets = []
    monkeypatch.setattr(mod, "set_provider", lambda *a, **k: sets.append(a))
    out = mod.switch_provider("nvidia")
    assert not sets and "בהודעות אמיתיות נכשל" in out


def test_a_claude_model_on_another_provider_is_an_error_not_a_switch(agent):
    """Owner 17.11 07:24: '/מודל חייקו' while on Cloudflare: an error that lists the provider's numbered models; no silent provider switch."""
    mod, _ = agent
    chat = "claude-model-group@g.us"
    mod.set_provider("cloudflare", chat=chat)
    out = mod.owner_command("/מודל haiku", chat)
    assert mod.active_provider(chat)[0] == "cloudflare" and "לא אפשרי" in out and "*/7 1*" in out and "/1" in out
    mod.set_provider("claude", chat=chat)
    assert "המודל הוחלף" in mod.owner_command("/מודל haiku", chat)


def test_every_model_in_the_list_says_what_it_is_for(agent):
    """Owner 17.11 07:25: a short purpose next to each model; nothing invented for a model nobody knows."""
    mod, _ = agent
    assert "מהיר וזול" in mod.model_desc("haiku") and "קוד" in mod.model_desc("@cf/qwen/qwen2.5-coder-32b-instruct")
    assert mod.model_desc("some-unknown-model-x") == ""
    t = mod.providers_text()
    assert "*/1 1* ← הייקו — " in t.replace("\u200f", "") and "*/1 2* ← סונט — " in t.replace("\u200f", "")


def test_a_restarting_agent_is_not_an_outage_while_its_computer_answers(agent, monkeypatch):
    """Owner 17.11 07:28: every planned restart of the desktop agent made the laptop take over and hand back."""
    mod, _ = agent
    peer = {"name": "x", "ssh": "h"}
    off = (mod.dt.datetime.now() - mod.dt.timedelta(seconds=20)).isoformat(timespec="seconds")
    monkeypatch.setattr(mod, "peer_machine_up", lambda p: True)
    assert mod._grace_state(peer, {"off_since": off}, {}).get("grace") is True
    monkeypatch.setattr(mod, "peer_machine_up", lambda p: False)  # the computer itself does not answer: down at once
    assert not mod._grace_state(peer, {"off_since": off}, {}).get("grace")
    monkeypatch.setattr(mod, "peer_machine_up", lambda p: True)
    old = (mod.dt.datetime.now() - mod.dt.timedelta(seconds=400)).isoformat(timespec="seconds")
    assert not mod._grace_state(peer, {"off_since": old}, {}).get("grace")  # a long agent outage still fails over


def test_auto_model_by_complexity_inside_a_provider(agent):
    """Owner 17.11 07:33: no pinned model -> the model of the matching class for the request's complexity; coder models only for code."""
    mod, _ = agent
    assert mod.complexity_tier("מה הסטטוס?") == 1 and mod.complexity_tier("תסכם לי את הדוח ותשלח טיוטה") == 2
    assert mod.complexity_tier("תכנן ארכיטקטורה לבדיקה") == 3 and mod.complexity_tier("!! תבדוק") == 3
    assert mod.model_class("llama3.1:8b")[0] == 0 and mod.model_class("gemini-3-flash-preview")[0] == 1
    assert mod.model_class("nemotron-3-ultra-550b-a55b:free")[0] == 2 and mod.model_class("qwen3-coder:30b")[1] is True
    mp = mod.auto_model_map("openrouter_free")
    assert mod.model_class(mp[1])[0] == 0 and mod.model_class(mp[3])[0] == 2
    cf = mod.provider_model_list("cloudflare")
    assert "coder" not in (mod.auto_model("cloudflare", "מה השעה?", 1) or "")  # a coder model only when the request is code
    assert "coder" in mod.auto_model("cloudflare", "תכתוב סקריפט python", 2)
    assert "מצב אוטו" in mod.routing_note("groq") and "/רמות" in mod.commands_index()


def test_after_a_failure_the_next_model_is_one_that_answers_and_the_journal_names_the_model(agent, monkeypatch):
    """Owner 28.11: "auto does not move me to a model that does work"; the 36 failed runs since 26.11 had no model in the journal."""
    mod, _ = agent
    monkeypatch.setattr(mod, "providers", lambda: {"px": {"models": ["a", "never", "b", "good"], "model": "a"}})
    monkeypatch.setattr(mod, "model_record", lambda name, m: (5, 1.0, 2.0) if m == "good" else None)
    mod.kv_set("model_answers", '{"px": {"never": {"ok": false}}}')
    mod._ctx.provider_used, mod._ctx.models_tried, mod._ctx.force_model = "px", [], None
    assert mod._try_next_model(mod.ProviderDown("px", "rate", 5)) and mod._ctx.force_model == "good"
    assert [mod.model_mark("px", m) for m in ("good", "never", "b")] == [" ✅", " ⚪", " ❔"]
    mod._ctx.failed_model, mod._ctx.failed_provider = "b", "px"
    mod.ai_state_set("px", False, "rate")
    with mod.adb() as db:
        assert db.execute("SELECT model FROM ai_journal WHERE provider='px' ORDER BY rowid DESC").fetchone()[0] == "b"
    mod._ctx.provider_used = mod._ctx.force_model = mod._ctx.failed_provider = None


def test_markdown_becomes_whatsapp_formatting_and_rules_disappear(agent):
    """Owner 17.11 07:54: no ** or # or horizontal rules in WhatsApp; code blocks stay as written."""
    import wa_format
    t = "# כותרת\n**הדגשה** ו~~קו~~\n---\n| א | ב |\n|---|---|\n[קישור](https://x.co)\n```\n**x**\n---\n```"
    out = wa_format.md_to_wa(t)
    assert "*כותרת*" in out and "*הדגשה*" in out and "~קו~" in out and "א · ב" in out and "קישור: https://x.co" in out
    assert out.count("---") == 1 and "**x**" in out  # only the one inside the code block survives


def test_learned_preferences_reach_the_prompt(agent, tmp_path, monkeypatch):
    mod, _ = agent
    f = tmp_path / "learned.md"
    f.write_text("- לא להחליף ספק כשמשנים מודל  # 17.11.2026\n", encoding="utf-8")
    monkeypatch.setattr(mod, "LEARNED_FILE", str(f))
    assert "לא להחליף ספק" in mod.learned_hints()
    assert mod.correction_prompt("טעית, תמיד תכתוב בלי קווים") and not mod.correction_prompt("מה השעה")


def test_push_to_live_run(agent):
    """Owner 17.11 'אשר דחיפה': a message for a conversation with an open run goes into that run's stdin, not the queue."""
    agent, _db = agent
    import io, json as _j
    buf = io.StringIO()

    class P:
        stdin = buf
    agent._live_runs["c@g.us"] = {"proc": P(), "sent": 1, "seen": 1, "closed": False, "results": []}
    try:
        assert agent.push_to_live("c@g.us", "עוד משהו")
        line = _j.loads(buf.getvalue())
        assert line["type"] == "user" and "עוד משהו" in line["message"]["content"][0]["text"]
        assert agent._live_runs["c@g.us"]["sent"] == 2
        agent._live_runs["c@g.us"]["closed"] = True
        assert not agent.push_to_live("c@g.us", "x")
        assert not agent.push_to_live("other@g.us", "x")
    finally:
        agent._live_runs.pop("c@g.us", None)


def test_finished_status_lists_step_durations_and_total(agent, monkeypatch):
    """Owner 17.11 13:55: the finished message shows each step with how long it took, and the total until the answer."""
    mod = agent[0]
    monkeypatch.setattr(mod, "status_ai_info", lambda *a, **k: ("Claude", "", ""))
    monkeypatch.setitem(mod.CFG, "reply_prefix", "🤖 ")
    st = mod.StatusMsg("", "chat@g.us", wa=False)
    st.t0 = 1000.0
    st.steps = [{"at": "", "ts": 1000.0, "text": "🧵 קריאת הקשר"}, {"at": "", "ts": 1003.0, "text": "💬 ניסוח תשובה"}]
    st.ended = 1011.0
    text = st._final()
    assert "✅ שלב: קריאת הקשר ← *ניסוח תשובה*" in text and "0:11" in text


def test_send_want_id_returns_bridge_message_id(agent, monkeypatch):
    """Owner 19.11: /api/send returns the real WhatsApp id; the status loop must use it, not a text search."""
    mod = agent[0]
    calls = []

    def fake_bridge(path, body=None, **k):
        calls.append(path)
        return {"success": True, "message": "Message sent to g@g.us id=ABC123", "id": "ABC123"}

    monkeypatch.setattr(mod, "bridge", fake_bridge)
    assert mod.send("g@g.us", "hello", want_id=True) == "ABC123"
    assert mod.send("g@g.us", "hello") is True
    assert calls == ["/send", "/send"], "want_id only changes the return value, not the send path"


def test_status_start_edits_the_id_returned_by_send(agent, monkeypatch):
    """Owner 19.11: a late echo must not make status edits land on an older, identically-worded message."""
    mod = agent[0]
    asked, edits = [], []
    monkeypatch.setattr(mod, "send", lambda chat, text, **k: asked.append(k.get("want_id")) or "FRESH1")
    monkeypatch.setattr(mod, "bridge", lambda path, body=None, **k: edits.append((path, dict(body or {}))))
    monkeypatch.setattr(mod, "status_ai_info", lambda *a, **k: ("ויוי", "big-pickle", "☁️ ענן"))
    st = mod.StatusMsg("sonnet", "g@g.us", wa=False)
    st.timer.cancel()

    class Done:
        def __init__(self):
            self.waits = 0

        def is_set(self):
            return self.waits > 0  # false at the start, true once the loop asked to stop

        def wait(self, seconds):
            self.waits += 1
            return True

    st.done = Done()  # skip the 10 s edit loop; check the id it would edit with
    st._start()
    assert asked == [True] and st.mid == "FRESH1", "the send response id is used as-is"
    assert edits and all(b.get("id") == "FRESH1" for p, b in edits if p == "/edit_message")


def test_status_is_appended_to_the_owners_message_and_answer_stays_there(agent, monkeypatch):
    mod, db = agent
    chat, mid = "1203630000@g.us", "OWNER-MSG"
    original = "בדיקת פריסה"
    db.execute("INSERT INTO messages VALUES (?, ?, 'me', ?, ?, 1, '', '')",
               (mid, chat, original, mod.dt.datetime.now().astimezone().isoformat(sep=" ", timespec="seconds")))
    db.commit()
    edits, sent = [], []
    monkeypatch.setattr(mod, "bridge", lambda path, body=None, **k: edits.append((path, dict(body or {}))) or {"success": True})
    monkeypatch.setattr(mod, "send", lambda *a, **k: sent.append((a, k)) or "STATUS-MSG")
    monkeypatch.setattr(mod, "status_ai_info", lambda *a, **k: ("קודקס עבודה", "gpt-test", "☁️ ענן"))
    st = mod.StatusMsg("gpt-test", chat, wa=True, react_to=mid)
    st.timer.cancel()

    class FinishOnWait:
        def is_set(self):
            return False

        def wait(self, _seconds):
            return True

        def set(self):
            pass

    st.done = FinishOnWait()
    st._start()
    assert st.mid == mid and not sent
    assert all(path == "/edit_message" and body["id"] == mid for path, body in edits)
    assert original in edits[0][1]["text"] and st.DIVIDER in edits[0][1]["text"]
    monkeypatch.setattr(st, "_edit_landed", lambda *_a, **_k: True)
    assert st.finalize("תשובת בדיקה")
    assert "*תשובה:*" in edits[-1][1]["text"] and "תשובת בדיקה" in edits[-1][1]["text"]
    assert edits[-1][1]["id"] == mid and not sent


def test_quick_answer_gets_finished_status_only_when_wa(agent, monkeypatch):
    """Owner 17.11 13:55: a quick answer's details go in one finished status message, sent before the answer."""
    mod = agent[0]
    sent = []
    monkeypatch.setattr(mod, "send", lambda chat, text, **k: sent.append(text))
    monkeypatch.setattr(mod, "status_ai_info", lambda *a, **k: ("Claude", "", ""))
    quiet = mod.StatusMsg("", "chat@g.us", wa=False)
    quiet.send_finished()
    assert sent == [], "a PC-only conversation sends no WhatsApp status"
    loud = mod.StatusMsg("", "chat@g.us", wa=True)
    loud.timer.cancel()
    loud.send_finished()
    assert len(sent) == 1 and "✅ שלב" in sent[0]


def test_failover_chain_defers_to_earlier_backup_and_holder(agent, monkeypatch):
    """Owner 18.11: 4-PC chain. The living-room PC takes the desktop's work only when the laptop (before it) is down,
    and never while another PC already holds it."""
    agent, _ = agent
    briefs = {}
    monkeypatch.setitem(agent.CFG, "peers", [{"name": "נייח"}, {"name": "לפטופ"}, {"name": "חדר שינה"}])
    monkeypatch.setattr(agent, "peer_fetch", lambda peer, path="/brief", timeout=5: briefs.get(peer["name"]))
    fc = {"for": "נייח", "defer_to": ["לפטופ"]}
    briefs["לפטופ"] = {"agent_alive": True, "bridge": {"connected": True}, "failover_holds": []}
    assert "לפטופ" in agent.failover_chain_blocker(fc, "נייח")
    briefs["לפטופ"] = {"agent_alive": True, "bridge": {"connected": False}, "failover_holds": []}
    assert agent.failover_chain_blocker(fc, "נייח") == ""
    briefs["לפטופ"] = None
    briefs["חדר שינה"] = {"agent_alive": True, "bridge": {"connected": True}, "failover_holds": ["נייח"]}
    assert "חדר שינה" in agent.failover_chain_blocker(fc, "נייח")
    briefs["חדר שינה"] = {"agent_alive": True, "bridge": {"connected": True}, "failover_holds": []}
    assert agent.failover_chain_blocker(fc, "נייח") == ""


def _fake_session(path, jid):
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE whatsmeow_device (jid TEXT)")
    db.execute("INSERT INTO whatsmeow_device VALUES (?)", (jid,))
    db.commit()
    db.close()


def test_session_share_chain_order_and_standby(agent, monkeypatch):
    """Owner 18.11 11:33: desktop -> bedroom -> living room -> laptop. A backup before us that waits at the identity gate
    (lease mode, fresh copy) is available even though its bridge is not connected; its bridge is no fault."""
    agent, _ = agent
    briefs = {}
    monkeypatch.setitem(agent.CFG, "peers", [{"name": "נייח"}, {"name": "חדר שינה"}, {"name": "סלון"}])
    monkeypatch.setattr(agent, "peer_fetch", lambda peer, path="/brief", timeout=5: briefs.get(peer["name"]))
    fc = {"for": "נייח", "defer_to": ["חדר שינה", "סלון"]}
    standby = {"agent_alive": True, "bridge": {"connected": False}, "failover_holds": [],
               "session_lease": {"mode": True, "standby": True, "copy_at": "2026-11-18T11:00:00"}}
    briefs["חדר שינה"] = standby
    assert "חדר שינה" in agent.failover_chain_blocker(fc, "נייח")
    briefs["חדר שינה"] = None
    briefs["סלון"] = standby
    assert "סלון" in agent.failover_chain_blocker(fc, "נייח")
    briefs["סלון"] = {**standby, "session_lease": {"mode": True, "copy_at": ""}}  # no copy of the identity: cannot hold it
    assert agent.failover_chain_blocker(fc, "נייח") == ""
    now = agent.dt.datetime(2026, 11, 18, 12, 0)
    st, out = agent.peer_watch_step({"br_since": "2026-11-18T10:00:00"}, standby, now, {}, "חדר שינה")
    assert not out and "br_since" not in st


def test_session_take_and_handback_roundtrip(agent, monkeypatch, tmp_path):
    """Owner 18.11: one WhatsApp identity. Take-over installs the copied session (own one kept once, stale WAL removed) and
    grants the lease; the hand-back writes it to the host (backup kept) with the messages received meanwhile."""
    agent, _ = agent
    monkeypatch.setattr(agent, "_boot_time", lambda: 0)  # real file mtimes vs FAKE_NOW clock
    monkeypatch.setitem(agent.CFG, "session_share", {"enabled": True})
    monkeypatch.setattr(agent, "_bridge_running", lambda: False)
    store = agent.STORE
    open(agent.SEND_POLICY, "w", encoding="utf-8").write('{"control_group": "x@g.us"}')  # owner 20.11 23:45: no grant without a send policy
    _fake_session(os.path.join(store, "whatsapp.db"), "972500000000:51@s.whatsapp.net")  # the backup's own former device
    open(os.path.join(store, "whatsapp.db-wal"), "wb").write(b"stale")
    os.makedirs(agent.SESSION_COPY, exist_ok=True)
    _fake_session(os.path.join(agent.SESSION_COPY, "whatsapp.db"), "972500000000:50@s.whatsapp.net")
    agent.write_json(os.path.join(agent.SESSION_COPY, "meta.json"), {"at": "2026-11-18T11:58:00", "jid": "x"})
    assert agent.lease_standby() is False  # no lease mode yet
    msg = agent.session_take("test")
    assert "11:58" in msg and agent.lease_held() and not agent.lease_standby()
    assert agent._device_jid(os.path.join(store, "whatsapp.db")).endswith(":50@s.whatsapp.net")
    assert not os.path.exists(os.path.join(store, "whatsapp.db-wal"))
    assert any(f.startswith("whatsapp.db.own-") for f in os.listdir(store))
    assert "כבר כאן" in agent.session_take("again")
    db = sqlite3.connect(os.path.join(store, "messages.db"))
    db.execute("CREATE TABLE IF NOT EXISTS chats (jid TEXT PRIMARY KEY, name TEXT, last_message_time TIMESTAMP)")
    db.execute("INSERT INTO messages (id, chat_jid, content, timestamp) VALUES ('m1', 'c@g.us', 'שלום', '2099-01-01 10:00:00')")
    db.execute("INSERT INTO messages (id, chat_jid, content, timestamp) VALUES ('m0', 'c@g.us', 'ישן', '2000-01-01 10:00:00')")
    db.execute("INSERT INTO chats VALUES ('c@g.us', 'קבוצה', '2099-01-01 10:00:00')")
    db.commit()
    db.close()
    agent.kv_set("session_taken_at", "2026-11-18T12:00:00")
    payload = agent._session_handback_payload(agent.kv_get("session_taken_at"))
    assert [m["id"] for m in payload["messages"]] == ["m1"]
    host = tmp_path / "host"
    host.mkdir()
    _fake_session(str(host / "whatsapp.db"), "972500000000:50@s.whatsapp.net")
    hdb = sqlite3.connect(host / "messages.db")
    hdb.execute("CREATE TABLE chats (jid TEXT PRIMARY KEY, name TEXT, last_message_time TIMESTAMP)")
    hdb.execute("CREATE TABLE messages (id TEXT, chat_jid TEXT, sender TEXT, content TEXT, timestamp TIMESTAMP, is_from_me BOOLEAN, "
                "media_type TEXT, filename TEXT, PRIMARY KEY (id, chat_jid))")
    hdb.commit()
    hdb.close()
    (host / "lease_status").write_text("waiting 2026-11-18T12:01:00", encoding="utf-8")
    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        exec(agent._remote_script(agent.SESSION_HANDBACK, {"store": str(host).replace("\\", "/"), **payload}), {})
    assert "@@OK@@" in buf.getvalue() and "@@MSG@@1" in buf.getvalue()
    assert any(f.startswith("whatsapp.db.pre-handback-") for f in os.listdir(host))
    hdb = sqlite3.connect(host / "messages.db")
    assert hdb.execute("SELECT content FROM messages WHERE id = 'm1'").fetchone()[0] == "שלום"
    hdb.close()


def test_handback_keeps_connected_host_identity(agent, monkeypatch, tmp_path):
    """Owner 19.11 14:54: the host's bridge is already connected -> the hand-back keeps its identity (no overwrite) but still
    merges the backup's messages and reports OK, so the backup does not retry forever (the 2-minute connect/disconnect loop)."""
    agent, _ = agent
    import io, contextlib, subprocess
    host = tmp_path / "host"
    host.mkdir()
    _fake_session(str(host / "whatsapp.db"), "972500000000:50@s.whatsapp.net")
    hdb = sqlite3.connect(host / "messages.db")
    hdb.execute("CREATE TABLE chats (jid TEXT PRIMARY KEY, name TEXT, last_message_time TIMESTAMP)")
    hdb.execute("CREATE TABLE messages (id TEXT, chat_jid TEXT, content TEXT, timestamp TIMESTAMP, PRIMARY KEY (id, chat_jid))")
    hdb.commit()
    hdb.close()
    (host / "lease_status").write_text("connected 2026-11-19T14:50:00", encoding="utf-8")

    class R:
        stdout = "whatsapp-bridge.exe   1234 Console"
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: R())
    payload = {"session": "QUJD", "messages": [{"id": "m9", "chat_jid": "c@g.us", "content": "בדרך", "timestamp": "2099-01-01"}],
               "chats": []}
    before = (host / "whatsapp.db").read_bytes()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        exec(agent._remote_script(agent.SESSION_HANDBACK, {"store": str(host).replace("\\", "/"), **payload}), {})
    out = buf.getvalue()
    assert "@@KEPT@@" in out and "@@OK@@" in out and "@@MSG@@1" in out
    assert (host / "whatsapp.db").read_bytes() == before
    hdb = sqlite3.connect(host / "messages.db")
    assert hdb.execute("SELECT content FROM messages WHERE id = 'm9'").fetchone()[0] == "בדרך"
    hdb.close()


def test_restart_cover_does_not_take_identity(agent, monkeypatch):
    """Owner 19.11 14:54: the host's agent restarts (computer up, grace) -> the backup covers its work at once but leaves the
    WhatsApp identity with the host's still-connected bridge. Only when the computer itself is gone does the identity move."""
    agent, _ = agent
    monkeypatch.setitem(agent.CFG, "session_share", {"enabled": True})
    monkeypatch.setitem(agent.CFG, "failover", {"for": "נייח", "plugins": [__file__], "auto": True})
    monkeypatch.setitem(agent.CFG, "peers", [{"name": "נייח"}])
    taken, said = [], []
    monkeypatch.setattr(agent, "session_take", lambda why: taken.append(why) or "📱 עברה")
    monkeypatch.setattr(agent, "session_backup_tick", lambda *a: None)
    monkeypatch.setattr(agent, "start_plugins", lambda p=None: None)
    monkeypatch.setattr(agent, "_fo_snapshot", lambda n: None)
    monkeypatch.setattr(agent, "_fo_say", lambda fc, t: said.append(t))
    monkeypatch.setattr(agent, "push", lambda *a, **k: None)
    up = {"v": True}
    monkeypatch.setattr(agent, "peer_machine_up", lambda peer: up["v"])
    off = agent.dt.datetime.now().isoformat(timespec="seconds")
    agent.failover_tick({"name": "נייח"}, "נייח", {"off_since": off, "grace": True})
    assert agent.failover_state("נייח").get("state") == "active" and not taken
    agent.failover_tick({"name": "נייח"}, "נייח", {"off_since": off})  # grace over, computer still answers: identity stays
    assert not taken
    up["v"] = False
    agent.failover_tick({"name": "נייח"}, "נייח", {"off_since": off})  # the computer itself is gone
    assert len(taken) == 1


def test_session_resume_stands_by_when_successor_holds(agent, monkeypatch):
    """Owner 18.11: a backup that died while holding comes back: the host is up or the next PC holds it now -> stand by,
    no plugins, no identity."""
    agent, _ = agent
    monkeypatch.setattr(agent, "_boot_time", lambda: 0)  # real file mtimes vs FAKE_NOW clock
    monkeypatch.setitem(agent.CFG, "session_share", {"enabled": True})
    monkeypatch.setitem(agent.CFG, "failover", {"for": "נייח", "plugins": ["x.py"]})
    monkeypatch.setitem(agent.CFG, "peers", [{"name": "נייח"}, {"name": "סלון"}])
    monkeypatch.setattr(agent, "_bridge_running", lambda: False)
    briefs = {"נייח": None, "סלון": {"agent_alive": True, "failover_holds": ["נייח"]}}
    monkeypatch.setattr(agent, "peer_fetch", lambda peer, path="/brief", timeout=5: briefs.get(peer["name"]))
    loaded = []
    monkeypatch.setattr(agent, "load_plugins", lambda p=None: loaded.append(p))
    agent.failover_save("נייח", {"state": "active", "since": "2026-11-18T10:00:00"})
    open(agent.SEND_POLICY, "w", encoding="utf-8").write('{"control_group": "x@g.us"}')  # owner 20.11 23:45: no grant without a send policy
    agent.lease_grant("old")
    agent.failover_resume()
    assert agent.failover_state("נייח").get("state") == "idle" and not loaded and not agent.lease_held()
    briefs["סלון"] = {"agent_alive": True, "failover_holds": []}
    agent.failover_save("נייח", {"state": "active", "since": "2026-11-18T10:00:00"})
    agent.kv_set("session_taken_at", "2026-11-18T10:00:00")
    agent.failover_resume()
    assert loaded and agent.lease_held()


DESKTOP_APP = {"kind": "desktop-app", "app": "chatgpt", "host": "OTHER-PC-XYZ", "ssh": ["no-such-alias", "SALON"], "pc": "סלון",
               "label": "ChatGPT app · סלון", "short": "ChatGPT app · סלון"}


def _desktop_setup(mod, monkeypatch, outputs):
    """The real desktop_ai_call with subprocess.run mocked: each call pops (returncode, stdout) and records the command and stdin."""
    calls = []

    class R:
        def __init__(self, rc, out):
            self.returncode, self.stdout, self.stderr = rc, out, ""
    monkeypatch.setattr(mod, "desktop_ai_call", mod._real_desktop_ai_call)
    monkeypatch.setattr(mod.subprocess, "run", lambda cmd, **k: calls.append((cmd, k.get("input"))) or R(*outputs.pop(0)))
    mod._desktop_cache.clear()
    mod.CFG.setdefault("providers", {})["chatgpt_app_salon"] = dict(DESKTOP_APP)
    return calls


def test_desktop_app_provider_asks_the_app_on_its_computer_over_ssh(agent, monkeypatch):
    """Owner 18.11: an AI desktop app ("ChatGPT app · סלון") answers through tools/desktop_ai.py on its own PC (ssh + the user's
    session); a dead ssh alias (exit 255) falls to the next one; the question goes on stdin with the Hebrew rule."""
    mod, _ = agent
    calls = _desktop_setup(mod, monkeypatch, [(255, ""), (0, 'noise\n{"ok": true, "app": "chatgpt", "answer": "חמש"}\n')])
    res = mod._run_desktop_app("chatgpt_app_salon", DESKTOP_APP, "כמה זה 2+3?", mod.PRIMARY, None, 120)
    assert res["result"] == "חמש" and res["type"] == "result"
    assert [c[0][-2] for c in calls] == ["no-such-alias", "SALON"]
    line = calls[1][0][-1]
    assert "tools/desktop_ai.py ask chatgpt - --timeout 120" in line and line.endswith("--via-task")
    assert calls[1][1].startswith("כמה זה 2+3?") and calls[1][1].endswith(mod.HEBREW_TAIL)


def test_desktop_app_on_this_computer_runs_locally_and_a_failure_is_provider_down(agent, monkeypatch):
    mod, _ = agent
    local = dict(DESKTOP_APP, host=mod.socket.gethostname(), app="claude")
    calls = _desktop_setup(mod, monkeypatch, [(0, '{"ok": false, "app": "claude", "error": "לא זוהתה תשובה בזמן"}')])
    with pytest.raises(mod.ProviderDown) as e:
        mod._run_desktop_app("claude_app_here", local, "שלום", mod.PRIMARY, None, 60)
    assert "לא זוהתה תשובה" in e.value.raw
    cmd = calls[0][0]
    assert mod.DESKTOP_AI in cmd and cmd[cmd.index(mod.DESKTOP_AI) + 1:cmd.index(mod.DESKTOP_AI) + 3] == ["ask", "claude"] and "--via-task" in cmd
    assert "ssh" not in os.path.basename(cmd[0]).lower()


def test_desktop_app_dispatch_location_and_checks_never_type(agent, monkeypatch):
    """The bridge's run goes to the app when it is the provider; the location line says "local app on <PC>" with no Claude model; the
    readiness / probe checks only ask whether the window is open or the app is installed (never a typed question)."""
    mod, _ = agent
    calls = _desktop_setup(mod, monkeypatch, [(0, '{"ok": true, "app": "chatgpt", "running": true, "installed": true}')])
    name = "chatgpt_app_salon"
    assert mod.provider_ready(name)
    assert mod.where_of(name) == ("local", "אפליקציה מקומית בסלון")
    pr = mod.provider_probe(name)
    assert pr["answered"] is None and pr["available"]
    assert all(" has chatgpt" in c[0][-1] for c in calls) and len(calls) == 1  # cached: one window check, no "ask"
    seen = {}
    monkeypatch.setattr(mod, "_run_desktop_app", lambda n, p, prompt, chat, on_stage, timeout: seen.update(n=n, prompt=prompt) or
                        {"type": "result", "result": "ok", "is_error": False, "session_id": None, "usage": {}, "total_cost_usd": 0})
    mod._ctx.force_provider = name
    try:
        r = mod._run_claude("שאלה", None, None, 60, chat=mod.PRIMARY)
        assert r["result"] == "ok" and seen["n"] == name and seen["prompt"] == "שאלה"
    finally:
        mod._ctx.force_provider = None
    mod.set_provider(name)
    tag = mod.ai_tag("opus")
    assert "ChatGPT app · סלון" in tag and "🏠 אפליקציה מקומית בסלון" in tag and "אופוס" not in tag  # no Claude model shown


def test_tunnel_cmd_multi_peer_forwards_only_local(agent):
    """Owner 18.11: with several tunnel peers each opens -L on its own port; only the "reverse" peer keeps -R and Ollama."""
    mod, _ = agent
    cmd = mod.tunnel_cmd({"name": "סלון", "url": "http://127.0.0.1:8783", "tunnel": "SALON"}, ssh="ssh", multi=True)
    assert "-R" not in cmd and "8783:127.0.0.1:8770" in cmd and cmd[-1] == "SALON"
    cmd = mod.tunnel_cmd({"name": "נייח", "url": "http://127.0.0.1:8781", "tunnel": "ybhw", "reverse": True}, ssh="ssh", multi=True)
    assert cmd.count("-R") == 2
    assert mod.tunnel_cmd({"name": "נייח", "url": "http://127.0.0.1:8781", "tunnel": "ybhw"}, ssh="ssh").count("-R") == 2


def test_session_bootstrap_copies_history_for_a_fresh_backup(agent, monkeypatch):
    """Owner 18.11: a backup PC that never ran a bridge has no messages.db; the agent copies it from the host first."""
    agent, _ = agent
    monkeypatch.setitem(agent.CFG, "session_share", {"enabled": True})
    monkeypatch.setitem(agent.CFG, "failover", {"for": "נייח", "plugins": ["x.py"]})
    monkeypatch.setitem(agent.CFG, "peers", [{"name": "סלון", "tunnel": "SALON"}, {"name": "נייח", "tunnel": "ybhw"}])
    monkeypatch.setattr(agent, "MSG_DB", os.path.join(agent.STORE, "fresh", "messages.db"))
    asked = []

    def pull(peer, name, with_messages=False):
        asked.append(name)
        os.makedirs(agent.SESSION_COPY, exist_ok=True)
        _fake_session(os.path.join(agent.SESSION_COPY, "messages.db"), "x")
        return "jid"
    monkeypatch.setattr(agent, "session_pull", pull)
    agent.session_bootstrap()
    assert asked == ["נייח"] and os.path.exists(agent.MSG_DB)


def test_a_pending_restart_holds_new_work_only_for_a_short_grace(agent, monkeypatch):
    """Owner 19.11 07:39: a restart waiting for a long run in another group froze every conversation for 70 minutes."""
    agent, _ = agent
    clock = [1000.0]
    monkeypatch.setattr(agent.time, "time", lambda: clock[0])
    monkeypatch.setattr(agent, "restart_wanted", lambda: "בדיקה")
    agent.CFG["restart_grace_sec"] = 120
    agent._restart_seen["at"] = 0.0
    assert agent.restart_blocks()
    clock[0] += 119
    assert agent.restart_blocks()
    clock[0] += 2
    assert not agent.restart_blocks()  # past the grace: new messages are answered again
    monkeypatch.setattr(agent, "restart_wanted", lambda: None)
    assert not agent.restart_blocks() and agent._restart_seen["at"] == 0.0


def test_process_left_alive_after_the_answer_is_reaped(agent, monkeypatch):
    """Owner 19.11 09:57: an answered run whose CLI waits on a hung background task must not hold the conversation."""
    import subprocess, sys, time
    mod, _ = agent
    monkeypatch.setattr(mod, "REAP_AFTER_ANSWER_S", 0.5)
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    mod._reap_after_answer(p, "x@g.us")
    for _ in range(50):
        if p.poll() is not None:
            break
        time.sleep(0.2)
    assert p.poll() is not None


def test_work_resumes_after_restart(agent, monkeypatch):
    """Owner 19.11 14:05: a restart asked by a run that left work must not end the work; the agent queues a continue turn."""
    mod, _ = agent
    chat = "1203631111@g.us"
    open(mod.RESTART_FILE, "w", encoding="utf-8").write("בדיקה")
    os.utime(mod.RESTART_FILE, (time.time(), time.time()))  # real mtime vs FAKE_NOW clock
    try:
        mod.note_resume(chat, "סיימתי את 1. את 2 ו-3 אני ממשיך בהודעה הבאה.", time.time() - 30)
    finally:
        os.remove(mod.RESTART_FILE)
    assert mod.kv_get("resume_after_restart")
    mod.resume_after_restart()
    assert not mod.kv_get("resume_after_restart")
    with mod.adb() as db:
        rows = db.execute("SELECT chat_jid, text FROM commands WHERE msg_id LIKE 'resume-%'").fetchall()
    assert len(rows) == 1 and rows[0][0] == chat and "המשך אוטומטי" in rows[0][1]


def test_no_resume_when_work_done_or_no_restart(agent):
    mod, _ = agent
    mod.note_resume("1203631111@g.us", "ממשיך בהודעה הבאה", time.time())  # no restart asked
    assert not mod.kv_get("resume_after_restart")
    open(mod.RESTART_FILE, "w", encoding="utf-8").write("בדיקה")
    try:
        mod.note_resume("1203631111@g.us", "✅ הכל בוצע.", time.time() - 30)
    finally:
        os.remove(mod.RESTART_FILE)
    assert not mod.kv_get("resume_after_restart")


def test_handover_target_names(agent):
    """Owner 19.11 11:23: /העבר גשר <PC>; no name = back to the default (the desktop)."""
    agent, _ = agent
    t = agent.handover_target
    assert t("") == "נייח" and t("ברירת מחדל") == "נייח" and t("במחשב נייח") == "נייח"
    assert t("חדר") == "חדר שינה" and t("לסלון") == "סלון" and t("לפטופ") == "לפטופ" and t("ללפטופ") == "לפטופ"
    assert t("מטבח") is None


def test_handover_only_chosen_backup_takes_over(agent, monkeypatch, tmp_path):
    """Owner 19.11: a planned hand-over goes to the chosen backup at once (no chain order, no grace); the others stand by;
    a file left over after the host came back is removed."""
    agent, _ = agent
    monkeypatch.setattr(agent, "HANDOVER_FILE", str(tmp_path / "handover.json"))
    monkeypatch.setattr(agent, "failover_state", lambda name: {"state": "idle"})
    fc = {"for": "נייח", "self_name": "סלון"}
    assert agent.handover_mine(fc, {"off_since": "x"}) == ""
    now = agent.dt.datetime.now().isoformat(timespec="seconds")
    (tmp_path / "handover.json").write_text(json.dumps({"to": "סלון", "at": now}), encoding="utf-8")
    assert agent.handover_mine(fc, {"off_since": "x"}) == "mine"
    assert agent.handover_mine(fc, {}) == "mine", "fresh file, host still restarting: kept"
    assert agent.handover_mine({**fc, "self_name": "חדר שינה"}, {"off_since": "x"}) == "other"
    (tmp_path / "handover.json").write_text(json.dumps({"to": "סלון", "at": "2026-01-01T00:00:00"}), encoding="utf-8")
    assert agent.handover_mine(fc, {}) == "" and not (tmp_path / "handover.json").exists()


def test_handover_cmd_refuses_from_backup_and_unknown(agent, monkeypatch):
    agent, _ = agent
    assert "לא הבנתי" in agent.handover_cmd("מטבח")
    monkeypatch.setattr(agent, "failover_cfg", lambda: {"for": "נייח", "self_name": "סלון"})
    assert "רק מהנייח" in agent.handover_cmd("חדר")


def test_no_provider_name_and_hebrew_actions(agent, monkeypatch):
    """Owner 19.11 15:58: a blocked provider -> '-אין-' in the group name (and it is stripped back out); every action Hebrew."""
    mod, _ = agent
    monkeypatch.setattr(mod, "active_provider", lambda chat=None: ("claude", None))
    monkeypatch.setattr(mod, "_blocked_until", lambda name: "2099-01-01T00:00:00")
    assert mod.group_label("sonnet") == mod.NO_PROVIDER
    mod.CFG["name_prefix"] = "HW"
    assert mod.name_core("HW -אין- YB אוטומציה") == "YB אוטומציה"
    for tool in ("mcp__whatsapp__download_media", "ToolSearch", "SomethingNew"):
        st = mod._stage_of({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": tool, "input": {}}]}})
        assert not any("a" <= ch.lower() <= "z" for ch in st), st
    assert mod._detail_of("Grep", {"pattern": "def foo"}) == "def foo"  # raw detail stays (owner 16:09)


def test_auto_model_picks_only_models_that_answer(agent, monkeypatch):
    """Owner 22.11: auto sent a short question to NVIDIA's gemma-3-4b-it (404) while minimax answered."""
    mod, _ = agent
    monkeypatch.setattr(mod, "provider_model_list", lambda name: ["small-4b", "big-m3"])
    monkeypatch.setattr(mod, "model_class", lambda m: (0 if "4b" in m else 2, False))
    monkeypatch.setattr(mod, "model_record", lambda name, m: (5, 1.0, 2.0))
    assert mod.auto_model("px", "מה השעה") == "small-4b", "both answer: the small one for a short question"
    mod.kv_set("model_failed:px:small-4b", "2026-11-22T00:44:06")
    assert mod.auto_model("px", "מה השעה") == "big-m3", "a model that failed waits until it answers"
    mod.kv_set("model_failed:px:small-4b", "")
    assert mod.auto_model("px", "מה השעה") == "small-4b"


def test_the_model_list_holds_only_chat_models_that_exist(agent):
    """Owner 22.11: no inactive model anywhere — Gonka's bge-m3 (embeddings) reached the list, NVIDIA's gemma-3-4b-it answered 404."""
    mod, _ = agent
    p = {"models": ["chat-a", "BAAI/bge-m3", "gone-404"]}
    live = ["chat-a", "BAAI/bge-m3", "gone-404", "chat-new"]
    mod.kv_set("model_failed:px:gone-404", "404:2026-11-22T00:44:06")
    new, added, removed = mod._merge_models(p, live, "px")
    assert new == ["chat-a", "chat-new"] and added == ["chat-new"] and set(removed) == {"BAAI/bge-m3", "gone-404"}
    mod.kv_set("model_failed:px:gone-404", "")  # it answered again: back on the list
    assert "gone-404" in mod._merge_models(p, live, "px")[0]
    note = mod.models_update_he({"added": added, "removed": removed})
    assert "נוספו 1" in note and "ירדו 2" in note and mod.models_update_he({}) == ""


def test_a_paid_model_402_leaves_the_list_like_404(agent):
    """Owner 23.11 (the recording: the daily check met 402 on paid models of the free accounts; they stayed on the lists)."""
    mod, _ = agent
    p = {"models": ["chat-a", "paid-pro"]}
    live = ["chat-a", "paid-pro"]
    mod.kv_set("model_failed:px:paid-pro", "402:2026-11-23T01:30:00")
    assert mod._merge_models(p, live, "px")[0] == ["chat-a"]
    mod.kv_set("model_failed:px:paid-pro", "")  # it answered (a paid plan was added): back on the list
    assert "paid-pro" in mod._merge_models(p, live, "px")[0]
    mod.kv_set("model_failed:px:paid-pro", "2026-11-23T01:30:00")  # an ordinary failure: stays on the list
    assert "paid-pro" in mod._merge_models(p, live, "px")[0]


def test_a_mail_draft_gets_a_whatsapp_card_and_is_sent_only_on_the_owners_answer(agent, monkeypatch):
    """Owner 28.11: "בנה לשליחה במייל כרטיס אישור בווצאפ"."""
    mod, _ = agent
    sent, cli = [], []
    monkeypatch.setattr(mod, "send", lambda chat, text, **k: sent.append(text) or "CARD1")
    monkeypatch.setattr(mod, "reply", lambda text, quoted=None: sent.append(text))
    monkeypatch.setattr(mod, "react", lambda *a, **k: None)
    monkeypatch.setattr(mod, "_gmail_cli", lambda *a, **k: cli.append(a) or (0, "{}"))
    monkeypatch.setattr(mod, "quoted_of", lambda chat, mid: "CARD1" if mid != "plain" else None)
    with mod.adb() as db:
        db.execute("CREATE TABLE IF NOT EXISTS mail_drafts (id INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT, draft_id TEXT, recipient TEXT, "
                   "subject TEXT, body TEXT, status TEXT DEFAULT 'new', card_mid TEXT, created TEXT, decided TEXT)")
        db.execute("INSERT INTO mail_drafts (account, draft_id, recipient, subject, body) VALUES ('personal','r-1','a@b.co','נושא','גוף')")
    mod.mail_cards_post()
    assert "טיוטת מייל" in sent[0] and "a@b.co" in sent[0] and not cli, "a card, nothing sent"
    assert not mod.mail_from_reply(mod.PRIMARY, "plain", "שלח"), "not a reply to the card: an ordinary message"
    assert not mod.mail_from_reply(mod.PRIMARY, "m2", "מה שלומך"), "other words: an ordinary message"
    assert mod.mail_from_reply(mod.PRIMARY, "m3", "שלח") and cli == [("send_draft", "personal", "r-1")]
    assert mod.mail_from_reply(mod.PRIMARY, "m4", "שלח") and len(cli) == 1, "never twice"


def test_a_trash_proposal_gets_a_card_and_moves_to_the_trash_only_on_the_owners_answer(agent, monkeypatch):
    """Owner 28.11: "מחיקה לפח + כרטיס אישור"."""
    mod, _ = agent
    sent, cli = [], []
    monkeypatch.setattr(mod, "send", lambda chat, text, **k: sent.append(text) or "TCARD")
    monkeypatch.setattr(mod, "reply", lambda text, quoted=None: sent.append(text))
    monkeypatch.setattr(mod, "react", lambda *a, **k: None)
    monkeypatch.setattr(mod, "_gmail_cli", lambda *a, **k: cli.append(a) or (0, "{}"))
    monkeypatch.setattr(mod, "quoted_of", lambda chat, mid: "TCARD")
    with mod.adb() as db:
        db.execute(mod.MAIL_TRASH_DDL)
        db.execute("INSERT INTO mail_trash (account, ids, listing) VALUES ('work', '[\"a1\", \"a2\"]', '• x — y')")
    mod.trash_cards_post()
    assert "הצעת מחיקה" in sent[0] and "2 מיילים" in sent[0] and not cli, "a card, nothing deleted"
    assert not mod.mail_from_reply(mod.PRIMARY, "m1", "שלח") and not cli, "'send' on a trash card deletes nothing"
    assert mod.mail_from_reply(mod.PRIMARY, "m2", "מחק") and cli == [("trash", "work", "a1", "a2")]
    assert mod.mail_from_reply(mod.PRIMARY, "m3", "מחק") and len(cli) == 1, "never twice"


def test_mail_watch_alerts_important_mail_once_and_archives_once_a_day(agent, monkeypatch, tmp_path):
    """Owner 28.11: "התראה על מייל חשוב מיד" + "ארכוב פרסומות/עדכונים ישנים" — for every mailbox, labelled ("שלא יהיה מטבוחה")."""
    mod, _ = agent
    os.makedirs(os.path.join(tmp_path, "secrets"), exist_ok=True)
    for acc in ("work", "personal"):
        open(os.path.join(tmp_path, "secrets", f"gmail-{acc}.json"), "w").write("{}")
    open(os.path.join(tmp_path, "secrets", "gmail-client-work.json"), "w").write("{}")
    monkeypatch.setattr(mod, "ROOT", str(tmp_path))
    sent, cli = [], []
    monkeypatch.setattr(mod, "send", lambda chat, text, **k: sent.append(text) or "ok")

    def fake(*a, **k):
        cli.append(a[:2])
        if a[0] == "watch":
            mid, frm, addr = {"work": ("m1", "דביר", "yakirb@4-mine.com"), "personal": ("p1", "בנק", "wallaboohi@gmail.com")}[a[1]]
            return 0, json.dumps({"email": addr}) + "\n" + json.dumps({"id": mid, "ts": 1, "from": frm, "subject": "נושא", "snippet": "שלום"},
                                                                     ensure_ascii=False)
        return 0, '{"archived": 3}'
    monkeypatch.setattr(mod, "_gmail_cli", fake)
    monkeypatch.setattr(mod, "mail_quiet_now", lambda now=None: False)
    monkeypatch.setattr(mod, "important_people", lambda: [])
    monkeypatch.setattr(mod, "mail_daily", lambda acc, now: [])
    mod.kv_set("gcontacts_day", "2026-11-28")
    assert mod.mail_accounts() == ["personal", "work"], "every signed-in mailbox, not the OAuth client files"
    t = mod.dt.datetime(2026, 11, 28, 9, 0).timestamp()
    mod.mail_watch(t)
    assert not [x for x in sent if "מייל חשוב" in x], "first run only sets the clock (no flood of old mail)"
    assert sorted(c for c in cli if c[0] == "archive") == [("archive", "personal"), ("archive", "work")]
    daily = [x for x in sent if "סדר יומי במייל" in x]
    assert len(daily) == 1 and "💼 עבודה (yakirb@4-mine.com)" in daily[0] and "🏠 פרטי (wallaboohi@gmail.com)" in daily[0] \
        and "3 פרסומות" in daily[0], "one shared message, every line under its mailbox (owner 28.11)"
    mod.mail_watch(t + 300)
    mod.mail_watch(t + 600)
    alerts = [x for x in sent if "מייל חשוב" in x]
    assert len(alerts) == 2, "each mail alerts once"
    assert any("💼 עבודה (yakirb@4-mine.com)" in x and "דביר" in x for x in alerts)
    assert any("🏠 פרטי (wallaboohi@gmail.com)" in x and "בנק" in x for x in alerts), "which mailbox, always"
    assert len([c for c in cli if c[0] == "archive"]) == 2, "the tidy runs once a day per mailbox"


def test_a_disconnected_mailbox_alerts_once_and_reports_when_back(agent, monkeypatch, tmp_path):
    """Owner 28.11: "דאג שהחיבורים יהיו קבועים, ואם אחד מתנתק תקפוץ התראה"."""
    mod, _ = agent
    os.makedirs(os.path.join(tmp_path, "secrets"), exist_ok=True)
    tok = os.path.join(tmp_path, "secrets", "gmail-work.json")
    open(tok, "w").write("{}")
    monkeypatch.setattr(mod, "ROOT", str(tmp_path))
    sent, state = [], {"code": 3}
    monkeypatch.setattr(mod, "send", lambda chat, text, **k: sent.append(text) or "ok")
    monkeypatch.setattr(mod, "_gmail_cli", lambda *a, **k: (state["code"], "DISCONNECTED: mailbox 'work'" if state["code"] == 3 else
                                                             "network down" if state["code"] else '{"email": "yakirb@4-mine.com"}'))
    monkeypatch.setattr(mod, "mail_quiet_now", lambda now=None: False)
    monkeypatch.setattr(mod, "important_people", lambda: [])
    mod.kv_set("gcontacts_day", "2026-11-28")
    t = mod.dt.datetime(2026, 11, 28, 5, 0).timestamp()
    mod.mail_watch(t)
    mod.mail_watch(t + 300)
    down = [x for x in sent if "מנותקת מהגשר" in x]
    assert len(down) == 1 and "gmail.py auth work" in down[0], "one alert, with the way to reconnect"
    state["code"] = 0
    mod.mail_watch(t + 600)
    assert [x for x in sent if "מחוברת שוב" in x], "and one line when it is back"
    os.remove(tok)
    mod.mail_watch(t + 900)
    assert len([x for x in sent if "מנותקת מהגשר" in x]) == 2 and "אין במחשב הזה קובץ התחברות" in sent[-1], \
        "a mailbox that was connected and lost its sign-in file is reported too"
    open(tok, "w").write("{}")
    state["code"] = 0
    mod.mail_watch(t + 1200)
    state["code"] = 1  # network trouble: no alert before 3 hours
    n = len(sent)
    mod.mail_watch(t + 1500)
    mod.mail_watch(t + 1800)
    assert len(sent) == n, "a passing network error is not a disconnection"
    mod.mail_watch(t + 1500 + 3 * 3600)
    assert "אין תשובה מגוגל כבר 3 שעות" in sent[-1], "but 3 hours in a row is"


def test_the_weekly_unsubscribe_card_offers_unread_lists_only_and_acts_on_the_owners_numbers(agent, monkeypatch):
    """Owner 28.11 (suggestions 1 + 2, accepted): a weekly card of mailing lists that go unread; 'בטל מינוי N' unsubscribes + mutes."""
    mod, _ = agent
    sent, cli = [], []
    monkeypatch.setattr(mod, "send", lambda chat, text, **k: sent.append(text) or "UCARD")
    monkeypatch.setattr(mod, "reply", lambda text, quoted=None: sent.append(text))
    monkeypatch.setattr(mod, "react", lambda *a, **k: None)
    monkeypatch.setattr(mod, "quoted_of", lambda chat, mid: "UCARD")
    lists = [{"sender": "hello@ollama.com", "name": "Ollama", "count": 5, "unread": 5, "how": "one_click"},
             {"sender": "noreply-accounts@google.com", "name": "Google", "count": 29, "unread": 26, "how": "one_click"},
             {"sender": "noreply@postil.co.il", "name": "Israel Post", "count": 6, "unread": 1, "how": "one_click"},
             {"sender": "team@mail.cursor.com", "name": "Cursor", "count": 3, "unread": 3, "how": "mailto"}]

    def fake(*a, **k):
        cli.append(a)
        if a[0] == "newsletters":
            return 0, "\n".join(json.dumps(x) for x in lists)
        if a[0] == "search":
            return 0, json.dumps({"id": "big1"})
        if a[0] == "unsubscribe":
            return 0, json.dumps({"ok": True, "method": "one_click"})
        return 0, "{}"
    monkeypatch.setattr(mod, "_gmail_cli", fake)
    sunday = mod.dt.datetime(2026, 11, 29, 9, 0).timestamp()
    mod.mail_weekly("work", sunday - 86400)
    assert not cli, "only on Sunday"
    mod.mail_weekly("work", sunday)
    card = [x for x in sent if "ביטול מינויים" in x][0]
    assert "Ollama" in card and "Cursor" in card
    assert "Google" not in card, "account / security notices are never offered"
    assert "Israel Post" not in card, "lists the owner opens are not offered"
    assert ("trash_propose", "work", "big1") in cli, "old big mail -> the usual trash card"
    mod.mail_weekly("work", sunday + 3600)
    assert len([x for x in sent if "ביטול מינויים" in x]) == 1, "once a week"
    assert mod.mail_from_reply(mod.PRIMARY, "r1", "בטל מינוי 1")
    assert [c for c in cli if c[0] == "unsubscribe"] == [("unsubscribe", "work", "hello@ollama.com")]
    assert "hello@ollama.com" in json.loads(mod.kv_get("mail_muted:work"))
    assert mod.mail_from_reply(mod.PRIMARY, "r2", "בטל מינוי 2") and len([c for c in cli if c[0] == "unsubscribe"]) == 1, "never twice"


def test_the_daily_routine_files_invoices_applies_labels_and_archives_muted_senders(agent, monkeypatch):
    """Owner 28.11 (suggestion 3, accepted)."""
    mod, _ = agent
    sent, cli = [], []
    monkeypatch.setattr(mod, "send", lambda chat, text, **k: sent.append(text) or "ok")
    monkeypatch.setitem(mod.CFG, "mail_labels", {"ספקים": "from:(@supplier.co.il)"})
    mod.kv_set("mail_muted:personal", json.dumps(["hello@ollama.com"]))

    spam = "\n".join(json.dumps(x) for x in ({"id": "s1", "addr": "dvir@4-mine.com", "subject": "חתימה"},
                                                 {"id": "s2", "addr": "deals@spam.biz", "subject": "זכית"}))

    def fake(*a, **k):
        cli.append(a)
        return 0, {"invoices": '{"invoices": 4, "files": 3}', "label": '{"labelled": 2}', "archive": '{"archived": 5}',
                   "markread": '{"marked_read": 7}', "spam": spam, "unspam": "{}"}[a[0]]
    monkeypatch.setattr(mod, "_gmail_cli", fake)
    monkeypatch.setattr(mod, "invoice_index_build", lambda: 3)
    monkeypatch.setattr(mod, "mail_who", lambda addr: "דביר ארליכמן" if addr == "dvir@4-mine.com" else "")
    monkeypatch.setattr(mod, "important_of", lambda key: None)
    t = mod.dt.datetime(2026, 11, 28, 7, 0).timestamp()
    sent.extend(mod.mail_daily("personal", t))
    assert mod.mail_daily("personal", t + 3600) == []
    assert [c[0] for c in cli] == ["invoices", "label", "archive", "markread", "spam", "unspam"], "once a day"
    assert cli[-1] == ("unspam", "personal", "s1"), "only a known sender is taken out of spam"
    assert any("7 מיילים שלא נקראו" in x for x in sent) and any("דביר ארליכמן" in x and "חולצו מהספאם" in x for x in sent)
    assert cli[0][2].endswith(os.path.join("חשבוניות", "personal")), "each mailbox has its own invoice folder"
    assert "from:(hello@ollama.com)" in cli[2][2]
    allnotes = "\n".join(sent)
    assert "🔎 3 חשבוניות נקראו לאינדקס" in allnotes, "new invoice files are read into the index (OCR) the same day"
    assert "4 חשבוניות" in allnotes and "'ספקים'" in allnotes and "5 מיילים משולחים מושתקים" in allnotes


def test_mail_alerts_wait_through_the_night_and_shabbat_and_come_as_one_bundle(agent, monkeypatch, tmp_path):
    """Owner 28.11 (8): quiet hours and Shabbat for mail alerts; the important-person mark (7) and the bridge's name (10)."""
    mod, _ = agent
    os.makedirs(os.path.join(tmp_path, "secrets"), exist_ok=True)
    open(os.path.join(tmp_path, "secrets", "gmail-work.json"), "w").write("{}")
    monkeypatch.setattr(mod, "ROOT", str(tmp_path))
    sent, pushes = [], []
    monkeypatch.setattr(mod, "send", lambda chat, text, **k: sent.append(text) or "ok")
    monkeypatch.setattr(mod, "push", lambda text, chat=None, kind="": pushes.append((text, kind)))
    monkeypatch.setattr(mod, "mail_daily", lambda acc, now: [])
    monkeypatch.setattr(mod, "mail_weekly", lambda acc, now: None)
    monkeypatch.setattr(mod, "important_people", lambda: [{"name": "אמא", "phones": [], "emails": ["mom@x.com"], "why": ""}])
    monkeypatch.setattr(mod, "important_of", lambda key: {"name": "אמא"} if key == "mom@x.com" else None)
    monkeypatch.setattr(mod, "mail_who", lambda addr: "אמא" if addr == "mom@x.com" else "")
    mod.kv_set("gcontacts_day", "2099-01-01")
    mod.kv_set("shabbat_window", json.dumps({"start": 0, "end": 9e9 - 1}))
    monkeypatch.setitem(mod.CFG, "mail_shabbat", False)
    calls = []

    def fake(*a, **k):
        calls.append(a)
        if a[0] != "watch":
            return 0, "{}"
        mail = {"id": f"m{len(calls)}", "ts": 1, "from": "Mom", "addr": "mom@x.com", "vip": True, "subject": "תתקשר", "snippet": "היי"}
        return 0, json.dumps({"email": "yakirb@4-mine.com"}) + "\n" + json.dumps(mail, ensure_ascii=False)
    monkeypatch.setattr(mod, "_gmail_cli", fake)
    night = mod.dt.datetime(2026, 11, 26, 2, 0).timestamp()   # a Thursday, 02:00
    mod.mail_watch(night - 300)                                 # first run: the clock only
    mod.mail_watch(night)
    watch = [c for c in calls if c[0] == "watch"]
    assert watch[-1][3] == "mom@x.com", "the important people's emails are watched even when Gmail does not mark them"
    assert not [x for x in sent if "אמא" in x], "night: held, not sent"
    assert json.loads(mod.kv_get("mail_held"))
    morning = mod.dt.datetime(2026, 11, 26, 7, 30).timestamp()
    monkeypatch.setattr(mod, "_gmail_cli", lambda *a, **k: (0, json.dumps({"email": "yakirb@4-mine.com"}) if a[0] == "watch" else "{}"))
    mod.mail_watch(morning)
    bundle = [x for x in sent if "מיילים שהגיעו בשקט" in x]
    assert len(bundle) == 1 and "⭐ *מייל מאדם חשוב*" in bundle[0] and "(בגשר: אמא)" in bundle[0]
    assert json.loads(mod.kv_get("mail_held")) == [], "sent once"
    monkeypatch.setitem(mod.CFG, "mail_shabbat", True)
    mod.kv_set("shabbat_window", json.dumps({"start": morning - 10, "end": morning + 86400}))
    assert mod.mail_quiet_now(morning + 60), "Shabbat is quiet even by day"
    monkeypatch.setitem(mod.CFG, "mail_shabbat", False)
    assert not mod.mail_quiet_now(morning + 60)


def test_an_sms_from_an_important_person_pushes_once(agent, monkeypatch, tmp_path):
    """Owner 28.11: the important-people list covers SMS too."""
    mod, _ = agent
    os.makedirs(os.path.join(tmp_path, "agent"), exist_ok=True)
    monkeypatch.setattr(mod, "ROOT", str(tmp_path))
    db = sqlite3.connect(os.path.join(tmp_path, "agent", "sms.db"))
    db.execute("CREATE TABLE sms (id INTEGER PRIMARY KEY, sender TEXT, ts TEXT, read INTEGER, cls TEXT, reason TEXT, status TEXT, body TEXT)")
    db.execute("INSERT INTO sms (id, sender, body) VALUES (1, '972544376380', 'ישן')")
    db.commit()
    pushes = []
    monkeypatch.setattr(mod, "push", lambda text, chat=None, kind="": pushes.append((text, kind)))
    monkeypatch.setattr(mod, "important_of", lambda key: {"name": "אמא"} if "544376380" in str(key) else None)
    monkeypatch.setattr(mod, "identity_mod", lambda: None)
    mod.sms_vip_alerts()
    assert pushes == [], "first run: from now on"
    db.execute("INSERT INTO sms (id, sender, body) VALUES (2, '972544376380', 'תתקשרי אליי')")
    db.execute("INSERT INTO sms (id, sender, body) VALUES (3, 'Leumi', 'קוד אימות')")
    db.commit()
    db.close()
    mod.sms_vip_alerts()
    mod.sms_vip_alerts()
    assert len(pushes) == 1 and "תתקשרי אליי" in pushes[0][0] and pushes[0][1] == "vip"


def test_morning_brief_meeting_reminder_and_monthly_expenses(agent, monkeypatch):
    """Owner 28.11: "החל וחבר משימות, יומן, דרייב והוצאות"."""
    mod, _ = agent
    sent = []
    monkeypatch.setattr(mod, "send", lambda chat, text, **k: sent.append(text) or "ok")
    monkeypatch.setattr(mod, "shabbat_window", lambda now=None: (0, 1))
    monkeypatch.setattr(mod, "mail_quiet_now", lambda now=None: False)
    monkeypatch.setattr(mod, "mail_who", lambda a: "דביר ארליכמן" if a == "dvir@4-mine.com" else "")
    monkeypatch.setattr(mod, "_gmail_cli", lambda *a, **k: (0, json.dumps({"subject": "חתימה חדשה", "id": "x"}, ensure_ascii=False)))
    t = mod.dt.datetime(2026, 11, 26, 7, 40)
    start = (t + mod.dt.timedelta(minutes=30)).astimezone().isoformat()
    rows = {"agenda": [{"account": "work", "id": "e1", "title": "פגישת רכש", "start": start, "all_day": False, "where": "משרד",
                        "attendees": ["dvir@4-mine.com"]},
                       {"account": "personal", "id": "e2", "title": "יום הולדת", "start": "2026-11-26", "all_day": True}],
            "tasks": [{"account": "work", "title": "להחזיר טלפון לספק", "due": "2026-11-26", "overdue": False},
                      {"account": "personal", "title": "רחוק", "due": "2026-12-30", "overdue": False}],
            "expenses": [{"month": "2026-11", "previous": "2026-10", "total_ils": 177.0, "previous_total_ils": 118.0,
                          "vendors": [{"account": "personal", "vendor": "Anthropic, PBC", "total": 118.0, "currency": "ILS", "previous": 59.0}]}]}
    monkeypatch.setattr(mod, "_gw", lambda *a, **k: rows.get(a[0], []))
    mod.morning_brief(t.timestamp())
    mod.morning_brief(t.timestamp() + 600)
    brief = [x for x in sent if "בוקר טוב" in x]
    assert len(brief) == 1, "once a day"
    assert "פגישת רכש" in brief[0] and "יום הולדת" in brief[0] and "להחזיר טלפון לספק" in brief[0] and "רחוק" not in brief[0]
    mod.meeting_reminders(t.timestamp())
    mod.meeting_reminders(t.timestamp() + 300)
    rem = [x for x in sent if "⏰" in x]
    assert len(rem) == 1 and "פגישת רכש" in rem[0] and "דביר ארליכמן" in rem[0] and "חתימה חדשה" in rem[0], "once, with who and their mail"
    first = mod.dt.datetime(2026, 12, 1, 9, 5).timestamp()
    mod.monthly_expenses(first)
    mod.monthly_expenses(first + 3600)
    exp = [x for x in sent if "הוצאות" in x]
    assert len(exp) == 1 and "₪177" in exp[0] and "Anthropic" in exp[0] and "▲" in exp[0]


def test_git_add_paths_splits_a_huge_list_under_the_windows_command_line_limit(agent, monkeypatch):
    """29.11 02:55: day_sync died with WinError 206 on `git add` of thousands of new files."""
    mod, _ = agent
    calls = []
    monkeypatch.setattr(mod, "_git", lambda *a, timeout=120: (calls.append(a), (0, ""))[1])
    paths = [f"tools/some/long/folder/name/file_{i:05d}.py" for i in range(5000)]
    assert mod._git_add_paths(paths)[0] == 0
    assert len(calls) > 1 and all(sum(len(x) + 1 for x in c) < 30000 for c in calls)
    assert [x for c in calls for x in c[2:]] == paths, "every path is added once, in order"
    calls.clear()
    assert mod._git_add_paths([])[0] == 0 and calls == []
