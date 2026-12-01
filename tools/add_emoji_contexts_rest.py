"""Owner 23.11.2026 12:25: Hebrew context for ALL remaining icons (skin tones, flags, ZWJ sequences, the rest),
same state as the 243 done before. Adds only; never replaces an existing entry's words.
Derived: skin tone = base icon's context + tone words; flag = country name + flag words; ZWJ = components' context + role words.
The 'rest' (1094 base icons) come from hand-written files <<YB_HOME_FWD>>/emoji_ctx_out_N.json (N=0..2) when present.
    uv run --no-project python -X utf8 tools/add_emoji_contexts_rest.py [dir_with_ctx_out_files]"""
import json, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "agent"))
import emoji_icons as ei  # he_only: Hebrew only (owner 23.11 13:07)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "agent", "emoji_contexts_extra.json")
LEG = os.path.join(ROOT, "agent", "emoji_legend.json")
SRC = sys.argv[1] if len(sys.argv) > 1 else "<<YB_HOME_FWD>>"
n = lambda s: s.replace("\ufe0f", "")
TONES = {"\U0001F3FB": "גוון עור בהיר", "\U0001F3FC": "גוון עור בינוני-בהיר", "\U0001F3FD": "גוון עור בינוני",
         "\U0001F3FE": "גוון עור בינוני-כהה", "\U0001F3FF": "גוון עור כהה"}
SK = re.compile("[\U0001F3FB-\U0001F3FF]")
isflag = lambda e: all(0x1F1E6 <= ord(c) <= 0x1F1FF for c in e) or e.startswith("\U0001F3F4")
cur = json.load(open(P, encoding="utf-8"))
leg = json.load(open(LEG, encoding="utf-8"))
byn = {n(k): v for k, v in leg.items()}
ctx = {n(k): v for k, v in cur.items() if k != "_comment"}
def ctxwords(e):
    return list(ctx.get(n(e), [])) or list(byn.get(n(e), []))[:4]
def add(e, words):
    key = next((k for k in cur if n(k) == n(e)), e)
    old = cur.setdefault(key, [])
    for w in ei.he_only(words):
        if w and w not in old:
            old.append(w)
# 1) hand-written rest
hand = 0
for i in range(3):
    f = os.path.join(SRC, f"emoji_ctx_out_{i}.json")
    if os.path.exists(f):
        for e, s in json.load(open(f, encoding="utf-8")).items():
            add(e, [w.strip() for w in s.split(";")]); hand += 1
ctx = {n(k): v for k, v in cur.items() if k != "_comment"}
# 2) derived (after the base icons have their contexts)
cnt = {"skin": 0, "flag": 0, "zwj": 0}
for e in leg:
    if n(e) in ctx and not (SK.search(e) or isflag(e) or "\u200d" in e):
        continue
    if SK.search(e):
        tone = [TONES[c] for c in e if c in TONES]
        base = SK.sub("", e)
        add(e, ctxwords(base)[:6] + tone + ["גוון עור", "מגוון"]); cnt["skin"] += 1
    elif isflag(e):
        name = [w for w in byn.get(e, byn.get(n(e), [])) if not re.search("[A-Za-z]", w)][:2]
        add(e, name + ["דגל", "מדינה", "נסיעה", "ייצוג", "לאום"]); cnt["flag"] += 1
    elif "\u200d" in e:
        parts = [p for p in e.split("\u200d") if p]
        w = []
        for p in parts:
            w += ctxwords(p)[:3]
        add(e, w + ["דמות", "תפקיד", "אדם", "מקצוע"]); cnt["zwj"] += 1
cur = {k: (ei.he_only(v) if isinstance(v, list) else v) for k, v in cur.items()}  # translate/drop any Latin word already stored
json.dump(cur, open(P, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
left = [e for e in leg if n(e) not in {n(k) for k in cur if k != "_comment"}]
print("hand", hand, cnt, "icons still without extra context:", len(left), left[:20])
