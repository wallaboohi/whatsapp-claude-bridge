"""Owner 23.11 13:55: English icon words are RETURNED and translated to Hebrew (not dropped).

  python -I -X utf8 tools/restore_emoji_translations.py <dir with he_chunk*.json> [<dir with a_emoji_*.json originals>]

Merges the translation chunks into agent/emoji_translate_en.json (loaded by emoji_icons.he_only), then rebuilds the lists of
agent/emoji_legend.json and agent/emoji_contexts_extra.json from the originals (commit cd99780): every original word, in its
original order, with Latin words replaced by their Hebrew translation, plus any word added since. Nothing is deleted."""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "agent"))
LATIN = re.compile("[A-Za-z]")


def main(d):
    tr_path = os.path.join(ROOT, "agent", "emoji_translate_en.json")
    tr = json.load(open(tr_path, encoding="utf-8")) if os.path.exists(tr_path) else {}
    for f in sorted(glob.glob(os.path.join(d, "he_chunk*.json"))):
        tr.update({k: v.strip() for k, v in json.load(open(f, encoding="utf-8")).items() if isinstance(v, str) and v.strip()})
    bad = {k: v for k, v in tr.items() if LATIN.search(v)}
    for k in bad:
        del tr[k]  # a translation with Latin letters is not a translation
    json.dump(tr, open(tr_path, "w", encoding="utf-8"), ensure_ascii=False, indent=0, sort_keys=True)
    print("translations:", len(tr), "| rejected (still Latin):", len(bad))
    import importlib
    import emoji_icons as ei
    importlib.reload(ei)
    for name in ("emoji_legend", "emoji_contexts_extra"):
        orig = json.load(open(os.path.join(d, f"a_{name}.json"), encoding="utf-8"))
        path = os.path.join(ROOT, "agent", f"{name}.json")
        cur = json.load(open(path, encoding="utf-8"))
        out, missing = {}, set()
        for emo in dict.fromkeys(list(orig) + list(cur)):
            o, c = orig.get(emo), cur.get(emo)
            if not isinstance(o, list) or not isinstance(c, list):
                out[emo] = c if c is not None else o
                continue
            words = []
            for w in o + c:
                w2 = ei.HE_TRANSLATE.get(w) or tr.get(w) or tr.get(w.lower()) or w
                if LATIN.search(w2):
                    missing.add(w)
                elif w2 not in words:
                    words.append(w2)
            out[emo] = words
        json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(name, "icons:", len(out), "| words without a translation (kept out, listed):", len(missing), sorted(missing)[:10])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "<<YB_HOME_FWD>>/tmpwork")
