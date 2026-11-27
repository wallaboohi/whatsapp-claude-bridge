"""Owner 21.11 (OWNER-SPEC 14): the bridge talks to a provider by itself — folders and INDEX.md, the bridge's tools, the provider's own
toolbox, the WhatsApp tools over MCP stdio, the request / tool rounds, one retry only when the provider says when. No network."""
import json
import os
import sys
import textwrap
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bridge_direct as bd  # noqa: E402


@pytest.fixture(autouse=True)
def no_tool_server(monkeypatch):
    """A run without its own FakeMcp never starts the real tool server; the answers of one test do not count as repeats in another."""
    monkeypatch.setattr(bd, "MCP", type("NoMcp", (), {"tools": lambda self: [], "call": lambda self, n, a: "ok"})())
    bd._LAST_ANSWERS.clear()


@pytest.fixture()
def box(tmp_path, monkeypatch):
    monkeypatch.setattr(bd, "PROVIDERS_DIR", str(tmp_path / "agent" / "providers"))
    monkeypatch.setattr(bd, "ROOT", str(tmp_path))
    monkeypatch.setattr(bd, "HERE", str(tmp_path / "agent"))
    return tmp_path


class FakeMcp:
    def __init__(self):
        self.calls = []

    def tools(self):
        return [{"name": "get_status", "description": "The bridge status.\nmore", "inputSchema": {"type": "object", "properties": {}}}]

    def call(self, name, args, timeout=120):
        self.calls.append((name, args))
        return json.dumps({"connected": True})


def test_folders_for_every_provider_but_1_and_12_and_the_index(box):
    made = bd.ensure_folders(["claude", "auto", "gemini", "groq", "claude_work"])
    prov = box / "agent" / "providers"
    assert (box / "tools" / "box" / "gemini").is_dir() and (prov / "groq" / "README.md").exists() and (box / "tools" / "box" / "shared").is_dir()
    assert not (prov / "claude").exists() and not (prov / "claude_work").exists() and not (prov / "auto").exists()
    index = (prov / "INDEX.md").read_text(encoding="utf-8")
    assert "agent/home" in index and "| gemini |" in index and len(made) == 3
    (prov / "gemini" / "README.md").write_text("mine", encoding="utf-8")
    bd.ensure_folders(["gemini"])
    assert (prov / "gemini" / "README.md").read_text(encoding="utf-8") == "mine", "never overwrites a provider's files"


def test_a_provider_saves_its_own_tool_and_runs_it_next_time(box):
    bd.ensure_folders(["gemini"])
    code = "import json,sys\nargs=json.load(sys.stdin)\nprint('hello', args.get('who'))\n"
    assert "saved" in bd.save_tool("gemini", "hello", "says hello", code)
    assert bd.call_tool("gemini", "hello", {"who": "yakir"}, FakeMcp()).strip() == "hello yakir"
    toc = bd.contents("gemini", FakeMcp())
    assert "- hello: says hello" in toc and "get_status: The bridge status." in toc and "fetch_url" in toc  # web search now comes from the bridge's tool server (three search APIs), not from here
    assert "hello" not in bd.contents("groq", FakeMcp()).split("## הכלים שלך")[1], "another provider's toolbox is its own"
    bd.save_tool("gemini", "common", "for all", code, shared=True)
    assert "common" in bd.contents("groq", FakeMcp())


def test_the_bridge_file_tools(box):
    assert "written" in bd.tool_write_file("a/b.txt", "one\ntwo\n")
    assert "1\tone" in bd.tool_read_file("a/b.txt")
    assert "edited" in bd.tool_edit_file("a/b.txt", "two", "three")
    assert "three" in (box / "a" / "b.txt").read_text(encoding="utf-8")
    assert "a/b.txt" in bd.tool_list_files("*.txt")
    assert "b.txt:2: three" in bd.tool_search_text("thr").replace("\\", "/")


def test_web_search_results_are_read_from_the_page():
    page = ('<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fw&amp;rut=1">Weather <b>TLV</b></a>'
            '<a class="result__snippet" href="x">Sunny, 24°</a>'
            '<a class="result__a" href="https://b.example/">Second</a>')
    rows = bd.parse_ddg(page)
    assert rows[0] == {"title": "Weather TLV", "url": "https://example.com/w", "snippet": "Sunny, 24°"} and rows[1]["url"] == "https://b.example/"


