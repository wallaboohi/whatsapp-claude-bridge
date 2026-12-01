"""Owner 25.11: promises with nothing done, the same answer five times, a made-up session summary, 13 tools no AI ever had, cancelled
rules that came back - each with a check of its own."""
import importlib.util
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # agent/ — same as the other tests (kept working under -I)
import answer_guard as ag
import bridge_direct as bd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_a_promise_without_a_tool_is_sent_back_and_a_done_action_is_not():
    # Gemini's own words of 25.11
    for t in ("אני מפיק כעת את קובץ ה-`PENDING_TASKS.json` ושולח אותו אליך ב-2 הדקות הקרובות", "מתחיל במימוש המנגנון.",
              "אעדכן אותך ברגע שהמבנה הראשוני יהיה מוכן", "מציג אותה כאן בתוך רגע, אני מכין את הטיוטה כעת"):
        assert ag.check(t, ["recent_messages"])[0] == "promise", t
        assert ag.check(t, ["write_file"])[0] == "", "it acted"
    assert ag.check("הנה הקובץ. [קובץ: PENDING_TASKS.json]", [])[0] == "fake_done"
    assert ag.check("הכרטיס נשלח לקבוצה", ["draft_message"])[0] == ""
    assert ag.check("אין לי גישה לאינטרנט", [])[0] == "denial"
    assert ag.check("אין לי גישה לאינטרנט, בדקתי במקרא", ["capabilities"])[0] == ""
    for fine in ("בוצע: תיקנתי את הקובץ.", "מחר 24 מעלות.", "הצעתי היא להתחיל מהקל לכבד. לאשר?", "הדוח מתחיל בעמוד 2"):
        assert ag.check(fine, [])[0] == "", fine


def test_the_same_long_answer_again_is_caught_a_short_one_is_not():
    a = "יקיר, אני NVIDIA Ising-Calibration-1.5, מודל של NVIDIA לניתוח ניסויי כיול. אתה רץ לי על הגשר כאן. מהמעט שאני רואה, המערכת נראית מטופחת: קבצים מסודרים, לוגים קיימים, והגשר מגיב."
    assert ag.check(a, [], [a.replace("1.5,", "1.5 —")])[0] == "repeat"
    assert ag.check("בוצע.", [], ["בוצע."])[0] == ""


def test_a_made_up_summary_is_refused_and_one_is_built_in_software():
    assert ag.summary_problem('"ai_enable_hr_custom_divider_formatting": true, ' * 60)
    assert ag.summary_problem("")
    assert not ag.summary_problem("25.11, 09:49 עד 20:45. יקיר ביקש הודעת המשך לקורס. בוצע: חמש טיוטות נשלחו. פתוח: הערות מהמשתתפים (נבדק).")
    s = ag.software_summary(["[20:30] הבעלים: נסח לי הודעה מגניבה שמשלימה את הטיוטה\n[20:30] הבינה: הנה הנוסח"], ["#709 שמור את הקבצים"])
    assert "נסח לי הודעה" in s and "#709" in s and "בלי בינה" in s


def test_a_request_too_big_for_the_minute_is_cut_to_fit():
    body = {"messages": [{"role": "system", "content": "s" * 4000}, {"role": "user", "content": "א" * 9000 + "ההודעה הנוכחית"}], "max_tokens": 2048}
    raw = "Request too large on tokens per minute (TPM): Limit 8000, Requested 8601, please reduce"
    assert bd.fit_refused(body, "max_tokens", raw) and body["max_tokens"] == 2048 - 1001 and len(body["messages"][1]["content"]) > 9000
    assert bd.fit_refused(body, "max_tokens", raw.replace("8601", "9500")) and body["max_tokens"] == 800
    assert body["messages"][1]["content"].startswith("[…הקשר ישן קוצר") and body["messages"][1]["content"].endswith("ההודעה הנוכחית")
    assert not bd.fit_refused(body, "max_tokens", "Limit 8000, Used 6000, Requested 3000"), "a full minute window is a wait, not a cut"
    assert not bd.fit_refused(body, "max_tokens", "other")


