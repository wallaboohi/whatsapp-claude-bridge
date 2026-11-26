import extras
import sqlite3

import pytest
import whatsapp


class Response:
    def __init__(self, value):
        self.value = value

    def raise_for_status(self):
        pass

    def json(self):
        return self.value


def test_group_info_reads_live_name_from_bridge(monkeypatch):
    seen = []
    monkeypatch.setattr(extras, "WHATSAPP_API_BASE_URL", "http://bridge/api")
    monkeypatch.setattr(extras, "_auth", lambda: {"Authorization": "Bearer test"})
    monkeypatch.setattr(extras.requests, "post", lambda *a, **k: seen.append((a, k)) or Response({"success": True, "name": "קבוצת בדיקה"}))

    result = extras.group_info("123@g.us")

    assert result == {"success": True, "name": "קבוצת בדיקה"}
    assert seen[0][0][0] == "http://bridge/api/group_info"
    assert seen[0][1]["json"] == {"jid": "123@g.us"}
    assert seen[0][1]["headers"] == {"Authorization": "Bearer test"}


def test_set_group_name_requires_group_and_nonempty_name(monkeypatch):
    def unexpected_request(*args, **kwargs):
        raise AssertionError("invalid input must not reach the bridge")

    monkeypatch.setattr(extras.requests, "post", unexpected_request)

    assert extras.set_group_name("123@s.whatsapp.net", "שם")["success"] is False
    assert extras.set_group_name("123@g.us", "  ")["success"] is False
    assert extras.set_group_name("123@g.us", "א" * 101)["success"] is False


def test_set_group_name_updates_bridge(monkeypatch):
    seen = []
    monkeypatch.setattr(extras, "WHATSAPP_API_BASE_URL", "http://bridge/api")
    monkeypatch.setattr(extras.requests, "post", lambda *a, **k: seen.append((a, k)) or Response({"success": True}))

    result = extras.set_group_name("123@g.us", "  שם חדש  ")

    assert result == {"success": True}
    assert seen[0][0][0] == "http://bridge/api/set_group"
    assert seen[0][1]["json"] == {"jid": "123@g.us", "name": "שם חדש"}


ROWS = [
    {"timestamp": "2026-11-15T10:00:00", "sender": "Rita", "chat_name": "Rita", "content": "group text", "is_from_me": 0, "chat_jid": "rita@g.us", "id": "r1", "media_type": ""},
    {"timestamp": "2026-11-15T10:00:30", "sender": "Owner", "chat_name": "Rita", "content": "owner text", "is_from_me": 1, "chat_jid": "rita@g.us", "id": "r2", "media_type": ""},
    {"timestamp": "2026-11-15T10:01:00", "sender": "Owner", "chat_name": "Owner", "content": "private secret", "is_from_me": 0, "chat_jid": "owner@g.us", "id": "o1", "media_type": ""},
]


def fake_bridge_read(kind, **params):
    rows = ROWS
    if kind == "context":
        return [r for r in rows if r["id"] == params["message_id"]]
    if params.get("chat_jid"):
        rows = [r for r in rows if r["chat_jid"] == params["chat_jid"]]
    return rows


def test_scoped_message_reads_cannot_escape_the_current_group(monkeypatch):
    monkeypatch.setattr(whatsapp, "_bridge_read", fake_bridge_read)
    monkeypatch.setattr(whatsapp, "CHAT_SCOPE", "rita@g.us")

    visible = whatsapp.list_messages(include_context=False)
    assert "group text" in visible
    assert "owner text" in visible
    assert "private secret" not in visible
    assert "group text" not in whatsapp.list_messages(chat_jid="owner@g.us", include_context=False)
    with pytest.raises(ValueError, match="outside this conversation"):
        whatsapp.get_message_context("o1")


def test_scoped_group_tools_reject_other_group_and_hide_owner_drafts(monkeypatch):
    monkeypatch.setattr(extras, "CHAT_SCOPE", "rita@g.us")
    monkeypatch.setattr(extras, "_group_request", lambda *a, **k: (_ for _ in ()).throw(AssertionError("out-of-scope request")))
    assert extras.group_info("owner@g.us")["error"]
    assert extras.set_group_name("owner@g.us", "שם")["success"] is False
    assert extras.drafts("pending", 20) == []


def test_scoped_transcripts_include_owner_messages_of_the_group(monkeypatch):
    monkeypatch.setattr(extras, "CHAT_SCOPE", "rita@g.us")
    monkeypatch.setattr(extras, "_bridge_read", fake_bridge_read)
    monkeypatch.setattr(extras, "_agent_rows", lambda *a, **k: [{"id": "r1", "chat_jid": "rita@g.us", "text": "voice"},
                                                                {"id": "r2", "chat_jid": "rita@g.us", "text": "owner voice"},
                                                                {"id": "o1", "chat_jid": "owner@g.us", "text": "other chat"}])
    assert [r["id"] for r in extras.transcripts(None, None, 20)] == ["r1", "r2"]
