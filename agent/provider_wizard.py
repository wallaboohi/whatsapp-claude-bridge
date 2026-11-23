"""/הוספת ספק חדש — adding an AI provider from any WhatsApp group, step by step (owner 23.11: "opening a new provider needs a full
interface for adding it through WhatsApp from every group with the command /הוספת ספק חדש ... everything at the bridge level, so it
can be set up even with no AI available at all"). Pure software: no AI is asked anything.

Steps (one message each; "ביטול" stops at any step, nothing is written before the last "כן"):
  1. a short English name (the file and the command: mistral, deepseek ...) and, after a dash, a Hebrew name if wanted
  2. the address: a number from the known OpenAI-compatible providers, or a URL of its own
  3. the API key — saved only in secrets/<name>.key, never shown back (or "אין" for a server without a key)
  4. the bridge reads the provider's model list live (GET <base>/models); a failure shows the provider's own error
  5. a model by number (or a word to filter the list); the bridge asks it one real question and shows the answer and the time
  6. a summary; "כן" writes providers.json (through the local translation server, like Groq and NVIDIA) — the provider is /N at once.
No daily limit is guessed (owner rule): the entry has none until the owner sets one."""
import datetime as dt
import json
import os
import re
import time
import urllib.error
import urllib.request

START = re.compile(r"^\s*/\s*(הוספת\s+ספק(\s+חדש)?|ספק\s+חדש|add\s+provider)\s*$", re.I)
CANCEL = re.compile(r"^\s*/?\s*(ביטול|בטל|cancel)\s*$", re.I)
PRESETS = [
    ("openrouter", "OpenRouter", "https://openrouter.ai/api/v1"),
    ("groq", "Groq", "https://api.groq.com/openai/v1"),
    ("mistral", "Mistral", "https://api.mistral.ai/v1"),
    ("deepseek", "DeepSeek", "https://api.deepseek.com/v1"),
    ("zai", "Z.ai (GLM)", "https://api.z.ai/api/paas/v4"),  # owner 24.11: Cerebras is paid - removed from the candidates for good
    ("together", "Together", "https://api.together.xyz/v1"),
    ("fireworks", "Fireworks", "https://api.fireworks.ai/inference/v1"),
    ("nvidia", "NVIDIA", "https://integrate.api.nvidia.com/v1"),
    ("github", "GitHub Models", "https://models.github.ai/inference"),
    ("huggingface", "Hugging Face", "https://router.huggingface.co/v1"),
    ("gemini", "Gemini (תואם OpenAI)", "https://generativelanguage.googleapis.com/v1beta/openai"),
    ("ovhcloud", "OVHcloud", "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1"),
    ("sambanova", "SambaNova", "https://api.sambanova.ai/v1"),
]
TTL = 3600  # an unfinished wizard ends by itself after an hour
HEAD = "🧩 *הוספת ספק חדש*"


class Env:
    """What the wizard needs from the bridge (the agent passes its own; the tests pass fakes)."""
    def __init__(self, get, put, providers_file, secrets_dir, number=None, http=None):
        self.get, self.put, self.providers_file, self.secrets_dir = get, put, providers_file, secrets_dir
        self.number = number or (lambda name: 0)
        self.http = http or _http