def test_a_script_of_the_bridge_called_by_its_name_runs(monkeypatch):
    ran = []
    monkeypatch.setattr(bd, "run_script", lambda path, argv, timeout=120: ran.append((os.path.basename(path), argv)) or "ok")
    mcp = type("M", (), {"tools": lambda self: []})()
    assert bd.call_tool("x", "tools/people.py who", {"parameters": ["קרסנטי"]}, mcp) == "ok"
    assert bd.call_tool("x", "toolbox", {"args": "search pdf"}, mcp) == "ok"
    assert bd.call_tool("x", "C:/Users/a/whatsapp-mcp/tools/asks.py list", {}, mcp) == "ok"
    assert ran == [("people.py", ["who", "קרסנטי"]), ("toolbox.py", ["search", "pdf"]), ("asks.py", ["list"])]
    assert "אין כלי בשם no_such_thing" in bd.call_tool("x", "no_such_thing", {}, mcp)
    assert "ההגדרה הנכונה" in bd.call_tool("x", "read_file", {"file_name": "x"}, mcp)


def test_direct_tools_go_to_a_provider_and_not_to_a_lean_one():
    mcp = type("M", (), {"tools": lambda self: [{"name": "web_search", "description": "d", "inputSchema": {"properties": {"query": {"title": "Q", "type": "string"}}, "required": ["query"]}}]})()
    names = [t["function"]["name"] for t in bd.direct_tools({}, mcp)]
    assert {"web_search", "capabilities", "draft_message", "read_file"} <= set(names)
    assert bd.direct_tools({"lean": True}, mcp) == [] and bd.direct_tools({"direct_tools": False}, mcp) == []


def test_every_tool_of_the_tool_server_is_registered_before_it_runs():
    src = open(os.path.join(ROOT, "whatsapp-mcp-server", "main.py"), encoding="utf-8").read()
    run = src.index("mcp.run(transport")
    assert "@mcp.tool" not in src[run:], "a tool written after mcp.run is never registered over stdio"
    assert src.index("def web_search") < run and src.index("def phone_screenshot") < run


def test_a_retired_rule_is_never_merged_in_again(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("peer_sync_t", os.path.join(ROOT, "tools", "peer_sync.py"))
    ps = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ps)
    ret = tmp_path / "rules_retired.md"
    ret.write_text("- *אין חיבור לטלפון: אומרים בפתיחה (יקיר 24.11.2026):* הנוסח הישן\n", encoding="utf-8")
    monkeypatch.setattr(ps, "RETIRED", str(ret))
    other = "- *אין חיבור לטלפון: אומרים בפתיחה (יקיר 24.11.2026):* נוסח אחר\n- *כלל חדש (יקיר 25.11.2026):* טקסט\n"
    assert ps.merged("- *קיים (יקיר):* א\n", other) == ["- *כלל חדש (יקיר 25.11.2026):* טקסט"]


def test_every_path_of_the_code_subjects_exists():
    import context_index as ci
    for k, v in ci.CODE_TOPICS:
        for part in v.split(" · "):
            p = re.match(r"[\w./-]+\.\w+", part.strip()).group(0)
            assert os.path.exists(os.path.join(ROOT, p)) or p.endswith("providers.json"), (k, p)


