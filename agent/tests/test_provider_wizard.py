"""/הוספת ספק חדש (owner 23.11): a software wizard from any group, no AI; nothing is written before the last "כן"."""
import json

import provider_wizard as pw


def env(tmp_path, http):
    kv = {}
    pf = tmp_path / "providers.json"
    pf.write_text(json.dumps({"groq": {"short": "Groq"}}), encoding="utf-8")
    return pw.Env(kv.get, kv.__setitem__, str(pf), str(tmp_path / "secrets"), lambda n: 29, http), pf, kv


def fake_http(method, url, key, body=None, timeout=25):
    if key != "sk-good-key-123":
        return 401, {"error": {"message": "Invalid API key"}}
    if url.endswith("/models"):
        return 200, {"data": [{"id": "mistral-large"}, {"id": "mistral-small"}, {"id": "codestral"}]}
    return 200, {"choices": [{"message": {"content": "שלום"}}]}


def test_the_whole_way_from_command_to_provider(tmp_path):
    e, pf, kv = env(tmp_path, fake_http)
    G = "1203@g.us"
    assert pw.turn(e, G, "שלום") is None, "not started: not the wizard's message"
    assert "שלב 1" in pw.turn(e, G, "/הוספת ספק חדש")
    assert "כבר יש ספק" in pw.turn(e, G, "groq")
    assert "שלב 2" in pw.turn(e, G, "mistral - מיסטרל")
    assert "שלב 3" in pw.turn(e, G, "3")
    bad = pw.turn(e, G, "sk-wrong-key-999")
    assert "Invalid API key" in bad and not (tmp_path / "secrets").exists(), "the provider's own error; the key is not saved"
    lst = pw.turn(e, G, "sk-good-key-123")
    assert "3 מודלים" in lst and "mistral-large" in lst
    assert "codestral" in pw.turn(e, G, "code") and "mistral-large" not in pw.turn(e, G, "code"), "a word filters the list"
    ok = pw.turn(e, G, "1")
    assert "לאשר" in ok and "codestral" in ok and "שלום" in ok
    assert json.loads(pf.read_text(encoding="utf-8")).keys() == {"groq"}, "nothing written before כן"
    done = pw.turn(e, G, "כן")
    assert "/29" in done and "sk-good" not in done, "the key is never shown back"
    p = json.loads(pf.read_text(encoding="utf-8"))["mistral"]
    assert p["upstream"]["base"] == "https://api.mistral.ai/v1" and p["model"] == "codestral" and p["base_url"].endswith("/p/mistral")
    assert "daily_limit" not in p, "no guessed limits"
    assert (tmp_path / "secrets" / "mistral.key").read_text(encoding="utf-8") == "sk-good-key-123"
    assert not pw.active(e, G)


def test_cancel_at_any_step_writes_nothing(tmp_path):
    e, pf, kv = env(tmp_path, fake_http)
    G = "1203@g.us"
    pw.turn(e, G, "/הוספת ספק חדש")
    pw.turn(e, G, "deepseek")
    assert "בוטל" in pw.turn(e, G, "ביטול")
    assert not pw.active(e, G) and pw.turn(e, G, "4") is None
    assert json.loads(pf.read_text(encoding="utf-8")).keys() == {"groq"}
