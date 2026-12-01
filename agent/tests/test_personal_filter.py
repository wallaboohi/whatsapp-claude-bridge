"""Owner 1.12.2026: personal values (home path, phone) live in the personal layer; git swaps them at the door (tools/personal_filter.py)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
import personal_filter as f  # noqa: E402

BS = chr(92)
# 2.12: made-up values on purpose. With the real ones, git's own clean filter rewrote this file to tokens on commit, GitHub got
# HOME == "<<YB_HOME_FWD>>" and the test failed there (no smudge on its checkout) while passing on the owner's PC.
HOME = "C:/Users/testuser"
PHONE = "972500000123"
V = [("<<YB_HOME_BS2>>", HOME.replace("/", BS * 2)), ("<<YB_HOME_BS1>>", HOME.replace("/", BS)), ("<<YB_HOME_FWD>>", HOME),
     ("<<YB_OWNER_PHONE>>", PHONE)]


def test_clean_replaces_every_form_and_smudge_restores_it_exactly():
    src = "\n".join([f'p1 = "{HOME}/tools/x.py"', f'p2 = "{HOME.replace("/", BS * 2)}{BS * 2}a"', f'p3 = r"{HOME.replace("/", BS)}{BS}b"',
                     f'phone = "{PHONE}"']).encode()
    clean = f.convert(src, "clean", V)
    assert b"testuser" not in clean and PHONE.encode() not in clean
    for tok in (b"<<YB_HOME_FWD>>", b"<<YB_HOME_BS2>>", b"<<YB_HOME_BS1>>", b"<<YB_OWNER_PHONE>>"):
        assert tok in clean
    assert f.convert(clean, "smudge", V) == src, "the working copy is restored byte for byte"


def test_idempotent_and_binary_untouched():
    src = f"x = '{HOME}/a'".encode()
    once = f.convert(src, "clean", V)
    assert f.convert(once, "clean", V) == once
    binary = b"\x89PNG\x00" + HOME.encode()
    assert f.convert(binary, "clean", V) == binary and f.convert(binary, "smudge", V) == binary


def test_unknown_value_leaves_the_token():
    only_home = [v for v in V if v[0] != "<<YB_OWNER_PHONE>>"]
    assert f.convert(b"phone = '<<YB_OWNER_PHONE>>'", "smudge", only_home) == b"phone = '<<YB_OWNER_PHONE>>'"


def test_values_come_from_the_personal_layer_not_from_code(tmp_path, monkeypatch):
    p = tmp_path / "personal.json"
    p.write_text('{"home": "D:/Users/other", "owner_phone": "972500000000"}', encoding="utf-8")
    monkeypatch.setattr(f, "LAYER", str(p))
    monkeypatch.setattr(f, "LOCAL", str(tmp_path / "none.json"))
    d = dict(f.values())
    assert d["<<YB_HOME_FWD>>"] == "D:/Users/other" and d["<<YB_OWNER_PHONE>>"] == "972500000000"
    src = open(os.path.join(os.path.dirname(__file__), "..", "..", "tools", "personal_filter.py"), encoding="utf-8").read()
    assert "walla" not in src and "9725" not in src, "the filter itself holds no personal value"
