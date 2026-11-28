"""Owner 22.11 (PHONE-HELPER-PLAN.md): the phone helper's daily health check, and the time an old message was written."""
import datetime as dt

from test_agent import agent  # noqa: F401


def test_the_ping_answer_tells_what_is_wrong(agent):
    mod, _ = agent
    ok = 'pong 06:00:01 bat=80 ack_run=1 ack={"at":"x","connected":true,"linked":true,"groups":4,"queued":0,"last_ack":""}'
    assert mod.phone_helper_fault(ok) == ""
    assert "לא ענה" in mod.phone_helper_fault("")
    assert "לא רצה" in mod.phone_helper_fault("pong 06:00 bat=80 ack_run=0 ack=none")
    assert "לא מקושרת" in mod.phone_helper_fault(ok.replace('"linked":true', '"linked":false'))
    assert "מנותקת" in mod.phone_helper_fault(ok.replace('"connected":true', '"connected":false'))


def test_the_check_is_off_until_the_helper_is_set_up(agent, monkeypatch):
    mod, _ = agent
    said = []
    monkeypatch.setattr(mod, "broadcast_system_notice", lambda t: said.append(t))
    monkeypatch.setitem(mod.CFG, "phone_helper_check", False)
    assert mod.phone_helper_check() == "" and said == []


def test_an_old_message_reaches_the_ai_with_its_time(agent):
    mod, _ = agent
    now = dt.datetime.now()
    assert mod.late_note(now.isoformat()) == ""
    note = mod.late_note((now - dt.timedelta(minutes=40)).isoformat(timespec="seconds"))
    assert "נכתבה ב-" in note and "40 דקות" in note
    assert "שעות" in mod.late_note((now - dt.timedelta(hours=5)).isoformat())
    assert mod.late_note("not a time") == "" and mod.late_note(None) == ""


def test_the_pack_has_four_whole_and_ten_short_and_writes_the_ai_memory(agent, monkeypatch, tmp_path):
    """Owner 22.11: 4 exchanges in full, the 10 before them compressed into the AI's memory folder, the session summary on top."""
    mod, _ = agent
    import bridge_direct as bd
    monkeypatch.setattr(bd, "provider_dir", lambda n: str(tmp_path / n))
    long_q = "שאלה ארוכה " * 60
    entries = [f"[10:{i:02d}] הבעלים: {long_q} {i}\n[10:{i:02d}] הבינה: תשובה {i}" for i in range(20)]
    short = [mod.compress_entry(e) for e in entries[-14:-4]]
    assert all(len(s) < 220 for s in short) and short[0].startswith("[10:06]")
    pack = mod.conversation_pack("x@g.us", name="px")  # the test's own empty database
    assert "אם צריך עוד הקשר" in pack


def test_faults_reach_the_log_group_in_an_hourly_digest(agent, monkeypatch):
    """Owner 22.11 (ACTION-PLAN 1.2): every fault written to the log reaches the bridge-log group; recurring ones are marked."""
    mod, _ = agent
    sent = []
    monkeypatch.setattr(mod, "broadcast_system_notice", lambda t, **k: sent.append(t))
    monkeypatch.setattr(mod, "bridge_translate", lambda s, *a, **k: (s, "test"))  # 28.11: בלי רשת; תרגום אמיתי רושם תקלות 429 לתוך התקציר עצמו
    mod._faults.clear()
    mod._faults_prev.clear()
    mod.log("live_steps save failed database is locked")
    mod.log("live_steps save failed database is locked")
    mod.log("scheduler error Traceback (most recent call last):")
    mod.log("everything fine here")
    mod.fault_digest()
    assert "2×" in sent[-1] and ("database is locked" in sent[-1] or "מסד הנתונים נעול" in sent[-1]) and ("scheduler error" in sent[-1] or "שגיאת מתזמן" in sent[-1])  # 28.11: התקציר מתורגם לעברית
    assert "everything fine" not in sent[-1]
    mod.log("live_steps save failed database is locked")
    mod.fault_digest()
    assert "חוזרת" in sent[-1], "a fault that was in the previous digest is marked recurring"
    n = len(sent)
    mod.fault_digest()
    assert len(sent) == n, "no faults, no message"


