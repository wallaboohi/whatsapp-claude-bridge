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


def test_scoped_message_reads_cannot_escape_the_current_group(monkeypatch, tmp_path):
    db_path = tmp_path / "messages.db"
    con = sqlite3.connect(db_path)
    con.executescript("""
        CREATE TABLE chats (jid TEXT PRIMARY KEY, name TEXT);
        CREATE TABLE messages (timestamp TEXT, sender TEXT, content TEXT, is_from_me INTEGER,
                               chat_jid TEXT, id TEXT, media_type TEXT);
        INSERT INTO chats VALUES ('rita@g.us', 'Rita'), ('owner@g.us', 'Owner');
        INSERT INTO messages VALUES ('2026-11-15T10:00:00', 'Rita', 'group text', 0, 'rita@g.us', 'r1', '');
        INSERT INTO messages VALUES ('2026-11-15T10:00:30', 'Owner', 'owner text', 1, 'rita@g.us', 'r2', '');
        INSERT INTO messages VALUES ('2026-11-15T10:01:00', 'Owner', 'private secret', 0, 'owner@g.us', 'o1', '');
    """)
    con.commit()
    con.close()
    monkeypatch.setattr(whatsapp, "MESSAGES_DB_PATH", str(db_path))
    monkeypatch.setattr(whatsapp, "CHAT_SCOPE", "rita@g.us")

    visible = whatsapp.list_messages(include_context=False)
    assert "group text" in visible
    assert "owner text" not in visible
    assert "private secret" not in visible
    assert whatsapp.list_messages(chat_jid="owner@g.us", include_context=False) == []
    assert whatsapp.download_media("r2", "rita@g.us") is None
    with pytest.raises(ValueError, match="outside this conversation"):
        whatsapp.get_message_context("o1")


def test_scoped_group_tools_reject_other_group_and_hide_owner_drafts(monkeypatch):
    monkeypatch.setattr(extras, "CHAT_SCOPE", "rita@g.us")
    monkeypatch.setattr(extras, "_group_request", lambda *a, **k: (_ for _ in ()).throw(AssertionError("out-of-scope request")))
    assert extras.group_info("owner@g.us")["error"]
    assert extras.set_group_name("owner@g.us", "שם")["success"] is False
    assert extras.drafts("pending", 20) == []


def test_scoped_transcripts_match_only_non_owner_messages(monkeypatch):
    monkeypatch.setattr(extras, "CHAT_SCOPE", "rita@g.us")
    def rows(db, sql, args=()):
        if db == extras.AGENT_DB:
            return [{"id": "from_rita", "chat_jid": "rita@g.us", "text": "voice"},
                    {"id": "from_owner", "chat_jid": "rita@g.us", "text": "private voice"}]
        return [{"id": "from_rita"}]
    monkeypatch.setattr(extras, "_rows", rows)
    assert [r["id"] for r in extras.transcripts(None, None, 20)] == ["from_rita"]
