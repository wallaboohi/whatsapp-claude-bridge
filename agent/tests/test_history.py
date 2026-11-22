"""Owner 22.11 (CONTINUITY-SPEC part B): the long-term memory on drive Y — bridge software, no AI."""
import os

import history as h


def test_topics_search_rebuild_and_quota(tmp_path):
    base = str(tmp_path)
    t = h.topics_for("תכין טיוטה לכאמל במקטע D: מחר להחתים את הציוד במחסן, ותבדוק מזג אוויר בארגמן, 24 מעלות")
    assert {"טיוטות", "מקטע D", "מזג אוויר"} <= set(t) and len(t) <= 20 and "#עלות" not in t
    h.record("gemini", "g1@g.us", "4M-D", "יקיר", "תכין טיוטה לכאמל: מחר להחתים ציוד במחסן", base=base)
    h.record("gemini", "g2@g.us", "פיתוח", "יקיר", "מה מזג האוויר מחר בארגמן?", base=base)
    assert len(h.search("gemini", "כאמל", base=base)) == 1, "a word with a Hebrew prefix is found by its base"
    assert len(h.search("gemini", topic="מזג אוויר", base=base)) == 1 and len(h.search("gemini", chat="פיתוח", base=base)) == 1
    os.remove(os.path.join(base, "gemini", "index.sqlite"))
    assert len(h.search("gemini", "מחסן", base=base)) == 1, "a missing index is rebuilt from the journal"
    assert h.enforce_quota("gemini", quota_gb=1000, base=base) == []
    assert len(h.enforce_quota("gemini", quota_gb=0, base=base)) == 1, "over the quota: the oldest day leaves"
