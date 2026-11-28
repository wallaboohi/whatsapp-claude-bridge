"""TTS engines for the bridge voice notes (owner 28.11.2026): Gemini (default), ElevenLabs, local, with fall-through.
synth(text, out_base, order=None) -> (audio_path, engine_name); raises RuntimeError when every engine failed.
Keys live only in secrets/ (outside git): gemini-tts.key, elevenlabs.key. Edge-tts stays the final fallback in agent.tts_ogg."""
import base64
import json
import os
import urllib.error
import urllib.request
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
SECRETS = os.path.join(os.path.dirname(HERE), "secrets")
DEFAULT_ORDER = ["gemini", "elevenlabs", "local"]


def _key(name):
    try:
        with open(os.path.join(SECRETS, name), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def _post(url, headers, body, timeout=60):
    req = urllib.request.Request(url, json.dumps(body).encode("utf-8"), headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


BLOCK = os.path.join(os.path.dirname(HERE), "agent", "tts_gemini_block.json")


def _blocked():
    """המכסה היומית החינמית של גמיני נגמרה (429): לא מנסים שוב עד שהיא חוזרת, וההקראה עוברת לגיבוי מיד, בלי בקשה מבוזבזת (28.11: דוגמאות הקולות בעורף הכלים צרכו אותה)."""
    try:
        import time as _t
        return json.load(open(BLOCK, encoding="utf-8")).get("until", 0) > _t.time()
    except (OSError, ValueError):
        return False


def gemini(text, base, cfg):
    if _blocked():
        raise RuntimeError("gemini: daily free quota exhausted (blocked until reset)")
    key = _key("gemini-tts.key")
    if not key:
        raise RuntimeError("no gemini-tts.key")
    model = cfg.get("gemini_tts_model", "gemini-2.5-flash-preview-tts")
    voice = cfg.get("gemini_tts_voice", "Kore")
    body = {"contents": [{"parts": [{"text": text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    try:
        raw = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    {"Content-Type": "application/json", "X-goog-api-key": key}, body)
    except urllib.error.HTTPError as e:
        if e.code == 429:
            try:
                import re as _re, time as _t
                body = e.read().decode("utf-8", "replace")
                m = _re.search(r"retryDelay\"\s*:\s*\"(\d+)s", body)
                secs = int(m.group(1)) if m else 3600
                json.dump({"until": _t.time() + min(secs, 86400), "at": _t.strftime("%d.%m %H:%M")}, open(BLOCK, "w", encoding="utf-8"))
            except Exception:  # noqa: BLE001
                pass
        raise RuntimeError(f"gemini HTTP {e.code}")
    pcm = base64.b64decode(json.loads(raw)["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
    path = base + ".wav"
    with wave.open(path, "wb") as w:  # Gemini returns raw PCM s16le 24 kHz mono
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(pcm)
    return path


def elevenlabs(text, base, cfg):
    key = _key("elevenlabs.key")
    if not key:
        raise RuntimeError("no elevenlabs.key")
    voice = cfg.get("elevenlabs_voice_id", "21m00Tcm4TlvDq8ikWAM")
    try:
        raw = _post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice}",
                    {"Content-Type": "application/json", "xi-api-key": key, "Accept": "audio/mpeg"},
                    {"text": text, "model_id": cfg.get("elevenlabs_model", "eleven_multilingual_v2")})
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"elevenlabs HTTP {e.code}")
    path = base + ".mp3"
    with open(path, "wb") as f:
        f.write(raw)
    return path


def local(text, base, cfg):
    """Free offline engine: Piper (needs the package + a Hebrew model, cfg local_tts_model). Not installed = raises."""
    model = cfg.get("local_tts_model")
    try:
        from piper import PiperVoice  # type: ignore
    except ImportError:
        raise RuntimeError("piper not installed")
    if not model or not os.path.exists(model):
        raise RuntimeError("no local_tts_model")
    voice = PiperVoice.load(model)
    path = base + ".wav"
    with wave.open(path, "wb") as w:
        voice.synthesize(text, w)
    return path


ENGINES = {"gemini": gemini, "elevenlabs": elevenlabs, "local": local}


def synth(text, base, order=None, cfg=None):
    cfg = cfg or {}
    errors = []
    for name in order or DEFAULT_ORDER:
        fn = ENGINES.get(name)
        if not fn:
            continue
        try:
            return fn(text, base, cfg), name
        except Exception as e:  # fall through to the next engine
            errors.append(f"{name}: {e}")
    raise RuntimeError("; ".join(errors) or "no engines")
