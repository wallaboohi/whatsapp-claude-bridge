"""Owner 01.12: a private group switched by hand to a non-direct provider must still be answered (direct ladder), not fail with a fake bridge fault."""
import importlib


def test_private_group_with_hand_picked_non_direct_provider_uses_the_direct_ladder(monkeypatch):
    import agent as a
    monkeypatch.setattr(a, "_provider_state", lambda: {"groups": {"G@g.us": {"provider": "ollama", "model": "x"}}, "provider": "claude"})
    monkeypatch.setattr(a, "providers", lambda: {"ollama": {"kind": "ollama"}, "claude": {"kind": "claude"}, "gemini": {"kind": "anthropic", "upstream": "u"}})
    monkeypatch.setattr(a, "private_chat", lambda c: True)
    monkeypatch.setattr(a, "provider_ready", lambda n: True)
    monkeypatch.setattr(a, "auto_ladder", lambda: [])
    assert a.active_provider("G@g.us") == ("gemini", None)


def test_non_private_group_keeps_its_own_choice(monkeypatch):
    import agent as a
    monkeypatch.setattr(a, "_provider_state", lambda: {"groups": {"G@g.us": {"provider": "ollama", "model": "x"}}})
    monkeypatch.setattr(a, "providers", lambda: {"ollama": {"kind": "ollama"}})
    monkeypatch.setattr(a, "private_chat", lambda c: False)
    assert a.active_provider("G@g.us") == ("ollama", "x")
