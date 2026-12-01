"""Owner 01.12: reading the phone's notifications must never open/unlock the phone (it ran every 2 minutes and typed the code in a loop)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "tools"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import phone_access as pa  # noqa: E402


def test_notifications_does_not_unlock(monkeypatch):
    calls = []
    monkeypatch.setattr(pa, "ready", lambda: calls.append("ready") or {"ok": True})
    monkeypatch.setattr(pa, "unlock", lambda: calls.append("unlock") or {"ok": True})
    monkeypatch.setattr(pa, "adb", lambda *a, **k: (0, "NotificationRecord(0x1 pkg=com.x\n  android.title=String (hi)\n  android.text=String (yo)\n"))
    r = pa.notifications(5)
    assert r["ok"] and r["count"] == 1
    assert calls == []