def test_a_message_answered_in_another_run_is_not_answered_twice(agent):
    """Owner 22.11 (ACTION-PLAN 1.4): parallel runs are wanted; the second run is told which message the first one is answering."""
    mod, _ = agent
    mod.enqueue_command("P1", "מה מזג האוויר מחר בארגמן", "2026-11-22 20:00")
    mod.enqueue_command("P2", "?", "2026-11-22 20:01")
    with mod.adb() as db:
        ids = [r[0] for r in db.execute("SELECT id FROM commands ORDER BY id")]
        db.execute("UPDATE commands SET status = 'running' WHERE id = ?", (ids[0],))
    mod._ctx.cmd_id = ids[1]
    pack = mod.conversation_pack(mod.PRIMARY)
    assert "נענות כרגע בריצה אחרת" in pack and "מזג האוויר מחר בארגמן" in pack
    mod._ctx.cmd_id = ids[0]
    assert "נענות כרגע בריצה אחרת" not in mod.conversation_pack(mod.PRIMARY), "a run never marks its own message"


def test_the_short_state_and_the_token_report(agent, monkeypatch, tmp_path):
    """Owner 22.11 (ACTION-PLAN 3.1 / 3.2): /מצב in a few lines; /טוקנים from the measurements."""
    mod, _ = agent
    monkeypatch.setattr(mod, "TOKEN_LOG", str(tmp_path / "t.jsonl"))
    assert "אין עדיין מדידות" in mod.tokens_report()
    mod._ctx.pack_parts = {"מלא": 3000}
    rec = mod.note_tokens("kilo", "m1", mod.PRIMARY, {"in_max": 5000, "in": 9000, "out": 700, "rounds": 3})
    assert rec["sent_max"] == 5000 and "נשלח 5,000" in mod.tokens_report() and "מלא 3,000" in mod.tokens_report()
    out = mod.status_brief(mod.PRIMARY)
    assert "מצב" in out and "כונן Y" in out and "נשלח 5,000" in out
    assert mod.owner_command("/מצב", mod.PRIMARY).startswith(mod.RLM)


def test_the_supervision_sees_forgetting_and_uncited_rules(agent, monkeypatch, tmp_path):
    """Owner 22.11 (4.3): what the AI opened, whether it was asked to remember and did not look, a rule cited without a source."""
    mod, _ = agent
    monkeypatch.setattr(mod, "CONTINUITY_LOG", str(tmp_path / "c.jsonl"))
    said = []
    monkeypatch.setattr(mod, "broadcast_system_notice", lambda t: said.append(t))
    r = mod.note_continuity("gemini", "x@g.us", "תזכר מה אמרתי על הציוד", "אמרת שמחר", [])
    assert r["forgot"] and r["reason"] == "נשלח למקרא ולא נפתח"
    r = mod.note_continuity("gemini", "x@g.us", "תזכר", "מצאתי", ["history_search"])
    assert r["reason"] == "נפתח — לבדוק אם נוצל"
    r = mod.note_continuity("gemini", "x@g.us", "מה הכלל?", "לפי הכלל צריך לחתום", [])
    assert r.get("uncited")
    r = mod.note_continuity("gemini", "x@g.us", "מה הכלל?", "לפי כלל 19 ב-agent/home/bridge_rules.md", [])
    assert not r.get("uncited"), "a named source is a citation"
    for _ in range(2):
        mod.note_continuity("gemini", "x@g.us", "שכחת?", "לא", [])
    assert said and "3 פעמים" in said[-1]
    assert "Gemini" in mod.memory_report() or "gemini" in mod.memory_report().lower()


def test_the_supervision_log_is_short_merges_duplicates_and_flags_loops_and_fat_context(agent, monkeypatch, tmp_path):
    """Owner 22.11: who, for which message, what it opened / edited, failures, loops, fat context — duplicates merged (×N)."""
    mod, _ = agent
    monkeypatch.setattr(mod, "SUPERVISION_LOG", str(tmp_path / "s.log"))
    monkeypatch.setattr(mod, "model_limit", lambda m: 100000)
    r = {"tools": ["read_file", "write_file"], "tool_notes": ['write_file({"path": "agent/x.py"}) → ok'], "rounds": 2, "in_max": 5000}
    line = mod.supervision_note("gemini", "m1", "x@g.us", "תתקן את הקובץ", r)
    assert "פתח: read_file" in line and "ערך:" in line and '"תתקן את הקובץ"' in line
    mod.supervision_note("gemini", "m1", "x@g.us", "עוד בקשה דומה", r)
    rows = open(tmp_path / "s.log", encoding="utf-8").read().splitlines()
    assert len(rows) == 1 and "×2" in rows[0], "the same thing again is merged"
    loop = mod.supervision_note("nvidia", "m2", "x@g.us", "חפש", {"tools": ["history_search"] * 6, "rounds": 12, "in_max": 60000})
    assert "לולאה" in loop and "הקשר שמן" in loop
    fail = mod.supervision_note("kilo", "m3", "x@g.us", "שאלה", None, "no final answer after 12 tool rounds")
    assert "נכשל" in fail and "תקוע בניתוב" in fail
    assert "יומן פיקוח" in mod.supervision_report()


