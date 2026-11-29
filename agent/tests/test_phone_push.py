"""דחיפת תשובות לטלפון (29.11): שעות פעילות, תיוג התראות."""
import datetime as dt
import importlib.util
import os

_p = os.path.join(os.path.dirname(__file__), "..", "..", "tools", "phone_push.py")
_s = importlib.util.spec_from_file_location("phone_push", _p)
pp = importlib.util.module_from_spec(_s)
_s.loader.exec_module(pp)


def test_hours():
    c = {"hours": "05:00-22:00"}
    assert pp.in_hours(dt.datetime(2026, 11, 29, 5, 0), c)
    assert pp.in_hours(dt.datetime(2026, 11, 29, 21, 59), c)
    assert not pp.in_hours(dt.datetime(2026, 11, 29, 22, 0), c)
    assert not pp.in_hours(dt.datetime(2026, 11, 29, 4, 59), c)


def test_labels():
    assert pp._label({"pkg": "com.whatsapp", "title": "ריף", "text": "היי"}) == "הודעה בווצאפ מריף"
    assert pp._label({"pkg": "com.whatsapp", "title": "WhatsApp", "text": "3 messages"}) == ""
    assert pp._label({"pkg": "com.google.android.apps.messaging", "title": "אמא", "text": "x"}) == "הודעת SMS מאמא"
    assert pp._label({"pkg": "com.android.systemui", "title": "x", "text": "y"}) == ""
    assert "שלא ענית" in pp._label({"pkg": "com.google.android.dialer", "title": "אמא", "text": "שיחה שלא נענתה"})
