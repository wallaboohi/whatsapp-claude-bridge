"""Owner 24.11: every text of the bridge is editable in the automation editor. The catalog is read from the code; a changed text
is found in the outgoing message (its {variables} match what the code put there) and replaced once; nothing else is touched."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import owner_texts  # noqa: E402

CODE = '''
T = {"back": "✅ החיבור לווצאפ חזר אחרי כ-{mins} דקות.", "prompt": "ענה בשפה של הבעלים, קצר ולעניין תמיד"}


def notify_down(mins, who):
    """מסמך עם עברית שלא יוצא לשום מקום בכלל."""
    log("נכשל משהו בשליחה לבעלים עכשיו", mins)
    if "סיכום הסשן הקודם" in who:
        pass
    reply(f"🔴 הגשר מנותק כבר {mins} דקות\\nבדוק את {who} בהקדם")
    return "📝 סיכום הסשן הקודם נשמר בהצלחה"
'''


def _cat(tmp_path):
    f = tmp_path / "agent.py"
    f.write_text(CODE, encoding="utf-8")
    return {r["text"]: r for r in owner_texts.catalog(str(f))}


def test_catalog_reads_the_texts_that_reach_whatsapp(tmp_path):
    c = _cat(tmp_path)
    assert "✅ החיבור לווצאפ חזר אחרי כ-{mins} דקות." in c
    assert c["🔴 הגשר מנותק כבר {mins} דקות\nבדוק את {who} בהקדם"]["cat"] == "alerts"
    assert not any("ענה בשפה" in t or "נכשל משהו" in t or "מסמך עם" in t for t in c)  # prompt, log line, docstring
    assert c["📝 סיכום הסשן הקודם נשמר בהצלחה"]["locked"] == "סיכום הסשן הקודם"  # the bridge looks for these words


def _rules(tmp_path, monkeypatch, changes):
    f = tmp_path / "owner_texts.json"
    f.write_text(json.dumps({"texts": {str(i): {"default": d, "text": t} for i, (d, t) in enumerate(changes)}}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(owner_texts, "FILE", str(f))
    owner_texts._rules["mt"] = None


def test_a_changed_text_is_replaced_with_its_variables(tmp_path, monkeypatch):
    _rules(tmp_path, monkeypatch, [("✅ החיבור לווצאפ חזר אחרי כ-{mins} דקות.", "✅ ווצאפ חזר ({mins} דק׳) — הכל תקין"),
                                   ("🔴 הגשר מנותק כבר {mins} דקות\nבדוק את {who} בהקדם", "🔴 מנותק {mins} דק׳\nלבדוק: {who}")])
    out = owner_texts.apply("🤖 ✅ החיבור לווצאפ חזר אחרי כ-12 דקות.")
    assert out == "🤖 ✅ ווצאפ חזר (12 דק׳) — הכל תקין"
    assert owner_texts.apply(out) == out  # applied again (a status message edited again): no change
    rtl = owner_texts.apply("🤖 🔴 הגשר מנותק כבר 7 דקות\n‏בדוק את הנייח בהקדם")  # the right-to-left mark of line 2
    assert rtl == "🤖 🔴 מנותק 7 דק׳\n‏לבדוק: הנייח"


def test_unchanged_or_missing_file_changes_nothing(tmp_path, monkeypatch):
    _rules(tmp_path, monkeypatch, [("✅ החיבור לווצאפ חזר אחרי כ-{mins} דקות.", "✅ החיבור לווצאפ חזר אחרי כ-{mins} דקות.")])
    assert owner_texts.apply("✅ החיבור לווצאפ חזר אחרי כ-3 דקות.") == "✅ החיבור לווצאפ חזר אחרי כ-3 דקות."
    monkeypatch.setattr(owner_texts, "FILE", str(tmp_path / "none.json"))
    assert owner_texts.apply("שלום לכולם") == "שלום לכולם"


def test_suffix_added_by_the_owner_is_not_doubled(tmp_path, monkeypatch):
    _rules(tmp_path, monkeypatch, [("⏳ עובד על זה, זה לוקח קצת יותר זמן…", "⏳ עובד על זה, זה לוקח קצת יותר זמן… (אפשר לשלוח עוד הודעות)")])
    once = owner_texts.apply("⏳ עובד על זה, זה לוקח קצת יותר זמן…")
    assert once.endswith("(אפשר לשלוח עוד הודעות)") and owner_texts.apply(once) == once