def test_the_whatsapp_tools_over_mcp_stdio(tmp_path):
    srv = tmp_path / "srv"
    srv.mkdir()
    (srv / "main.py").write_text(textwrap.dedent('''
        import json, sys
        for line in sys.stdin:
            m = json.loads(line)
            if "id" not in m:
                continue
            if m["method"] == "initialize":
                r = {"protocolVersion": "2025-06-18", "capabilities": {}}
            elif m["method"] == "tools/list":
                r = {"tools": [{"name": "get_status", "description": "status"}]}
            else:
                r = {"content": [{"type": "text", "text": "called " + m["params"]["name"] + " " + json.dumps(m["params"]["arguments"])}]}
            print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
    '''), encoding="utf-8")
    m = bd.McpStdio(str(srv), sys.executable)
    try:
        assert [t["name"] for t in m.tools()] == ["get_status"]
        assert m.call("get_status", {"x": 1}) == 'called get_status {"x": 1}'
    finally:
        m.proc.kill()


@pytest.fixture()
def provider(box):
    state = {"replies": [], "seen": [], "headers": []}

    class Up(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            state["seen"].append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            state["headers"].append(dict(self.headers.items()))
            code, body, hdr = state["replies"].pop(0)
            raw = json.dumps(body).encode()
            self.send_response(code)
            for k, v in hdr.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    up = ThreadingHTTPServer(("127.0.0.1", 0), Up)
    threading.Thread(target=up.serve_forever, daemon=True).start()
    p = {"upstream": {"base": f"http://127.0.0.1:{up.server_address[1]}/v1"}, "model": "m1"}
    yield p, state
    up.shutdown()


def _tool_call(cid, name, args):
    return {"choices": [{"message": {"content": "", "tool_calls": [{"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 5}}


def _answer(text):
    return {"choices": [{"message": {"content": text}}], "usage": {"prompt_tokens": 120, "completion_tokens": 7}}


def test_a_whole_exchange_contents_then_a_tool_then_the_answer(provider, box):
    p, state = provider
    bd.ensure_folders(["gemini"])
    bd.tool_write_file("notes.txt", "the answer is 42")
    state["replies"] = [(200, _tool_call("c1", "bridge_tools", {}), {}),
                        (200, _tool_call("c2", "bridge_call", {"name": "read_file", "args": {"path": "notes.txt"}}), {}),
                        (200, _tool_call("c3", "bridge_call", {"name": "read_file", "args": {"path": "notes.txt"}}), {}),
                        (200, _answer("42"), {})]
    seen_tools = []
    r = bd.run("gemini", p, "KEY", "m1", "RULES", "MESSAGE", on_tool=lambda t, a: seen_tools.append(t), mcp=FakeMcp())
    assert r["text"] == "42" and r["in"] == 420 and [t for t in r["tools"] if t not in ("bridge_tools", "bridge_rules")] == ["read_file", "read_file"]  # owner 22.11: the table-of-contents calls are recorded for the supervision too
    first = state["seen"][0]
    assert first["messages"][0]["role"] == "system" and "RULES" in first["messages"][0]["content"] and "bridge_tools" in first["messages"][0]["content"]
    assert [t["function"]["name"] for t in first["tools"]][:4] == ["bridge_tools", "bridge_call", "bridge_rules", "save_tool"]
    assert len(first["tools"]) <= 4 + len(bd.DIRECT_TOOLS), "the four, and the everyday tools by name (owner 25.11)"
    assert "get_status" in state["seen"][1]["messages"][-1]["content"], "the table of contents went back"
    assert "the answer is 42" in state["seen"][2]["messages"][-1]["content"]
    assert state["headers"][0]["Authorization"] == "Bearer KEY" and "yb-bridge" in state["headers"][0]["User-Agent"]
    prov = box / "agent" / "providers" / "gemini"
    log = (prov / "requests.log").read_text(encoding="utf-8").splitlines()
    assert sum('"status"' in l for l in log) == 4 and '"parts_chars"' in log[0], "4 requests, and what the first was made of"
    assert len((prov / "tools.log").read_text(encoding="utf-8").splitlines()) == 2 and seen_tools == ["read_file"], "the same call twice runs once"


def test_one_retry_only_when_the_provider_says_when(provider, monkeypatch):
    p, state = provider
    monkeypatch.setattr(bd.time, "sleep", lambda s: None)
    state["replies"] = [(429, {"error": {"message": "slow down"}}, {"Retry-After": "2"}), (200, _answer("ok"), {})]
    assert bd.run("gemini", p, "", "m1", "", "hi", mcp=FakeMcp())["text"] == "ok" and len(state["seen"]) == 2
    state["replies"] = [(429, {"error": {"message": "Resource has been exhausted"}}, {})]
    with pytest.raises(bd.DirectError) as e:
        bd.run("gemini", p, "", "m1", "", "hi", mcp=FakeMcp())
    assert e.value.code == 429 and len(state["seen"]) == 3, "no retry when the provider does not say when"
    state["replies"] = [(429, {"error": {"details": [{"retryDelay": "79188s"}]}}, {})]
    with pytest.raises(bd.DirectError):
        bd.run("gemini", p, "", "m1", "", "hi", mcp=FakeMcp())
    assert len(state["seen"]) == 4, "a daily quota (22 hours) is not waited for"


def test_the_rules_go_as_a_table_of_contents_and_a_rule_is_read_when_needed(provider, box):
    """Owner 21.11: like the tools — the owner's "כלל בסיס" rules and who this group is go in full; every other rule is one line of
    contents, read with bridge_rules when the provider needs it."""
    p, state = provider
    rules = "\n".join(["- *עברית תמיד (יקיר 14.11.2026, כלל בסיס לכל הגשר):* כל תשובה בעברית.",
                       "- *שמות, לא מספרים (יקיר 09.11.2026):* לא כותבים מספר טלפון.", "  המשך הכלל בשורה שנייה.", "",
                       "הקבוצה הנוכחית \"ויוי\".", "# הוראות לשיחה", "- *השם שלך: ויוי*"])
    always, items = bd.split_rules(rules)
    assert "עברית תמיד" in always and "הקבוצה הנוכחית" in always and [t for t, _ in items] == ["שמות, לא מספרים (יקיר 09.11.2026)", "הוראות לשיחה", "השם שלך: ויוי"]
    assert "המשך הכלל בשורה שנייה" in items[0][1]
    state["replies"] = [(200, _tool_call("c1", "bridge_rules", {"number": 1}), {}), (200, _answer("בסדר"), {})]
    assert bd.run("gemini", p, "", "m1", rules, "hi", mcp=FakeMcp())["text"] == "בסדר"
    system = state["seen"][0]["messages"][0]["content"]
    assert "כל תשובה בעברית" in system and "1. שמות, לא מספרים" in system and "לא כותבים מספר טלפון" not in system
    assert "לא כותבים מספר טלפון" in state["seen"][1]["messages"][-1]["content"], "the rule in full when asked"


def test_a_busy_model_is_asked_once_more_after_ten_seconds(provider, monkeypatch):
    """Owner 21.11 18:45: three 503 "high demand" on flash-lite passed when the owner sent again; the bridge asks once more itself."""
    p, state = provider
    waits = []
    monkeypatch.setattr(bd.time, "sleep", lambda s: waits.append(s))
    state["replies"] = [(503, {"error": {"message": "This model is currently experiencing high demand"}}, {}), (200, _answer("ok"), {})]
    assert bd.run("gemini", p, "", "m1", "", "hi", mcp=FakeMcp())["text"] == "ok" and waits == [bd.BUSY_RETRY_SEC]


def test_a_used_up_daily_quota_is_skipped_until_the_providers_own_reset(provider, box, monkeypatch):
    """Owner 21.11 18:45: gemini-3-flash 429 "requests per day, limit 20" four times; the model is never removed, only skipped until
    the time Google gave, and no second request is spent on it."""
    p, state = provider
    raw = {"error": {"code": 429, "message": "Quota exceeded for metric: generate_content_free_tier_requests, limit: 20, model: gemini-3-flash, "
                     "description: Generate content requests per day limit exceeded", "details": [{"retryDelay": "3600s"}]}}
    state["replies"] = [(429, raw, {})]
    with pytest.raises(bd.DirectError):
        bd.run("gemini", p, "", "m3", "", "hi", mcp=FakeMcp())
    assert len(state["seen"]) == 1 and 3500 < bd.exhausted_until("gemini", "m3") - __import__("time").time() <= 3600
    assert bd.exhausted_until("gemini", "m1") == 0
    state["replies"] = [(429, {"error": {"message": "Rate limit: tokens per minute"}}, {})]
    with pytest.raises(bd.DirectError):
        bd.run("gemini", p, "", "m1", "", "hi", mcp=FakeMcp())
    assert bd.exhausted_until("gemini", "m1") == 0, "a per-minute limit is not a daily quota"


def test_every_account_of_a_provider_is_used_in_turn(provider, box, monkeypatch):
    """Owner 21.11 20:40 ("add the keys"): one account's refused key or used-up daily quota moves the same request to the next one."""
    p, state = provider
    (box / "secrets").mkdir(exist_ok=True)
    p = dict(p, key_file="g.key")
    for i, name in enumerate(("g.key", "g.key2", "g.key3")):
        (box / "secrets" / name).write_text(f"K{i + 1}", encoding="utf-8")
    keys = bd.keys_for(p)
    assert keys == ["K1", "K2", "K3"]
    daily = {"error": {"message": "requests per day limit exceeded", "details": [{"retryDelay": "3600s"}]}}
    state["replies"] = [(401, {"error": {"message": "bad key"}}, {}), (429, daily, {}), (200, _answer("ok"), {})]
    assert bd.run("gemini", p, keys, "m1", "", "hi", mcp=FakeMcp())["text"] == "ok"
    assert [h["Authorization"] for h in state["headers"]] == ["Bearer K1", "Bearer K2", "Bearer K3"]
    assert bd.exhausted_until("gemini", "m1", 3) == 0, "one account out is not the model out"
    state["replies"] = [(429, {"error": {"message": "Rate limit: tokens per minute"}}, {})]
    with pytest.raises(bd.DirectError):
        bd.run("gemini", p, keys, "m1", "", "hi", mcp=FakeMcp())
    assert state["headers"][-1]["Authorization"] == "Bearer K1", "a per-minute limit does not burn the other accounts"


def test_cloudflare_daily_allocation_moves_to_the_next_account(tmp_path, monkeypatch):
    """Owner 22.11: Cloudflare's "used up your daily free allocation" gives no reset time, so no account switch happened; and key 2
    belongs to a second account, refused with the first account's number."""
    import bridge_direct as bd
    raw = '{"errors":[{"message":"AiError: AiError: you have used up your daily free allocation of 10,000 neurons"}]}'
    u = bd._daily_until(raw)
    assert u and 0 < u - bd.time.time() <= 86400, "until 00:00 UTC"
    assert bd._key_moves_on(429, raw)
    (tmp_path / "secrets").mkdir()
    (tmp_path / "secrets" / "cf.account").write_text("AAA", encoding="utf-8")
    (tmp_path / "secrets" / "cf.account2").write_text("BBB", encoding="utf-8")
    monkeypatch.setattr(bd, "ROOT", str(tmp_path))
    p = {"upstream": {"base": "https://x/accounts/{account_id}/ai/v1", "account_file": "cf.account"}}
    assert bd._base(p).endswith("/AAA/ai/v1") and bd._base(p, 1).endswith("/BBB/ai/v1") and bd._base(p, 2).endswith("/AAA/ai/v1")


def test_the_translator_placeholder_is_never_a_key(tmp_path, monkeypatch):
    """Owner 22.11: "local-proxy" came last after the real keys and was refused: "key refused" instead of "quota used up"."""
    import bridge_direct as bd
    (tmp_path / "secrets").mkdir()
    (tmp_path / "secrets" / "g.key").write_text("K1", encoding="utf-8")
    (tmp_path / "secrets" / "g.key2").write_text("K2", encoding="utf-8")
    monkeypatch.setattr(bd, "ROOT", str(tmp_path))
    assert bd.keys_for({"key_file": "g.key"}, "local-proxy") == ["K1", "K2"]
    assert bd.keys_for({"key_file": "none.key"}, "real-token") == ["real-token"], "a written key only without key files"
    assert bd.keys_for({}, "local-proxy") == [""]


def test_no_answer_cap_and_an_empty_answer_is_tried_again_with_room(monkeypatch):
    """Owner 22.11: a 2048 cap let thinking models spend it all on thinking — "לא החזיר תשובה" 13 times on Kilo."""
    import bridge_direct as bd
    sent = []
    answers = [{"choices": [{"finish_reason": "length", "message": {"content": "", "reasoning": "x" * 50}}], "usage": {"completion_tokens": 2048}},
               {"choices": [{"finish_reason": "stop", "message": {"content": "התשובה"}}], "usage": {"completion_tokens": 900}}]
    monkeypatch.setattr(bd, "_post", lambda name, p, key, body, timeout: sent.append(dict(body)) or answers.pop(0))
    monkeypatch.setattr(bd, "_append", lambda *a, **k: None)
    r = bd.run("px", {}, [""], "m", "", "שאלה")
    assert r["text"] == "התשובה" and "max_tokens" not in sent[0], "no cap unless the provider sets one"
    sent.clear()
    answers[:] = [{"choices": [{"finish_reason": "length", "message": {"content": ""}}], "usage": {}},
                  {"choices": [{"finish_reason": "stop", "message": {"content": "ok"}}], "usage": {}}]
    bd.run("px", {"max_tokens": 2048}, [""], "m", "", "שאלה")
    assert sent[0]["max_tokens"] == 2048 and sent[1]["max_tokens"] == 8192, "Groq keeps its cap; the retry gets more room"


def test_an_answer_only_in_the_thinking_field_is_used_and_a_real_empty_answer_says_why(monkeypatch):
    import bridge_direct as bd
    monkeypatch.setattr(bd, "_append", lambda *a, **k: None)
    monkeypatch.setattr(bd, "_post", lambda *a, **k: {"choices": [{"finish_reason": "stop", "message": {"content": "", "reasoning": "התשובה בחשיבה"}}]})
    assert bd.run("px", {}, [""], "m", "", "q")["text"] == "התשובה בחשיבה"
    monkeypatch.setattr(bd, "_post", lambda *a, **k: {"choices": [{"finish_reason": "length", "message": {"content": ""}}], "usage": {"completion_tokens": 9}})
    try:
        bd.run("px", {}, [""], "m", "", "q")
        raise AssertionError("must fail")
    except bd.DirectError as e:
        assert "finish_reason=length" in e.raw


def test_a_model_that_stops_at_once_with_nothing_is_asked_once_more(monkeypatch):
    """Owner 23.11 (7.12, supervision 16:59: NVIDIA finish_reason=stop, completion_tokens=1)."""
    import bridge_direct as bd
    monkeypatch.setattr(bd, "_append", lambda *a, **k: None)
    answers = [{"choices": [{"finish_reason": "stop", "message": {"content": ""}}], "usage": {"completion_tokens": 1}},
               {"choices": [{"finish_reason": "stop", "message": {"content": "עכשיו יש תשובה"}}], "usage": {}}]
    monkeypatch.setattr(bd, "_post", lambda *a, **k: answers.pop(0))
    assert bd.run("px", {}, [""], "m", "", "q")["text"] == "עכשיו יש תשובה"
    calls = []
    monkeypatch.setattr(bd, "_post", lambda *a, **k: calls.append(1) or {"choices": [{"finish_reason": "stop", "message": {"content": ""}}], "usage": {"completion_tokens": 1}})
    try:
        bd.run("px", {}, [""], "m", "", "q")
        raise AssertionError("must fail")
    except bd.DirectError as e:
        assert "completion_tokens=1" in e.raw and len(calls) == 2, "once more only, then the exact failure"


def test_every_error_shows_the_servers_exact_text_with_hebrew():
    """Owner 22.11: "כל שגיאה תכיל בדיוק את השגיאה שחזרה מהשרת עם תרגום לעברית" — Gonka's errors were shown as "לא החזיר תשובה"."""
    import agent as a
    raw = '{"error":{"message":"API key is paused or access disabled. Check its status: https://app.gonkabroker.com/api-keys"}}'
    assert a.server_error_text(raw).startswith("API key is paused") and a.classify_down(raw)[0] == "key"
    assert "השהה את המפתח" in a.error_he(a.server_error_text(raw))
    big = 'Error code: 413 - {"error":{"message":"Request too large for model x on tokens per minute (TPM): Limit 8000, Requested 14965"}}'
    assert a.classify_down(big) == ("too_large", 0), "a too-big message is not a quota and never skips the provider"
    assert "8000" in a.error_he(a.server_error_text(big)) and "14965" in a.error_he(a.server_error_text(big))
    text = a.ai_down_text("groq", "x", raw=big)
    assert "השגיאה מהשרת" in text and "Request too large" in text and "בעברית" in text


def test_earlier_tool_results_go_again_in_short_and_are_noted(monkeypatch):
    """Owner 22.11: a search plus a page read grew one answer to 58-74 thousand tokens — only the last round's results go whole."""
    import bridge_direct as bd
    sent = []
    rounds = [{"choices": [{"message": {"tool_calls": [{"id": "1", "function": {"name": "bridge_call", "arguments": '{"name": "web_search", "args": {"q": "a"}}'}}]}}]},
              {"choices": [{"message": {"tool_calls": [{"id": "2", "function": {"name": "bridge_call", "arguments": '{"name": "fetch_url", "args": {"url": "b"}}'}}]}}]},
              {"choices": [{"finish_reason": "stop", "message": {"content": "סיימתי"}}]}]
    monkeypatch.setattr(bd, "_post", lambda name, p, key, body, timeout: sent.append([dict(x) for x in body["messages"]]) or rounds.pop(0))
    monkeypatch.setattr(bd, "_append", lambda *a, **k: None)
    monkeypatch.setattr(bd, "call_tool", lambda name, tool, args, mcp: tool + ":" + "x" * 5000)
    r = bd.run("px", {}, [""], "m", "", "שאלה")
    third = sent[2]
    tool_msgs = [x for x in third if x.get("role") == "tool"]
    assert len(tool_msgs[0]["content"]) < 800 and "מקוצר" in tool_msgs[0]["content"], "the earlier result goes in short"
    assert len(tool_msgs[1]["content"]) > 4000, "the last round's result goes whole"
    assert len(r["tool_notes"]) == 2 and r["tool_notes"][0].startswith("web_search(")


def test_the_translation_tool_chain_never_needs_claude_code(monkeypatch):
    """Owner 22.11 (ACTION-PLAN 2.3): translation is a bridge tool — the local model, then MyMemory, then a provider's direct path."""
    import translate as tr
    tr._cache.clear()
    monkeypatch.setattr(tr, "local", lambda text, model_dir=None: (_ for _ in ()).throw(RuntimeError("no model")))
    monkeypatch.setattr(tr, "mymemory", lambda text, email="": "שלום עולם")
    assert tr.to_hebrew("hello world") == ("שלום עולם", "MyMemory"), "owner 22.11: the remote server first"
    tr._cache.clear()
    monkeypatch.setattr(tr, "mymemory", lambda text, email="": (_ for _ in ()).throw(RuntimeError("quota")))
    assert tr.to_hebrew("hello world", provider=lambda t: "שלום לעולם") == ("שלום לעולם", "ספק")
    tr._cache.clear()
    monkeypatch.setattr(tr, "mymemory", lambda text, email="": "שלום שלום שלום עולם")  # looks wrong: the next engine translates too
    assert tr.to_hebrew("hello world", provider=lambda t: "שלום עולם") == ("שלום עולם", "ספק"), "the better of the two"
    tr._cache.clear()
    monkeypatch.setattr(tr, "mymemory", lambda text, email="": (_ for _ in ()).throw(RuntimeError("quota")))
    assert tr.to_hebrew("hello world") == ("", ""), "nothing answered: empty, never English passed off as Hebrew"


def test_a_draft_follows_the_conversations_automation_by_code(monkeypatch):
    """Owner 22.11 (כלל בסיס: כל דבר נבנה כקוד בגשר): Gemini could not find the segment D draft rules and invented — the bridge adds
    the 🤖 opening and the signature itself, once, and only in that automation's conversation."""
    import bridge_direct as bd
    sig = bd.AUTOMATION_STYLE["segment_d"]["signature"]
    t = bd.draft_text("אח שלי, הנה הטופס.", ["segment_d"])
    assert t.startswith("🤖 ") and t.endswith(sig) and t.count(sig) == 1
    assert bd.draft_text(t, ["segment_d"]) == t, "never twice"
    assert bd.draft_text("שלום", []) == "שלום", "other conversations: no signature"
    calls = []
    monkeypatch.setattr(bd, "MCP", type("M", (), {"call": lambda self, n, a: calls.append((n, a)) or "ok"})())
    monkeypatch.setitem(bd.CTX, "automations", ["segment_d"])
    out = bd.tool_draft_message("972500000000", "תזכורת")
    assert calls[0][0] == "send_message" and calls[0][1]["message"].endswith(sig) and sig in out


def test_a_draft_file_path_is_made_absolute_and_a_report_goes_as_one_pdf(box, monkeypatch):
    """Owner 16.11 + 11.11 (RULES-TO-CODE 2, 3): the bridge completes the path; a report as an image is refused, a PDF goes."""
    import attach
    d = box / "agent" / "home" / "draft_files"
    d.mkdir(parents=True)
    (d / "report.pdf").write_bytes(b"%PDF-1.4 x")
    (d / "report.png").write_bytes(b"png")
    monkeypatch.setattr(attach, "ROOT", str(box))
    monkeypatch.setattr(attach, "DRAFT_FILES", str(d))
    sent = []
    monkeypatch.setattr(bd, "_bridge_send", lambda body: sent.append(body) or '{"success": true}')
    out = bd.tool_draft_message("972500000000", "הדוח היומי", file="report.pdf")
    assert sent and os.path.isabs(sent[0]["media_path"]) and sent[0]["media_path"].endswith("report.pdf")
    assert sent[0]["message"].startswith("🤖")
    out = bd.tool_draft_message("972500000000", "הדוח היומי", file="report.png")
    assert "לא נוצרה" in out and "PDF" in out and len(sent) == 1
    assert "לא נמצא" in bd.tool_draft_message("972500000000", "שלום", file="missing.pdf")


def test_code_is_not_changed_when_the_pull_from_hub_fails(box, monkeypatch):
    """Owner 15.11 (RULES-TO-CODE 11): before an AI changes the bridge's code — pull from hub; not a fast-forward: stop and ask."""
    import subprocess
    (box / ".git").mkdir()
    (box / "x.py").write_text("a = 1\n", encoding="utf-8")
    monkeypatch.setattr(bd, "_PULLED", [0.0])

    class R:
        def __init__(self, code, err=""):
            self.returncode, self.stdout, self.stderr = code, "", err
    calls = []

    def fake(args, **kw):
        calls.append(args[1])
        return R(1) if args[1] == "check-ignore" else R(128, "fatal: Not possible to fast-forward, aborting.")
    monkeypatch.setattr(subprocess, "run", fake)
    out = bd.tool_edit_file("x.py", "a = 1", "a = 2")
    assert "לא בוצע" in out and "שאל את יקיר" in out
    assert (box / "x.py").read_text(encoding="utf-8") == "a = 1\n", "nothing was changed"
    monkeypatch.setattr(subprocess, "run", lambda args, **kw: R(1) if args[1] == "check-ignore" else R(0))
    assert "edited" in bd.tool_edit_file("x.py", "a = 1", "a = 2")


def test_a_lean_provider_gets_tool_results_cut_to_its_minute_budget(monkeypatch):
    """Owner 23.11 (routing test: Groq 'Request too large' on the 15 older messages): lean -> tool results cut to 1500 characters."""
    import bridge_direct as bd
    sent = []
    rounds = [{"choices": [{"message": {"tool_calls": [{"id": "1", "function": {"name": "bridge_call", "arguments": '{"name": "recent_messages", "args": {}}'}}]}}]},
              {"choices": [{"finish_reason": "stop", "message": {"content": "סיימתי"}}]}]
    monkeypatch.setattr(bd, "_post", lambda name, p, key, body, timeout: sent.append([dict(x) for x in body["messages"]]) or rounds.pop(0))
    monkeypatch.setattr(bd, "_append", lambda *a, **k: None)
    monkeypatch.setattr(bd, "call_tool", lambda name, tool, args, mcp: "x" * 9000)
    bd.run("px", {"lean": True}, [""], "m", "", "שאלה")
    tool_msg = [x for x in sent[1] if x.get("role") == "tool"][0]["content"]
    assert len(tool_msg) < 1700 and "מגבלת הספק לדקה" in tool_msg


def test_the_rules_related_to_the_message_go_in_full(monkeypatch):
    """Owner 23.11 (Gemini named the right rule and invented its content): the bridge attaches the matching rules itself."""
    import bridge_direct as bd
    items = [("חתימה", "- *חתימת טיוטות אוטומציית מקטע D:* החתימה מצורפת לטיוטות של אוטומציית מקטע D: בנחת, בנועם 🙏"),
             ("שמות", "- *שמות, לא מספרים:* לא כותבים מספר טלפון במקום אדם")]
    got = bd.related_rules("ההודעה הנוכחית (ענה עליה):\nמה החתימה בטיוטות של אוטומציית מקטע D?", items)
    assert len(got) == 1 and "בנחת" in got[0]
    assert bd.related_rules("ההודעה הנוכחית (ענה עליה):\nמה מזג האוויר מחר?", items) == []
    sent = []
    monkeypatch.setattr(bd, "_post", lambda name, p, key, body, timeout: sent.append(body) or
                        {"choices": [{"finish_reason": "stop", "message": {"content": "בנחת"}}]})
    monkeypatch.setattr(bd, "_append", lambda *a, **k: None)
    monkeypatch.setattr(bd, "split_rules", lambda text: ("", items))
    bd.run("px", {}, [""], "m", "x", "ההודעה הנוכחית (ענה עליה):\nמה החתימה בטיוטות של אוטומציית מקטע D?")
    assert "הגשר צירף אותם במלואם" in sent[0]["messages"][0]["content"] and "בנחת, בנועם" in sent[0]["messages"][0]["content"]


def test_the_session_summary_survives_a_thinking_model(monkeypatch):
    """Owner 23.11 (routing test, NVIDIA: 'NoneType' object has no attribute 'strip'): content null -> the thinking field;
    stopped on length with nothing -> once more with more room."""
    import bridge_direct as bd
    answers = [{"choices": [{"finish_reason": "stop", "message": {"content": None, "reasoning": "תקציר מהחשיבה"}}]}]
    monkeypatch.setattr(bd, "_post", lambda *a, **k: answers.pop(0))
    assert bd.summarize("px", {}, "", "m", "שיחה") == "תקציר מהחשיבה"
    sent = []
    answers = [{"choices": [{"finish_reason": "length", "message": {"content": None}}]},
               {"choices": [{"finish_reason": "stop", "message": {"content": "תקציר"}}]}]
    monkeypatch.setattr(bd, "_post", lambda name, p, key, body, timeout: sent.append(body["max_tokens"]) or answers.pop(0))
    assert bd.summarize("px", {}, "", "m", "שיחה") == "תקציר" and sent == [1600, 6400]


def test_template_tokens_are_no_answer_and_a_length_stop_without_a_cap_retries_with_room(monkeypatch):
    """Owner 23.11 (routing test, Cloudflare): '<|start|>assistant' as the whole answer; completion_tokens=256 (its own default)."""
    import bridge_direct as bd
    sent = []
    answers = [{"choices": [{"finish_reason": "length", "message": {"content": "<|start|>assistant"}}]},
               {"choices": [{"finish_reason": "stop", "message": {"content": "<|channel|>final תשובה"}}]}]
    monkeypatch.setattr(bd, "_post", lambda name, p, key, body, timeout: sent.append(body.get("max_tokens")) or answers.pop(0))
    monkeypatch.setattr(bd, "_append", lambda *a, **k: None)
    r = bd.run("px", {}, [""], "m", "", "שאלה")
    assert r["text"] == "תשובה" and sent == [None, 8192]


def test_a_per_minute_limit_gets_two_waits_a_busy_model_one(provider, monkeypatch):
    """Owner 23.11 (routing test: Groq's second try fell in the same minute window)."""
    p, state = provider
    monkeypatch.setattr(bd.time, "sleep", lambda s: None)
    lim = (429, {"error": {"message": "Rate limit reached ... Please try again in 20s"}}, {})
    state["replies"] = [lim, lim, (200, _answer("ok"), {})]
    assert bd.run("gemini", p, "", "m1", "", "hi", mcp=FakeMcp())["text"] == "ok" and len(state["seen"]) == 3
    state["replies"] = [lim, lim, lim]
    with pytest.raises(bd.DirectError):
        bd.run("gemini", p, "", "m1", "", "hi", mcp=FakeMcp())
    assert len(state["seen"]) == 6, "three tries, not more"
    busy = (503, {"error": {"message": "high demand"}}, {})
    state["replies"] = [busy, busy, (200, _answer("ok"), {})]
    with pytest.raises(bd.DirectError):
        bd.run("gemini", p, "", "m1", "", "hi", mcp=FakeMcp())
    assert len(state["seen"]) == 8, "a busy model: one wait only"
