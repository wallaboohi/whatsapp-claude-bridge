"""The bridge's own translation tool, English -> Hebrew (owner 22.11, ACTION-PLAN 2.3): a bridge tool, not an AI's job.

The chain, first that answers:
  1. a translation model on this computer (quickmt-en-he, CTranslate2 int8 on the CPU; no internet, no provider, no quota)
     — config "translate_model_dir", default Y:/YB-bridge-models/quickmt-en-he
  2. MyMemory, a free translation service (10,000 characters a day per address, no sign-up)
  3. a ready provider of the bridge through its own direct path (never Claude Code) — the caller passes it in
Code, links, numbers and names stay as they are as far as the engines keep them. Returns (text, engine) or ("", "").
"""
import json
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_DIR = "Y:/YB-bridge-models/quickmt-en-he"
_local, _local_lock, _local_failed = {}, threading.Lock(), {"why": ""}
_cache = {}
_SENT = re.compile(r"(?<=[.!?])\s+|\n+")
_KEEP = re.compile(r"(`[^`]*`|https?://\S+|\S+@\S+\.\S+)")


def _model(model_dir):
    """The local model, loaded once (int8 on the CPU: ~0.1-0.4 GB of memory)."""
    with _local_lock:
        if model_dir in _local:
            return _local[model_dir]
        import ctranslate2
        import sentencepiece as spm
        tr = ctranslate2.Translator(model_dir, device="cpu", compute_type="int8", inter_threads=1, intra_threads=2)
        src = spm.SentencePieceProcessor(model_file=os.path.join(model_dir, "src.spm.model"))
        tgt = spm.SentencePieceProcessor(model_file=os.path.join(model_dir, "tgt.spm.model"))
        _local[model_dir] = (tr, src, tgt)
        return _local[model_dir]


def _split(text):
    """Translatable pieces and the parts kept as they are (code, links, e-mail)."""
    out = []
    for part in _KEEP.split(text):
        if not part:
            continue
        out.append((part, bool(_KEEP.fullmatch(part))))
    return out


def local(text, model_dir=None):
    model_dir = model_dir or DEFAULT_DIR
    if not os.path.exists(os.path.join(model_dir, "model.bin")):
        _local_failed["why"] = "אין מודל תרגום במחשב: " + model_dir
        return ""
    tr, src, tgt = _model(model_dir)
    # code / links / e-mail are kept out of the translation: each becomes a placeholder inside its sentence (a lone word left
    # around a link was translated alone and repeated — "ראה ראה ראה") and comes back after it
    kept = []

    def hold(m):
        kept.append(m.group(0))
        return f" X{len(kept)}X "
    masked = _KEEP.sub(hold, text)
    lines = []
    for line in masked.split("\n"):
        sents = [s for s in _SENT.split(line) if s.strip()]
        if not sents:
            lines.append(line)
            continue
        res = tr.translate_batch([src.encode(s.strip(), out_type=str) for s in sents], beam_size=2, max_decoding_length=256)
        lines.append(" ".join(tgt.decode(r.hypotheses[0]) for r in res))
    out = "\n".join(lines)
    missing = []
    for i, k in enumerate(kept, 1):
        if f"X{i}X" in out:
            out = out.replace(f"X{i}X", k, 1)
        else:
            missing.append(k)
    if missing:  # the model dropped a placeholder: the kept text goes at the end, never lost
        out += " " + " ".join(missing)
    return re.sub(r"[ \t]{2,}", " ", out).strip()


def mymemory_key():
    """The owner's MyMemory key (secrets/mymemory.key, owner 22.11): a larger daily quota than the anonymous one."""
    try:
        return open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "secrets", "mymemory.key"),
                    encoding="utf-8").read().strip()
    except OSError:
        return ""


_mm_blocked_until = 0.0  # 26.11: MyMemory answered 429 every hour; after a 429 it is skipped for an hour instead of asked again


def mymemory(text, email=""):
    """MyMemory: 500 characters a request, so longer text goes in sentence chunks."""
    global _mm_blocked_until
    import time
    if time.time() < _mm_blocked_until:
        raise RuntimeError("MyMemory: paused after 429 (quota), the next engine translates")
    chunks, cur = [], ""
    for s in _SENT.split(text):
        if len(cur) + len(s) + 1 > 480 and cur:
            chunks.append(cur)
            cur = ""
        cur = (cur + " " + s).strip()
    if cur:
        chunks.append(cur)
    out = []
    for c in chunks[:40]:
        q = {"q": c, "langpair": "en|he"}
        if email:
            q["de"] = email
        key = mymemory_key()
        if key:
            q["key"] = key
        try:
            d = json.loads(urllib.request.urlopen("https://api.mymemory.translated.net/get?" + urllib.parse.urlencode(q), timeout=15).read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                _mm_blocked_until = time.time() + 3600
            raise
        t = ((d.get("responseData") or {}).get("translatedText") or "").strip()
        if not t or d.get("responseStatus") not in (200, "200") or "MYMEMORY WARNING" in t.upper():
            raise RuntimeError(f"MyMemory: {d.get('responseDetails') or d.get('responseStatus')}")
        out.append(t)
    return " ".join(out)


def problems(src, out):
    """Owner 22.11: a translation the bridge itself finds wrong (software, no AI) — [] when it looks fine."""
    found = []
    words = re.findall(r"\w+", out)
    if any(words[i] == words[i + 1] == words[i + 2] for i in range(len(words) - 2)):
        found.append("מילה חוזרת")
    bare = _KEEP.sub("", out)
    letters = [c for c in bare if c.isalpha()]
    latin = sum(1 for c in letters if c.isascii())
    if letters and latin / len(letters) > 0.3:
        found.append("נשארה אנגלית")
    ratio = len(out) / max(1, len(src))
    if ratio < 0.35 or ratio > 2.5:
        found.append("אורך לא סביר")
    return found


def to_hebrew(text, model_dir=None, provider=None, email="", log=None):
    """(Hebrew, engine). Owner 22.11: the remote translation server first (fastest and smartest), then a provider of the bridge's
    direct path, then the model on this computer. Every translation is checked by the bridge itself (problems()); when one looks
    wrong, the next engine translates too and the better of the two is kept. ("", "") when none answered."""
    text = (text or "").strip()
    if not text:
        return "", ""
    if text in _cache:
        return _cache[text]
    best = None  # (number of problems, text, engine)
    for name, fn in (("ספק", lambda: provider(text) if provider else ""), ("MyMemory", lambda: mymemory(text, email)),
                     ("מודל במחשב", lambda: local(text, model_dir))):  # owner 27.11: a strong model first, the simple engines only as fallback
        try:
            out = (fn() or "").strip()
        except Exception as e:  # the next engine
            if log:
                log("translate", name, "failed:", str(e)[:160])
            continue
        if not out or _hebrew_share(out) < 0.35:
            continue
        bad = problems(text, out)
        if best is None or len(bad) < best[0]:
            best = (len(bad), out, name)
        if not bad:
            break
        if log:
            log("translate", name, "looks wrong:", ", ".join(bad), "— trying the next engine too")
    if not best:
        return "", ""
    if len(_cache) > 500:
        _cache.clear()
    _cache[text] = (best[1], best[2])
    return best[1], best[2]


def _hebrew_share(t):
    letters = [c for c in t if c.isalpha()]
    return sum(1 for c in letters if "\u0590" <= c <= "\u05ff") / len(letters) if letters else 0.0