def test_a_private_group_has_every_tool_but_the_owners_messages_contacts_phone_and_mail(monkeypatch):
    """Owner 28.11 (Rita): "לגשת לכל הכלים בגשר תמיד ... לא לגשת להודעות שלי לאנשי הקשר ולמיילים"."""
    monkeypatch.setitem(bd.CTX, "private", True)
    monkeypatch.setitem(bd.CTX, "chat", "120363412798748056@g.us")
    no = [("history_search", {}), ("phone_call_log", {}), ("search_contacts", {}), ("legal_search", {}), ("gmail_search", {}), ("calendar_events", {}), ("sms_search", {}), ("call_transcript", {}), ("topic_branch", {}), ("list_drafts", {}), ("desktop_search_files", {}), ("run_command", {"command": "dir"}),
          ("tools/people.py who", {}), ("gmail", {}), ("read_file", {"path": "<<YB_HOME_FWD>>/whatsapp-mcp/agent/agent.db"}),
          ("read_file", {"path": "agent/home/handoff.md"}), ("read_file", {"path": r"<<YB_HOME_BS1>>\whatsapp-mcp\secrets\gemini.key"}),
          ("draft_message", {"to": "972500000000", "text": "x"})]
    for name, a in no:
        assert bd.private_refusal(name, a), name
    yes = [("web_search", {"query": "x"}), ("list_messages", {}), ("fetch_url", {"url": "https://x.co"}), ("tools/toolbox.py", {}),
           ("read_file", {"path": "C:/ClaudeGuests/rita/memory.md"}), ("write_file", {"path": "C:/ClaudeGuests/rita/outbox/a.txt"}),
           ("draft_message", {"to": "120363412798748056@g.us", "text": "x"}), ("capabilities", {})]
    for name, a in yes:
        assert not bd.private_refusal(name, a), name
    monkeypatch.setitem(bd.CTX, "private", False)
    assert not bd.private_refusal("run_command", {"command": "dir"}), "an ordinary conversation is not touched"
    assert bd.mcp_for("c@g.us").env == {"WA_CHAT_SCOPE": "c@g.us"} and bd.mcp_for("c@g.us") is bd.mcp_for("c@g.us")


def test_a_tool_call_written_as_text_is_run_and_a_huge_request_is_cut_deep():
    """Owner 28.11 live test: NVIDIA/Cloudflare wrote 'bridge_call phone_who {...}' as text; Groq refused 'Request too large' four times."""
    k = {"phone_who", "web_search"}
    c = bd.text_tool_calls('בודק: bridge_call phone_who {"query": "0506808581"}', k)
    assert c and c[0]["function"]["name"] == "phone_who" and "0506808581" in c[0]["function"]["arguments"]
    assert bd.text_tool_calls('{"name": "web_search", "arguments": {"query": "x"}}', k)[0]["function"]["name"] == "web_search"
    assert not bd.text_tool_calls("השתמשתי בכלי get_weather", k) and not bd.text_tool_calls("bridge_call rm_everything {}", k)
    body = {"messages": [{"role": "user", "content": "א" * 30000 + "ההודעה הנוכחית"}], "max_tokens": 800}
    assert bd.fit_refused(body, "max_tokens", "Limit 8000, Requested 22000")
    assert body["messages"][0]["content"].endswith("ההודעה הנוכחית") and len(body["messages"][0]["content"]) < 2000


def test_a_tool_whose_need_is_certain_runs_in_code_before_the_model():
    """Owner 28.11: "אל תעביר ספק כדי להשתמש בכלי, הכל בקוד" — NVIDIA invented a weather forecast and a name for a number."""
    import prefetch as pf
    assert pf.plan("[בדיקת ניתוב] מי זה 0506808581?") == [("phone_who", {"query": "0506808581"})]
    assert pf.plan("מה צפוי מזג האוויר מחר בתל אביב?") == [("get_weather", {"location": "תל אביב", "days": 3})]
    assert pf.plan("תחפש באינטרנט מחיר אייפון 17")[0][0] == "web_search"
    for none in ("מה השעה?", "שלח לי את 0506808581", "מה מזג האוויר", "תכין סיכום", "בדוק את הקובץ"):
        assert pf.plan(none) == [], none
    seen = []
    done = pf.run("מי זה 0506808581", lambda n, a: seen.append(n) or "ריטה")
    assert seen == ["phone_who"] and "ריטה" in pf.block(done) and "אל תמציא" in pf.block(done)
    assert pf.run("מי זה 0506808581", lambda n, a: "אין כלי בשם x") == [], "a failed tool is left out"
    assert pf.run("מי זה 0506808581", lambda n, a: 1 / 0) == []
