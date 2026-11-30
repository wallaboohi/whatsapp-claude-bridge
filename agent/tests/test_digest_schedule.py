"""Owner 01.12: the fault digest goes out at 08:00 and 20:00, not every hour."""
import datetime as dt

from test_agent import agent  # noqa: F401


def test_next_digest_time_is_08_or_20(agent):
    mod, _ = agent
    d = dt.datetime
    assert mod.next_digest_time(d(2026, 12, 1, 3, 0)) == d(2026, 12, 1, 8, 0)
    assert mod.next_digest_time(d(2026, 12, 1, 8, 0)) == d(2026, 12, 1, 20, 0)
    assert mod.next_digest_time(d(2026, 12, 1, 12, 30)) == d(2026, 12, 1, 20, 0)
    assert mod.next_digest_time(d(2026, 12, 1, 20, 0, 1)) == d(2026, 12, 2, 8, 0)
    assert mod.next_digest_time(d(2026, 12, 1, 12, 0), ["09:15"]) == d(2026, 12, 2, 9, 15)