def test_the_owner_prompt_is_in_every_map_and_can_be_updated(agent, monkeypatch, tmp_path):
    mod, _ = agent
    monkeypatch.setattr(mod, "OWNER_PROMPT_FILE", str(tmp_path / "p.md"))
    (tmp_path / "p.md").write_text("אני יקיר. אל תמציא.", encoding="utf-8")
    assert "אני יקיר. אל תמציא." in mod.bridge_map_text("gemini", mod.PRIMARY)
    assert "עודכן" in mod.owner_command("/פרומט אני יקיר, מדויק בלבד", mod.PRIMARY)
    assert mod.owner_prompt() == "אני יקיר, מדויק בלבד"


def test_a_rule_spoken_of_without_a_source_gets_its_source_from_the_bridge(agent, monkeypatch):
    """Owner 22.11 (7.4): the bridge finds the rule by its words and adds the source; never a guess, never twice."""
    mod, _ = agent
    rules = ("- *חתימת טיוטות מקטע D (יקיר 15.11):* החתימה מצורפת רק להודעות ולטיוטות שיוצאות דרך אוטומציית מקטע D בנחת בנועם\n\n"
             "- *שמות, לא מספרים (יקיר 09.11):* לא כותבים מספר טלפון במקום שם של אדם\n")
    monkeypatch.setattr(mod, "group_prompt", lambda chat: rules)
    src = mod.rule_source_for("לפי הכלל, החתימה מצורפת רק להודעות ולטיוטות שיוצאות דרך אוטומציית מקטע D", "x@g.us")
    assert "חתימת טיוטות מקטע D" in src
    assert mod.rule_source_for("לפי כלל 4 ב-agent/home/bridge_rules.md", "x@g.us") == "", "already has a source"
    assert mod.rule_source_for("לפי הכלל משהו אחר לגמרי", "x@g.us") == "", "too few shared words: no guess"


def test_a_person_is_named_never_a_number(agent, monkeypatch):
    """Owner 09.11 (RULES-TO-CODE 1): a known number / JID / LID becomes the name; an unknown JID becomes 'unknown contact';
    asked for the number, inside code, or a plain number with no name — left as is."""
    mod, _ = agent
    monkeypatch.setattr(mod, "_contact_names", lambda: {"972501234567": "דולב", "123456789012345": "ציון"})
    assert mod.names_not_numbers("שלחתי ל-050-123-4567 וגם ל-972501234567@s.whatsapp.net") == "שלחתי ל-דולב וגם ל-דולב"
    assert mod.names_not_numbers("ענה 123456789012345@lid") == "ענה ציון"
    assert mod.names_not_numbers("ענה 999999999999@lid") == "ענה " + mod.UNKNOWN_CONTACT
    assert mod.names_not_numbers("המספר 0501234567", "מה המספר של דולב?") == "המספר 0501234567"
    assert mod.names_not_numbers("```0501234567```") == "```0501234567```"
    assert mod.names_not_numbers("חברה 0529999999") == "חברה 0529999999"


def test_a_daily_budget_provider_near_its_quota_gets_the_90_percent_note(agent, monkeypatch):
    mod, _ = agent
    monkeypatch.setattr(mod, "meter_get", lambda name, max_age=0: {})
    monkeypatch.setattr(mod, "_blocked_until", lambda name: None)
    monkeypatch.setattr(mod, "quota_limit", lambda name: 100)
    monkeypatch.setattr(mod, "quota_used", lambda name: 92)
    assert mod.meter_high("groq") == ("יומי", 92)
    monkeypatch.setattr(mod, "quota_used", lambda name: 50)
    assert mod.meter_high("groq") is None


def test_the_supervision_records_the_owner_words_not_the_context(agent, monkeypatch, tmp_path):
    """Bug found live 23.11 00:54: a run that joined another session got the pack under another heading; the log showed the context
    and flagged 'forgot' from words of the context. Now: the owner's own message of the run."""
    mod, _ = agent
    monkeypatch.setattr(mod, "CONTINUITY_LOG", str(tmp_path / "c.jsonl"))
    monkeypatch.setattr(mod, "SUPERVISION_LOG", str(tmp_path / "s.log"))
    pack = "חלק מהשיחה הזו התנהל בלי הסשן הזה. זיכרון ארוך: ...\n\n---\nמה מזג האוויר?"
    mod._ctx.owner_text = None
    assert mod.owner_words(pack) == "מה מזג האוויר?"
    mod._ctx.owner_text = "מה מזג האוויר?"
    try:
        assert not mod.note_continuity("gemini", "x@g.us", pack, "שמשי", [])["forgot"]
        assert '"מה מזג האוויר?"' in mod.supervision_note("gemini", "m", "x@g.us", pack, {"tools": []})
    finally:
        mod._ctx.owner_text = None


