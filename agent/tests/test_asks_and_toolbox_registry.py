"""יקיר 01.12.2026: רשימת הנושאים הפתוחים הייתה לא אמינה, ורשומת ארגז הכלים דיווחה כפול.
הבדיקות כאן שומרות על שני הכללים בקוד: הודעה שהגשר שלח אינה בקשה, שאלה שנענתה נסגרת, ובקשה לעבודה נשארת פתוחה;
לכל קובץ כלי רשומה אחת, ובתיאור בעברית.
"""
import datetime as dt
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools"))
import asks  # noqa: E402
import toolbox_sync  # noqa: E402


def _messages_db(path, mids=("bridge-1",)):
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE send_log (id INTEGER PRIMARY KEY, recipient TEXT, message_id TEXT, ok BOOLEAN, detail TEXT, timestamp TEXT)")
    for i, m in enumerate(mids, 1):
        db.execute("INSERT INTO send_log (id, recipient, message_id) VALUES (?, ?, ?)", (i, "ctl@g.us", m))
    db.commit()
    db.close()
    return path


def test_a_message_the_bridge_sent_is_not_an_ask(tmp_path, monkeypatch):
    monkeypatch.setattr(asks, "MSG_DB", _messages_db(str(tmp_path / "messages.db")))
    db = str(tmp_path / "agent.db")
    when = dt.datetime.now().replace(second=0, microsecond=0).isoformat(sep=" ")
    assert asks.record("ctl@g.us", "bridge-1", when, "☀️ *בוקר טוב* — היום ביומן: כל היום · וישלח", path=db) is None
    assert asks.open_asks(path=db) == []
    assert asks.record("ctl@g.us", "owner-1", when, "תבדוק למה הדוח לא נשלח הבוקר ותתקן", path=db) is not None


def test_the_owner_question_is_recognised_and_a_request_is_not():
    assert asks.is_question("מה דעתך על המרחב המארח כאן?")
    assert asks.is_question("למה אין הקראה מתפרצת")
    assert not asks.is_question("תבדוק אם הדוח נשלח?")       # בקשה עם סימן שאלה = עבודה
    assert not asks.is_question("אני רוצה שתסיים את זה")     # ציווי
    assert not asks.is_question("")


def test_the_same_message_twice_within_minutes_is_one_topic(tmp_path, monkeypatch):
    monkeypatch.setattr(asks, "MSG_DB", str(tmp_path / "absent.db"))
    db = str(tmp_path / "agent.db")
    when = dt.datetime.now().replace(second=0, microsecond=0)
    first = asks.record("a@g.us", "m1", when.isoformat(sep=" "), "תכין לי דף החתמה חדש למכשירי הקשר", path=db)
    again = asks.record("b@g.us", "m2", when.isoformat(sep=" "), "*תכין לי דף החתמה חדש למכשירי הקשר", path=db)
    assert first and again is None
    assert len(asks.open_asks(path=db)) == 1


def test_an_answered_question_closes_and_a_request_stays(tmp_path, monkeypatch):
    monkeypatch.setattr(asks, "MSG_DB", str(tmp_path / "absent.db"))
    db = str(tmp_path / "agent.db")
    t = dt.datetime.now().replace(second=0, microsecond=0)
    q = asks.record("ctl@g.us", "q1", t.isoformat(sep=" "), "מי עונה לי כאן עכשיו בקבוצה", path=db)
    req = asks.record("ctl@g.us", "r1", t.isoformat(sep=" "), "תתקן את רשומת ארגז הכלים ותדווח בסיום", path=db)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE sent (at TEXT, recipient TEXT, text TEXT, ok INTEGER, detail TEXT)")
    con.execute("INSERT INTO sent VALUES (?, ?, ?, 1, '')",
                ((t + dt.timedelta(minutes=2)).isoformat(timespec="seconds"), "ctl@g.us", "🤖 *Claude · Opus* עונה כאן הבינה שבגשר, מהמחשב הנייח"))
    con.commit()
    con.close()
    closed = asks.close_answered(path=db)
    assert [i for i, _ in closed] == [q]
    assert [r[0] for r in asks.open_asks(path=db)] == [req], "בקשה לעבודה לא נסגרת לבד"


def test_a_status_message_is_not_an_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(asks, "MSG_DB", str(tmp_path / "absent.db"))
    db = str(tmp_path / "agent.db")
    t = dt.datetime.now().replace(second=0, microsecond=0)
    asks.record("ctl@g.us", "q1", t.isoformat(sep=" "), "מתי הדוח יישלח היום", path=db)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE sent (at TEXT, recipient TEXT, text TEXT, ok INTEGER, detail TEXT)")
    con.execute("INSERT INTO sent VALUES (?, ?, ?, 1, '')",
                ((t + dt.timedelta(minutes=1)).isoformat(timespec="seconds"), "ctl@g.us", "🤖 _⏳ מְבַצֵּעַ אֶת הַפְּקוּדָה…"))
    con.commit()
    con.close()
    assert asks.close_answered(path=db) == []


def test_one_record_per_tool_file():
    tools = [
        {"id": "audio_digest", "use": "tools/audio_digest.py speak|briefing"},
        {"id": "pymupdf", "kind": "py", "probe": "pymupdf"},
        {"id": "gsheet_write.py", "kind": "script", "probe": "gsheet_write", "paths": ["<<YB_HOME_FWD>>/whatsapp-mcp/tools/gsheet_write.py"]},
    ]
    assert toolbox_sync.registered_files(tools) == {"tools/audio_digest.py", "tools/gsheet_write.py"}
    scanned, _ = toolbox_sync.scan(tools)
    scanned_files = {toolbox_sync.file_of(t) for t in scanned}
    assert "tools/audio_digest.py" not in scanned_files and "tools/gsheet_write.py" not in scanned_files


def test_a_scanned_record_is_in_hebrew():
    assert toolbox_sync.hebrew_label("tools/audio_digest.py", "Audio digest: voice notes for WhatsApp")[0]
    name, _why = toolbox_sync.hebrew_label("tools/arxiv.py", "שליפת מאמרים מארכיב")
    assert name == "שליפת מאמרים מארכיב", "כותרת בעברית נשארת כמו שהיא"
