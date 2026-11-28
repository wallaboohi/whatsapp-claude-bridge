"""Owner 28.11 (סינוס שומר הקופה): the kiosk calculator is code - prices, balance (may go negative), void, cross-check, daily summary."""
import importlib.util
import os

import bridge_direct as bd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def ledger(tmp_path):
    spec = importlib.util.spec_from_file_location("kiosk_ledger_t", os.path.join(ROOT, "tools", "kiosk_ledger.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.DB = str(tmp_path / "k.db")
    return m


def test_balance_prices_void_and_negative(tmp_path):
    k = ledger(tmp_path)
    assert "100 ₪" in k.run(["deposit", "100", "פתיחה"])
    k.run(["price", "set", "שוקו", "7"])
    assert "*79 ₪*" in k.run(["buy", "שוקו", "במבה=14"])
    out = k.run(["buy", "ביסלי"])
    assert "אין מחיר" in out and "*79 ₪*" in out  # unknown price: kept, not guessed, not in the balance
    assert "נכנסו ליתרה" in k.run(["price", "set", "ביסלי", "6.5"]) and "*72.5 ₪*" in k.run(["status"])
    assert "בוטל" in k.run(["void", "last"]) and "*79 ₪*" in k.run(["status"])
    out = k.run(["buy", "שוקו*20"])
    assert "במינוס" in out and "-61 ₪" in out  # allowed to go below zero


def test_cross_check_and_daily(tmp_path):
    k = ledger(tmp_path)
    k.run(["deposit", "50"])
    k.run(["price", "set", "שוקו", "7"])
    k.run(["buy", "שוקו"])
    assert "מתאים בדיוק" in k.run(["kiosk-balance", "43"])
    out = k.run(["kiosk-balance", "40"])
    assert "הפרש -3 ₪" in out and "פחות" in out
    d = k.run(["daily"])
    assert "אבא תימני" in d and "43 ₪" in d


def test_owner_states_the_real_balance(tmp_path):
    k = ledger(tmp_path)
    k.run(["deposit", "50"])
    out = k.run(["set-balance", "120"])
    assert "עוד לא בוצע" in out and "+70 ₪" in out and "*50 ₪*" in k.run(["status"]), "a proposal changes nothing"
    k.run(["buy", "שוקו=7"])  # the ledger moved after the proposal: it must be refused, never applied over a changed base
    try:
        k.run(["set-balance", "--confirm"])
        assert False, "stale proposal"
    except SystemExit as e:
        assert "השתנתה" in str(e.code)
    k.run(["set-balance", "120"])
    out = k.run(["set-balance", "--confirm"])
    assert "*120 ₪*" in out and "+77 ₪" in out and "*120 ₪*" in k.run(["status"])
    try:
        k.run(["set-balance", "--confirm"])
        assert False, "nothing pending"
    except SystemExit:
        pass


def test_kiosk_talk_is_routed_by_the_context_system(tmp_path, monkeypatch):
    """Owner 28.11: no separate stream — a talk caught by the phone's listener reaches the kiosk topic through branches.ingest."""
    import sqlite3
    import branches
    pa = tmp_path / "phone_audio.db"
    c = sqlite3.connect(pa)
    c.execute("CREATE TABLE rec (id INTEGER PRIMARY KEY, started TEXT, status TEXT, transcript TEXT)")
    c.executemany("INSERT INTO rec VALUES (?,?,?,?)", [
        (1, "2026-11-29T10:00:00", "transcribed", "אני בודק את היתרה של ריף בקיוסק אצל המוכר. יש לה 42 שקלים."),
        (2, "2026-11-29T14:00:00", "transcribed", "מה קורה עם הפגישה מחר בשעה 10:00?")])
    c.commit()
    c.close()
    monkeypatch.setenv("WA_PHONE_AUDIO_DB", str(pa))
    monkeypatch.setattr(branches, "DB", str(tmp_path / "b.db"))
    monkeypatch.setattr(branches, "PHONE_DB", str(tmp_path / "none.db"))
    monkeypatch.setattr(branches, "AGENT_DB", str(tmp_path / "none2.db"))
    assert branches.ingest()["added"].get("ambient", 0) >= 1
    got = branches.branch("קיוסק")
    assert got["kind"] == "נושא" and "42 שקלים" in str(got["latest"]) and got["latest"][0]["source"] == "הקלטת סביבה"


def test_a_private_group_builds_its_own_context(tmp_path):
    import sqlite3
    import group_context as gc
    msgdb = tmp_path / "m.db"
    c = sqlite3.connect(msgdb)
    c.execute("CREATE TABLE messages (id TEXT, chat_jid TEXT, timestamp TEXT, is_from_me INTEGER, sender TEXT, content TEXT)")
    c.executemany("INSERT INTO messages VALUES (?,?,?,?,?,?)", [
        ("1", "g@g.us", "2026-11-29 08:00:00", 0, "972500000000", "לקחתי שוקו ב-7 שקל וביקשתי לא לשכוח את המחברת"),
        ("2", "other@g.us", "2026-11-29 08:01:00", 0, "972500000001", "הסיסמה שלי היא 123456 ושקל אחד אצלי"),
        ("3", "g@g.us", "2026-11-29 08:02:00", 1, "me", "_סיימתי_")])
    c.commit()
    c.close()
    home = tmp_path / "home"
    out = gc.block(str(msgdb), "g@g.us", str(home), "ריף", "מה לקחתי שוקו")
    assert "שוקו" in out and "123456" not in out, "only this group's own conversation"
    assert (home / "context.db").exists()
    (home / "memory.md").write_text("# זיכרון\n- אוהבת שוקו", encoding="utf-8")
    assert "אוהבת שוקו" in gc.block(str(msgdb), "g@g.us", str(home), "ריף", "היי")


def test_ambiguous_name_is_not_guessed(tmp_path):
    k = ledger(tmp_path)
    k.run(["price", "set", "שוקו קטן", "5"])
    k.run(["price", "set", "שוקו גדול", "8"])
    try:
        k.run(["buy", "שוקו"])
        assert False, "must refuse"
    except SystemExit as e:
        assert "שוקו קטן" in str(e.code)


def test_private_group_reaches_only_its_own_guest_folder(monkeypatch):
    monkeypatch.setitem(bd.CTX, "private", True)
    monkeypatch.setitem(bd.CTX, "slug", "rif")
    assert not bd.private_refusal("read_file", {"path": "C:/ClaudeGuests/rif/memory.md"})
    assert bd.private_refusal("read_file", {"path": "C:/ClaudeGuests/rita/memory.md"})
    assert bd.private_refusal("read_file", {"path": "C:/ClaudeGuests/rif/kiosk.db"}), "the raw database is only for the code"
    assert not bd.private_refusal("tools/kiosk_ledger.py status", {})
    monkeypatch.setitem(bd.CTX, "slug", "rita")
    assert bd.private_refusal("read_file", {"path": "C:/ClaudeGuests/rif/memory.md"})
