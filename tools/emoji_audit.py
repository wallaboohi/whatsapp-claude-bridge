"""Audit of the icon engine on real messages (owner 25.11): every (word -> icon) pick, with the layer it came from.
Usage: uv run --no-project python -I -X utf8 tools/emoji_audit.py [N messages] [layer]"""
import os, re, sqlite3, sys, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "agent"))
import emoji_icons as E

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "whatsapp-bridge", "store", "messages.db")


def corpus(n=4000):
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = db.execute("SELECT content FROM messages WHERE is_from_me=1 AND content IS NOT NULL ORDER BY timestamp DESC LIMIT ?", (n * 3,)).fetchall()
    out = [r[0] for r in rows if re.search("[א-ת]", r[0]) and 12 <= len(r[0]) <= 600 and not any(ord(c) > 0x1F000 for c in r[0])]
    return out[:n]


def picks(text):
    toks, pk, used, budget, bold = E.plan(text)
    for k, e in pk.items():
        core = toks[k][2]
        hit = E._special(core, "") or E.lookup(core)
        layer = hit[1] if hit else "phrase"
        yield core, e, layer, " ".join(t[2] for t in toks[max(0, k - 4):k + 3])


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    want = sys.argv[2] if len(sys.argv) > 2 else None
    c = collections.Counter()
    seen = collections.Counter()
    for t in corpus(n):
        for core, e, layer, ctx in picks(t):
            c[layer] += 1
            if want and layer == want:
                seen[(core, e)] += 1
    print(dict(c))
    for (w, e), k in seen.most_common(120):
        print(k, w, e)
