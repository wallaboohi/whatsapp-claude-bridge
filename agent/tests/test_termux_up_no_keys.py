"""בקשת יקיר 01.12: הרמת Termux בטלפון לא נוגעת במסך ולא מקלידה מקשים - רק מבקשת מהאפליקציה להריץ את הסקריפט שכבר נמצא במכשיר."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "tools"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import phone_access as pa  # noqa: E402


def test_termux_up_sends_no_keys_and_no_unlock(monkeypatch):
    calls = []
    monkeypatch.setattr(pa, "in_call", lambda: False)
    monkeypatch.setattr(pa, "unlock", lambda: calls.append("unlock") or {"ok": True})
    monkeypatch.setattr(pa, "adb", lambda *a, **k: calls.append(" ".join(a)) or (0, "Broadcast completed: result=0"))
    monkeypatch.setattr(pa, "_helper", lambda *a, **k: {})
    monkeypatch.setattr(pa.time, "sleep", lambda s: None)

    class R:
        stdout = b"ok\n"
    monkeypatch.setattr(pa.subprocess, "run", lambda *a, **k: R())
    r = pa.termux_up()
    assert r["ok"] and r["app_heal_sent"]
    assert not any("input" in c or c == "unlock" for c in calls)
    assert any("il.booh.bot/.HealReceiver" in c for c in calls)
