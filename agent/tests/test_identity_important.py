"""tools/identity.py — the important people (owner 28.11: one list for every alert of the bridge, joined with the identities)."""
import importlib.util
import os

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load(tmp_path):
    spec = importlib.util.spec_from_file_location("identity_t", os.path.join(HERE, "tools", "identity.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.IMPORTANT_FILE = str(tmp_path / "imp.json")
    m.GCONTACTS = str(tmp_path / "g.json")
    m.PHONE_DB = str(tmp_path / "none.db")
    return m


NAMES = {"972555506765": "אבא שלי", "972544376380": "אמא"}


def test_old_list_new_list_and_google_contacts_are_one_list(tmp_path):
    m = load(tmp_path)
    (tmp_path / "g.json").write_text('[{"account": "work", "name": "אבא שלי", "emails": ["dad@x.com"], "phones": ["0555506765"]}]',
                                     encoding="utf-8")
    m.important_add({"name": "דביר ארליכמן", "emails": ["Dvir@4-mine.com"], "why": "עבודה"})
    people = m.important({"push_important": ["972555506765", "972544376380"]}, NAMES)
    assert [p["name"] for p in people] == ["דביר ארליכמן", "אבא שלי", "אמא"]
    dad = m.is_important("dad@x.com", people)
    assert dad and dad["name"] == "אבא שלי", "an email from Google contacts joins the person by phone"
    assert m.is_important("dvir@4-mine.com", people)["name"] == "דביר ארליכמן", "emails match case-insensitively"
    assert m.is_important("0544376380", people)["name"] == "אמא" and m.is_important("972544376380@s.whatsapp.net", people)
    assert m.is_important("x@y.com", people) is None and m.is_important("", people) is None
    assert m.who_email("dad@x.com", people) == "אבא שלי"


def test_removing_hides_an_entry_of_the_older_list_too(tmp_path):
    m = load(tmp_path)
    cfg = {"push_important": ["972555506765", "972544376380"]}
    m.important_remove("972544376380")
    assert [p["name"] for p in m.important(cfg, NAMES)] == ["אבא שלי"]
    m.important_add({"phones": ["972544376380"], "name": "אמא"})
    m.important_remove("אמא")
    assert [p["name"] for p in m.important(cfg, NAMES)] == ["אבא שלי"]
