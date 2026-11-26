"""Owner 24.11: topic branches (ענפי עניינים) from call recordings + voice notes, and the precise injection."""
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import branches as B  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_agent import agent  # noqa: E402,F401  (the agent fixture)


def _phone_db(path):
    c = sqlite3.connect(path)
    c.executescript("""CREATE TABLE identities (phone TEXT, lid TEXT, name TEXT, contact_name TEXT, wa_name TEXT, push_name TEXT);
        CREATE TABLE recordings (id INTEGER PRIMARY KEY, phone TEXT, transcript TEXT, segments TEXT, started_ms INTEGER,
        mtime INTEGER, source TEXT, status TEXT);""")
    c.execute("INSERT INTO identities VALUES ('972500000001', NULL, 'רון ברבר', NULL, NULL, NULL)")
    segs = [{"start": 3.0, "end": 6.0, "text": "שלום מה נשמע"},
            {"start": 65.0, "end": 70.0, "text": "סיכמנו שהפגישה מחר בעשר במשרד"},
            {"start": 80.0, "end": 84.0, "text": "המחיר 3,000 שקל כולל הכול"}]
    c.execute("INSERT INTO recordings VALUES (7, '972500000001', ?, ?, 1795400000000, 0, 'whatsapp', 'done')",
              (" ".join(s["text"] for s in segs), json.dumps(segs, ensure_ascii=False)))
    c.commit()
    c.close()


def test_ingest_files_calls_into_person_and_topic_branches(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "DB", str(tmp_path / "b.db"))
    monkeypatch.setattr(B, "PHONE_DB", str(tmp_path / "p.db"))
    monkeypatch.setattr(B, "AGENT_DB", str(tmp_path / "none.db"))
    _phone_db(str(tmp_path / "p.db"))
    r = B.ingest()
    assert r["added"]["calls"] == 1
    assert B.ingest()["added"]["calls"] == 0          # idempotent
    b = B.branch("רון ברבר")
    facts = [f["text"] for f in b["latest"][0]["facts"]]
    assert "סיכמנו שהפגישה מחר בעשר במשרד" in facts and "המחיר 3,000 שקל כולל הכול" in facts
    assert "שלום מה נשמע" not in facts                # small talk is not a fact
    assert b["latest"][0]["source"] == "שיחת ווצאפ" and b["latest"][0]["ref"] == "#7"
    assert any(x["title"] == "פגישות וזמנים" for x in B.branches("topic")["branches"])


def test_retrieve_injects_only_what_the_message_is_about(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "DB", str(tmp_path / "b.db"))
    monkeypatch.setattr(B, "PHONE_DB", str(tmp_path / "p.db"))
    monkeypatch.setattr(B, "AGENT_DB", str(tmp_path / "none.db"))
    _phone_db(str(tmp_path / "p.db"))
    B.ingest()
    block = B.retrieve("מה סיכמתי עם רון?")
    assert block.startswith("📌") and "סיכמנו שהפגישה מחר בעשר במשרד" in block and "#7" in block and "01:05" in block
    assert len(block) <= 900
    assert B.retrieve("מה השעה בלונדון") == ""          # nothing about it: nothing injected
    assert "פגישות וזמנים" in B.retrieve("תזכיר לי את הפגישה של מחר")   # clearly about meetings: the topic branch


def test_conversation_pack_carries_the_branch_block(agent, monkeypatch):
    agent = agent[0]
    monkeypatch.setattr(agent, "branches_block", lambda text: "📌 מידע מרוכז עדכני: בדיקה" if text and "רון" in text else "")
    pack = agent.conversation_pack(agent.PRIMARY, current="מה עם רון?")
    assert "📌 מידע מרוכז עדכני: בדיקה" in pack
    assert "📌" not in agent.conversation_pack(agent.PRIMARY, current="מה השעה")