def _http(method, url, key, body=None, timeout=25):
    """(status, json or text). Never raises; never logs the key."""
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode("utf-8") if body is not None else None,
                                 headers={"Content-Type": "application/json", "User-Agent": "YB-bridge-wizard",
                                          **({"Authorization": f"Bearer {key}"} if key else {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
            status = r.status
    except urllib.error.HTTPError as e:
        raw, status = e.read().decode("utf-8", "replace"), e.code
    except Exception as e:
        return 0, f"{type(e).__name__}: {str(e)[:200]}"
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, raw[:400]


def _err(status, got):
    msg = got.get("error", got) if isinstance(got, dict) else got
    if isinstance(msg, dict):
        msg = msg.get("message") or json.dumps(msg, ensure_ascii=False)
    return f"{status or 'אין חיבור'} · {str(msg)[:300]}"


def _state(env, chat):
    raw = env.get(f"provider_wizard:{chat}")
    try:
        s = json.loads(raw) if raw else None
    except ValueError:
        s = None
    if s and time.time() - s.get("at", 0) > TTL:
        env.put(f"provider_wizard:{chat}", "")
        return None
    return s


def _save(env, chat, s):
    s["at"] = time.time()
    env.put(f"provider_wizard:{chat}", json.dumps(s, ensure_ascii=False))


def active(env, chat):
    return bool(_state(env, chat))


def _providers(env):
    with open(env.providers_file, encoding="utf-8") as f:
        return json.load(f)


def turn(env, chat, text):
    """The wizard's answer to one message of the owner in `chat`, or None when the message is not for the wizard."""
    t = (text or "").strip()
    s = _state(env, chat)
    if START.match(t):
        _save(env, chat, {"step": "name"})
        return (f"{HEAD} — שלב 1 מתוך 6\nבלי בינה: הגשר עושה הכל בעצמו, ושום דבר לא נשמר לפני האישור בסוף.\n\n"
                "✍️ שלח *שם קצר באנגלית* (לקובץ ולפקודה), ואם תרצה — מקף ושם בעברית.\nלמשל: `mistral - מיסטרל`\n\nלעצירה בכל שלב: *ביטול*")
    if not s:
        return None
    if CANCEL.match(t):
        env.put(f"provider_wizard:{chat}", "")
        return f"{HEAD}: בוטל. שום דבר לא נשמר."
    step = s["step"]
    if step == "name":
        m = re.match(r"^([A-Za-z][A-Za-z0-9_-]{1,30})(?:\s*[-–]\s*(.+))?$", t)
        if not m:
            return "✍️ צריך שם באנגלית: אותיות, ספרות, מקף או קו תחתון (2–31 תווים), ואם תרצה — מקף ושם בעברית. למשל: `mistral - מיסטרל`"
        key = m.group(1).lower().replace("-", "_")
        if key in _providers(env):
            return f"⚠️ כבר יש ספק בשם *{key}* בגשר. בחר שם אחר (למשל `{key}2`), או *ביטול*."
        s.update(step="base", key=key, label=(m.group(2) or m.group(1)).strip())
        _save(env, chat, s)
        lines = [f"{HEAD} — שלב 2 מתוך 6", "🌐 *מאיפה הספק?* שלח מספר, או כתובת API משלך (שמתחילה ב-https):"]
        lines += [f"*{i}* ← {lab}" for i, (_, lab, _b) in enumerate(PRESETS, 1)]
        return "\n".join(lines)
    if step == "base":
        if t.isdigit() and 1 <= int(t) <= len(PRESETS):
            base = PRESETS[int(t) - 1][2]
        elif re.match(r"^https?://\S+$", t):
            base = t.rstrip("/")
        else:
            return f"🌐 שלח מספר בין 1 ל-{len(PRESETS)}, או כתובת שמתחילה ב-https://"
        s.update(step="key", base=base)
        _save(env, chat, s)
        return (f"{HEAD} — שלב 3 מתוך 6\n🔑 שלח את *מפתח ה-API* (או *אין* לשרת בלי מפתח).\n"
                "המפתח נשמר רק בקובץ מקומי בתיקיית הסודות ולא יוצג שוב. הוא כן נשאר בהיסטוריה של ווצאפ — אפשר למחוק את ההודעה אחר כך.")
    if step == "key":
        key = "" if t in ("אין", "none", "-") else t
        if key and (" " in key or len(key) < 8):
            return "🔑 זה לא נראה כמו מפתח (בלי רווחים, לפחות 8 תווים). שלח שוב, או *אין*."
        status, got = env.http("GET", s["base"] + "/models", key)
        ids = sorted({str(x.get("id")) for x in (got.get("data") or []) if isinstance(x, dict) and x.get("id")}) if isinstance(got, dict) else []
        if status != 200 or not ids:
            return (f"⚠️ הספק לא החזיר רשימת מודלים עם המפתח הזה.\n📄 התשובה מהשרת: `{_err(status, got)}`\n"
                    "שלח מפתח אחר, או *ביטול*. (המפתח לא נשמר.)")
        s.update(step="model", api_key=key, models=ids[:400])
        _save(env, chat, s)
        return _model_list(s, "")
    if step == "model":
        ids = s["models"]
        shown = s.get("shown") or ids
        if t.isdigit() and 1 <= int(t) <= len(shown):
            model = shown[int(t) - 1]
        elif t in ids:
            model = t
        else:
            s["shown"] = [m for m in ids if t.lower() in m.lower()] or ids
            _save(env, chat, s)
            return _model_list(s, t)
        t0 = time.time()
        status, got = env.http("POST", s["base"] + "/chat/completions", s["api_key"],
                               {"model": model, "messages": [{"role": "user", "content": "ענה במילה אחת בעברית: שלום"}], "max_tokens": 30})
        secs = round(time.time() - t0, 1)
        try:
            ans = got["choices"][0]["message"]["content"].strip()
        except Exception:
            ans = ""
        if status != 200 or not ans:
            return (f"⚠️ *{model}* לא ענה בבדיקה ({secs} שנ׳).\n📄 התשובה מהשרת: `{_err(status, got)}`\n"
                    "בחר מודל אחר (מספר או מילה לסינון), או *ביטול*.")
        s.update(step="confirm", model=model, test=f"{ans[:80]} ({secs} שנ׳)")
        _save(env, chat, s)
        return (f"{HEAD} — שלב 6 מתוך 6: *לאשר?*\n"
                f"• שם: *{s['label']}* (`{s['key']}`)\n• כתובת: {s['base']}\n• מפתח: {'נשמר בקובץ מקומי' if s['api_key'] else 'בלי מפתח'}\n"
                f"• מודל: *{model}* · {len(ids)} מודלים ברשימה\n• בדיקה אמיתית: ענה \"{ans[:80]}\" תוך {secs} שנ׳\n"
                "• מכסה יומית: לא נקבעה (לא מנחשים מגבלות; אפשר להוסיף אחר כך)\n\nשלח *כן* לשמירה, או *ביטול*.")
    if step == "confirm":
        if t not in ("כן", "מאשר", "בצע", "yes"):
            return "שלח *כן* לשמירה, או *ביטול*."
        return _commit(env, chat, s)
    return None


def _model_list(s, word):
    shown = s.get("shown") or s["models"]
    head = f"{HEAD} — שלב 5 מתוך 6\n🧠 *בחר מודל* — שלח מספר" + (f" (סינון: \"{word}\")" if word else "") + ", או מילה לסינון הרשימה:"
    lines = [f"*{i}* ← {m}" for i, m in enumerate(shown[:30], 1)]
    more = f"\n…ועוד {len(shown) - 30}. כתוב מילה כדי לצמצם." if len(shown) > 30 else ""
    return f"✅ הספק ענה: {len(s['models'])} מודלים.\n" + head + "\n" + "\n".join(lines) + more


def _commit(env, chat, s):
    os.makedirs(env.secrets_dir, exist_ok=True)
    if s["api_key"]:
        with open(os.path.join(env.secrets_dir, s["key"] + ".key"), "w", encoding="utf-8") as f:
            f.write(s["api_key"])
    allp = _providers(env)
    if s["key"] in allp:
        env.put(f"provider_wizard:{chat}", "")
        return f"⚠️ בינתיים נוסף ספק בשם {s['key']} — לא דרסתי. התחל שוב עם שם אחר."
    rest = [m for m in s["models"] if m != s["model"]][:9]
    allp[s["key"]] = {
        "label": f"{s['label']} · נוסף באשף", "short": s["label"], "kind": "anthropic",
        "base_url": f"http://127.0.0.1:8799/p/{s['key']}", "token": "local-proxy", **({"key_file": s["key"] + ".key"} if s["api_key"] else {}),
        "model": s["model"], "models": [s["model"]] + rest, "upstream": {"base": s["base"]},
        "aliases": sorted({s["key"], s["label"].lower()}), "where": "remote", "cost": "לא ידוע — לבדוק אצל הספק",
        "how": f"נוסף באשף /הוספת ספק חדש ב-{dt.datetime.now():%d.%m.%Y %H:%M}; בדיקה: {s.get('test', '')}. מפתח: secrets/{s['key']}.key",
    }
    tmp = env.providers_file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(allp, f, ensure_ascii=False, indent=1)
    os.replace(tmp, env.providers_file)
    env.put(f"provider_wizard:{chat}", "")
    n = env.number(s["key"])
    return (f"✅ *{s['label']}* נוסף לגשר" + (f" — מספר */{n}*" if n else "") + f".\nמעבר אליו בקבוצה: /{n or s['key']} · המודלים: /ספק\n"
            f"נשמר ב-agent/providers.json (דרך שרת התרגום המקומי){' · המפתח: secrets/' + s['key'] + '.key' if s['api_key'] else ''}.")
