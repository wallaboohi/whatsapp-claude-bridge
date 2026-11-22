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
