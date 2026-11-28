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


def _legend(m, tmp_path, people):
    import json as _j
    m.ALIASES = str(tmp_path / "aliases.json")
    m.LEARNED = str(tmp_path / "learned.json")
    (tmp_path / "aliases.json").write_text(_j.dumps({"people": people}, ensure_ascii=False), encoding="utf-8")


RIF = {"name": "ריף ילדה שלי", "aliases": ["ריף ילדה שלי", "Reef 🔥"], "phones": ["972503036056"], "lids": [], "emails": []}


def test_the_owners_words_teach_every_nickname_of_one_person(tmp_path):
    """Owner 28.11: "ריף בוחבוט / ריף ילדה שלי / ריפוש / בקטוס / חיים של אבא" (he wrote backslashes) -> all of them are Rif."""
    m = load(tmp_path)
    _legend(m, tmp_path, [RIF, {"name": "נדב גנן של ריף", "aliases": ["נדב גנן של ריף"], "phones": ["972546399458"], "lids": [], "emails": []}])
    r = m.learn_text("ריף בוחבוט\\ ריף ילדה שלי \\ ריפוש \\ בקטוס \\ חיים של אבא")
    assert r == [{"added": 4, "person": "ריף ילדה שלי", "ambiguous": False}]
    entry = m.learned()[0]
    assert entry["phones"] == ["972503036056"] and set(entry["aliases"]) == {"ריף בוחבוט", "ריפוש", "בקטוס", "חיים של אבא"}
    assert m.learn_text("מחר/היום נראה") == [], "a slash between ordinary words teaches nothing"
    assert m.learn_text("הכינוי של ריף ילדה שלי הוא נסיכה")[0]["added"] == 1


def test_who_is_finds_by_any_alias_and_mobile_for_uses_the_legend(tmp_path, monkeypatch):
    m = load(tmp_path)
    rif = dict(RIF, aliases=RIF["aliases"] + ["בקטוס", "ריפוש"])
    _legend(m, tmp_path, [rif])
    assert m.who_is("בקטוס")[0]["phones"] == ["972503036056"]
    assert m.who_is("0503036056")[0]["name"] == "ריף ילדה שלי"
    monkeypatch.setattr(m, "SEG_DB", str(tmp_path / "none.db"))
    monkeypatch.setattr(m, "AGENT_DB", str(tmp_path / "none2.db"))
    assert m.mobile_for("בקטוס") == "972503036056", "a send by nickname reaches the right mobile"


def test_a_person_confirmed_by_one_source_is_flagged_and_a_removed_alias_stays_out(tmp_path):
    """Owner 28.11: "אם אין לפחות 2-3 התאמות, הגשר מעיר: זיהוי לוקה בחסר" + removing a wrong nickname."""
    m = load(tmp_path)
    weak = {"name": "מוטי", "aliases": ["מוטי"], "phones": ["972521111111"], "lids": [], "emails": [], "confirmations": 1,
            "confirmed_by": ["ווצאפ"], "weak": True}
    strong = dict(RIF, aliases=RIF["aliases"] + ["ריפוש"], confirmations=6, confirmed_by=["טלפון", "ווצאפ", "חשובים"], weak=False)
    _legend(m, tmp_path, [weak, strong])
    assert "זיהוי חלקי" in m.identity_warning(weak) and m.identity_warning(strong) == ""
    r = m.alias_remove("ריפוש", "ריף ילדה שלי")
    assert r["removed"] == 1 and "ריפוש" not in m.who_is("ריף ילדה שלי")[0]["aliases"]
    assert ("ריפוש", "ריף ילדה שלי") in m.removed_aliases(), "kept, so a rebuild never brings it back"


def test_context_learning_takes_names_not_ordinary_words(tmp_path):
    """Live 28.11: "תודה על ההסבר" taught "על ההסבר", "זה אומרת שיש" taught "אומרת שיש" — only names now."""
    import importlib.util as iu
    import sys as _s
    _s.path.insert(0, os.path.join(HERE, "tools"))
    spec = iu.spec_from_file_location("identity_learn_t", os.path.join(HERE, "tools", "identity_learn.py"))
    L = iu.module_from_spec(spec)
    spec.loader.exec_module(L)
    assert L.candidates_of("היי ריפוש, מה קורה", True) == ["ריפוש"]
    assert L.candidates_of("תודה על ההסבר", True) == [] and L.candidates_of("זה אומרת שיש", False) == []
    assert L.candidates_of("מאיר היקר, מה שלומך", True) == ["מאיר"] and L.candidates_of("בוקר טוב אחי", True) == []
    lex = {"ריף", "מאיר", "אופק"}
    assert L.name_like("ריפוש", {"aliases": ["ריף ילדה שלי"]}, lex), "a pet form of the person's own name"
    assert not L.name_like("מגניב", {"aliases": ["יותם"]}, lex) and not L.name_like("עם", {"aliases": ["ריף"]}, lex)