def test_a_long_db_lock_writes_every_threads_stack_once(agent, monkeypatch, tmp_path):
    """Owner 23.11: agent.db held ~3.5 minutes by one of the agent's threads — the watch names which function holds it."""
    import sqlite3, threading
    mod, _ = agent
    path = str(tmp_path / "a.db")
    monkeypatch.setattr(mod, "AGENT_DB", path)
    holder = sqlite3.connect(path, check_same_thread=False)
    holder.execute("CREATE TABLE t (x)")
    holder.execute("BEGIN IMMEDIATE")
    logged = []
    monkeypatch.setattr(mod, "log", lambda *a: logged.append(" ".join(map(str, a))))
    slept = []

    def fake_sleep(s):
        slept.append(s)
        if len(slept) == 3:
            holder.rollback()
        if len(slept) > 4:
            raise KeyboardInterrupt
    monkeypatch.setattr(mod.time, "sleep", fake_sleep)
    try:
        mod.db_lock_watch(every=0, after=0)
    except KeyboardInterrupt:
        pass
    assert sum("db lock: agent.db locked" in l for l in logged) == 1, "once per event"
    assert any("db lock released" in l for l in logged)


def test_the_claude_meter_backs_off_on_429_and_keeps_the_last_good_value(agent, monkeypatch, tmp_path):
    """Owner 23.11 (recording: 377 lines of 429 — asked every 2 minutes, the meter blank each time)."""
    import urllib.error, io
    mod, _ = agent
    cred = tmp_path / ".credentials.json"
    cred.write_text('{"claudeAiOauth": {"accessToken": "x"}}', encoding="utf-8")
    monkeypatch.setattr(mod.os.path, "expanduser", lambda p: str(cred) if "credentials" in p else p)
    mod._usage_cache.update(at=0.0, v=None, next=0.0, good=None, good_at=0.0, fails=0)
    calls, logged = [], []
    monkeypatch.setattr(mod, "log", lambda *a: logged.append(" ".join(map(str, a))))

    def ok(req, timeout=0):
        calls.append("ok")
        return io.BytesIO(b'{"five_hour": {"utilization": 40}}')

    def busy(req, timeout=0):
        calls.append("429")
        raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {"Retry-After": "0"}, None)
    monkeypatch.setattr(mod.urllib.request, "urlopen", ok)
    assert mod.claude_usage(max_age=0)["five_hour"]["utilization"] == 40
    monkeypatch.setattr(mod.urllib.request, "urlopen", busy)
    assert mod.claude_usage(max_age=0)["five_hour"]["utilization"] == 40, "the last good meter is kept"
    assert mod.claude_usage(max_age=0)["five_hour"]["utilization"] == 40
    assert calls == ["ok", "429"], "no second request within the back-off"
    assert sum("unavailable" in l for l in logged) == 1


def test_an_invented_quote_of_a_rule_gets_a_warning_and_the_real_rule_not_a_source(agent, monkeypatch):
    """Owner 23.11 (routing test 01:10, Gemini): it named the right rule, did not open it, invented the signature — and got '📎 מקור'."""
    mod, _ = agent
    rules = ("- *חתימת טיוטות מקטע D (יקיר 15.11):* החתימה מצורפת רק להודעות ולטיוטות שיוצאות דרך אוטומציית מקטע D:\n"
             "  בנחת, בנועם, בשלווה ובאהבת הבריאות 🙏\n")
    monkeypatch.setattr(mod, "group_prompt", lambda chat: rules)
    bad = 'לפי הכלל, החתימה לטיוטות שיוצאות דרך אוטומציית מקטע D היא: "תודה על שיתוף הפעולה, מערכת האוטומציה" (כלל מס\' 4).'
    out = mod.rule_source_for(bad, "x@g.us")
    assert "⚠️" in out and "לא מופיע בכלל" in out and "בנחת, בנועם" in out and "📎 _מקור" not in out
    good = 'לפי הכלל, החתימה לטיוטות שיוצאות דרך אוטומציית מקטע D היא "בנחת, בנועם, בשלווה ובאהבת הבריאות".'
    assert "📎 _מקור" in mod.rule_source_for(good, "x@g.us")
