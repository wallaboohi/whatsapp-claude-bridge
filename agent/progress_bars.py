"""Owner 22.11.2026: progress / loading bar catalog (agent/progress_bars.json, built by tools/build_progress_bars.py).
render(style, pct, width) draws a bar; by_context(text) picks the bar styles whose contexts match the words of `text`."""
import json, os, re
_P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "progress_bars.json")


def _load():
    try:
        with open(_P, encoding="utf-8") as f:
            return {b["id"]: b for b in json.load(f)["bars"]}
    except (OSError, ValueError, KeyError):
        return {}


def _symbols(s):
    """Split a string into display symbols (a variation selector / keycap mark stays with its symbol)."""
    out = []
    for ch in s:
        if out and ch in "️⃣":
            out[-1] += ch
        else:
            out.append(ch)
    return out


def render(style, pct, width=10):
    b = _load().get(style) or _load().get("blocks")
    if not b:
        return ""
    pct = max(0.0, min(100.0, float(pct)))
    if b["kind"] == "steps":
        sy = _symbols(b["steps"])
        return sy[min(len(sy) - 1, int(pct / 100 * len(sy)))]
    n = int(round(pct / 100 * width))
    if b["kind"] == "ascii":
        head = ">" if 0 < n < width else ""
        return "[" + b["fill"] * max(0, n - len(head)) + head + b["empty"] * (width - n) + "]"
    if b["kind"] == "bracket":
        return "[" + b["fill"] * n + b["empty"] * (width - n) + "]"
    if b["kind"] == "race":
        track = [b["empty"]] * width
        track[min(width - 1, n)] = b["fill"]
        return "".join(track) + "\U0001F3C1"
    return b["fill"] * n + b["empty"] * (width - n)


def by_context(text, n=3):
    """Bar ids whose context words appear in `text` (a Hebrew prefix like ב/ל/ה before the word is tolerated)."""
    words = {w for w in re.split(r"[\s,.:;/·()]+", text or "") if w}
    words |= {w[1:] for w in words if len(w) > 3 and w[0] in "בהלמוכש"}
    scored = []
    for b in _load().values():
        s = sum(1 for c in b["contexts"] for w in c.split() if w in words)
        if s:
            scored.append((s, b["id"]))
    scored.sort(key=lambda t: -t[0])
    return [i for _, i in scored[:n]]
