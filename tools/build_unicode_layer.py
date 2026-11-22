"""Owner 22.11.2026 12:16: the official Unicode layer for the icon legend. Reads agent/unicode_data/ (emoji-test.txt = official
name + group + subgroup of every emoji WhatsApp shows; CLDR en/he annotations) and writes agent/emoji_unicode.json:
  emoji -> {"name": official English name, "group", "subgroup", "he_group", "en": [English keywords], "he": [Hebrew keywords]}
build_emoji_legend.py appends name / English keywords / Hebrew subgroup to every icon's legend words (after the hand contexts,
so they only add reach, never override).  Refresh: download the files again from unicode.org / unicode-org/cldr-json, then run
    uv run --no-project python -X utf8 tools/build_unicode_layer.py"""
import json, os, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "agent", "unicode_data")
SUB_HE = {
 "face-smiling": "פרצוף מחייך", "face-affection": "פרצוף אוהב", "face-tongue": "פרצוף עם לשון", "face-hand": "פרצוף עם יד",
 "face-neutral-skeptical": "פרצוף ספקני", "face-sleepy": "פרצוף עייף", "face-unwell": "פרצוף חולה", "face-hat": "פרצוף עם כובע",
 "face-glasses": "פרצוף עם משקפיים", "face-concerned": "פרצוף מודאג", "face-negative": "פרצוף כועס", "face-costume": "תחפושת",
 "cat-face": "חתול", "monkey-face": "קוף", "heart": "לב", "emotion": "רגש", "hand-fingers-open": "יד פתוחה",
 "hand-fingers-partial": "יד", "hand-single-finger": "אצבע מצביעה", "hand-fingers-closed": "אגרוף", "hands": "ידיים",
 "hand-prop": "יד", "body-parts": "איבר גוף", "person": "אדם", "person-gesture": "אדם בתנועה", "person-role": "תפקיד מקצוע",
 "person-fantasy": "דמות פנטזיה", "person-activity": "אדם בפעילות", "person-sport": "ספורטאי", "person-resting": "אדם נח",
 "family": "משפחה", "person-symbol": "סמל אדם", "skin-tone": "גוון עור", "hair-style": "תסרוקת", "animal-mammal": "יונק",
 "animal-bird": "ציפור", "animal-amphibian": "דו חי", "animal-reptile": "זוחל", "animal-marine": "חיה ימית",
 "animal-bug": "חרק", "plant-flower": "פרח", "plant-other": "צמח", "food-fruit": "פרי", "food-vegetable": "ירק",
 "food-prepared": "אוכל מוכן", "food-asian": "אוכל אסייתי", "food-sweet": "מתוק קינוח", "drink": "משקה", "dishware": "כלי אוכל",
 "place-map": "מפה", "place-geographic": "נוף טבע", "place-building": "בניין", "place-religious": "מקום דתי",
 "place-other": "מקום", "transport-ground": "רכב תחבורה יבשתית", "transport-water": "כלי שיט", "transport-air": "כלי טיס",
 "hotel": "מלון", "time": "זמן", "sky & weather": "מזג אוויר שמיים", "event": "אירוע חג", "award-medal": "פרס מדליה",
 "sport": "ספורט", "game": "משחק", "arts & crafts": "אמנות יצירה", "clothing": "בגד ביגוד", "sound": "קול", "music": "מוזיקה",
 "musical-instrument": "כלי נגינה", "phone": "טלפון", "computer": "מחשב", "light & video": "תאורה וידאו", "book-paper": "ספר נייר",
 "money": "כסף", "mail": "דואר", "writing": "כתיבה", "office": "משרד", "lock": "מנעול", "tool": "כלי עבודה", "science": "מדע",
 "medical": "רפואה", "household": "משק בית", "other-object": "חפץ", "transport-sign": "שלט תחבורה", "warning": "אזהרה",
 "arrow": "חץ", "religion": "דת", "zodiac": "מזל", "av-symbol": "סמל שמע וידאו", "gender": "מגדר", "math": "מתמטיקה",
 "punctuation": "סימן פיסוק", "currency": "מטבע", "other-symbol": "סמל", "keycap": "מקש", "alphanum": "אות ומספר",
 "geometric": "צורה גאומטרית", "flag": "דגל", "country-flag": "דגל מדינה", "subdivision-flag": "דגל אזור",
}
def strip(e): return e.replace("\ufe0f", "")
def ann(name):
    out = {}
    for f in (name + ".json", name + "_der.json"):
        p = os.path.join(D, f)
        if os.path.exists(p):
            j = json.load(open(p, encoding="utf-8"))
            for k in j:
                if isinstance(j[k], dict) and "annotations" in j[k]:
                    for emo, v in j[k]["annotations"].items():
                        out.setdefault(strip(emo), v)
    return out
en, he = ann("en"), ann("he")
res = {}; group = sub = ""
for line in open(os.path.join(D, "emoji-test.txt"), encoding="utf-8"):
    if line.startswith("# group:"): group = line.split(":", 1)[1].strip(); continue
    if line.startswith("# subgroup:"): sub = line.split(":", 1)[1].strip(); continue
    m = re.match(r"^([0-9A-F ]+?)\s*;\s*fully-qualified\s*#\s*(\S+)\s+E[\d.]+\s+(.*)$", line)
    if not m or "skin tone" in m.group(3): continue
    emo = "".join(chr(int(c, 16)) for c in m.group(1).split())
    a, h = en.get(strip(emo), {}), he.get(strip(emo), {})
    res[emo] = {"name": m.group(3).strip(), "group": group, "subgroup": sub, "he_group": SUB_HE.get(sub, ""),
                "en": [w for w in a.get("default", []) if w], "he": (h.get("tts", []) + h.get("default", []))}
json.dump(res, open(os.path.join(ROOT, "agent", "emoji_unicode.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print(len(res), "emoji;", sum(1 for v in res.values() if v["he"]), "with Hebrew;", sum(1 for v in res.values() if not v["he_group"]), "without Hebrew group")
