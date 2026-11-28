"""לשונית "קריינות" בדשבורד (יקיר 28.11): בחירה, האזנה, ניסוי וסדר עדיפויות של קולות ההקראה, וההגדרות של המריע והקריינויות.
משמש את dash/server.py: GET /narration/state, GET /narration/audio?f=<שם קובץ>, POST /narration/act. הכל עובר דרך tools/narration.py (מקור אחד).
הדשבורד מאזין ל-localhost בלבד, ופעולות POST רק מאותו מקור (server.py), כמו כל פעולת בעלים אחרת."""
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
CACHE = "Y:/YB-bridge-memory/tts-cache"
GEMINI_VOICES = [("Zephyr", "בהיר"), ("Puck", "עליז"), ("Charon", "אינפורמטיבי"), ("Kore", "תקיף"), ("Fenrir", "נלהב"), ("Leda", "צעיר"), ("Orus", "תקיף"), ("Aoede", "קליל"),
                 ("Callirrhoe", "נינוח"), ("Autonoe", "בהיר"), ("Enceladus", "לחש"), ("Iapetus", "ברור"), ("Umbriel", "רגוע"), ("Algieba", "חלק"), ("Despina", "חלק"), ("Erinome", "צלול"),
                 ("Algenib", "חם"), ("Rasalgethi", "אינפורמטיבי"), ("Laomedeia", "נמרץ"), ("Achernar", "רך"), ("Alnilam", "נחוש"), ("Schedar", "אחיד"), ("Gacrux", "בוגר"),
                 ("Pulcherrima", "בוטח"), ("Achird", "ידידותי"), ("Zubenelgenubi", "יומיומי"), ("Vindemiatrix", "עדין"), ("Sadachbia", "תוסס"), ("Sadaltager", "בקיא"), ("Sulafat", "חמים")]
EDGE_VOICES = [("he-IL-HilaNeural", "הילה (אישה)"), ("he-IL-AvriNeural", "אברי (גבר)")]
VOICE_OPTIONS = {
    "gemini": [(n, f"{n} · {d}") for n, d in GEMINI_VOICES],
    "edge": EDGE_VOICES,
    "google": [(f"he-IL-{k}-{s}", f"{k} {s}") for k in ("Wavenet", "Standard") for s in "ABCD"],
    "azure": [("he-IL-HilaNeural", "הילה (אישה)"), ("he-IL-AvriNeural", "אברי (גבר)")],
    "elevenlabs": [("21m00Tcm4TlvDq8ikWAM", "Rachel (ברירת מחדל)")],
}


def _now_text():
    import phone_announcer as pa
    c = pa.conf()
    g = pa.gather(c)
    return {"counts": {k: v for k, v in g.items() if not k.startswith("_")}, "since": g["_since"], "would_say": pa.compose(g, c) or "", "quiet_now": pa._quiet(c)}


def state():
    import narration as nr
    import tts_engines as te
    c = nr.load()
    try:
        usage = json.load(open(ROOT + "/agent/tts_usage.json", encoding="utf-8"))
    except (OSError, ValueError):
        usage = {}
    blocks = te._blocks()
    now = time.time()
    models = [{"id": m, "blocked_until": time.strftime("%d.%m %H:%M", time.localtime(blocks[m]["until"])) if blocks.get(m, {}).get("until", 0) > now else ""} for m in te.MODELS]
    eng = []
    for e in nr.ENGINES:
        eng.append({"id": e["id"], "label": e["label"], "needs_key": bool(e["key"]), "has_key": nr.has_key(e["id"]), "signup": e["signup"], "cloud": e["cloud"],
                    "enabled": e["id"] not in c["disabled"], "used_today": usage.get(e["id"], 0), "voice": c["voices"].get(e["id"], ""),
                    "voices": [{"id": i, "label": l} for i, l in VOICE_OPTIONS.get(e["id"], [])]})
    out = {"engines": eng, "order": c["order"], "effective_order": nr.engine_order(c), "gemini_models": models,
           "announcer": {k: c[k] for k in ("enabled", "volume", "min_interval_min", "check_every_min", "quiet", "announce", "keywords", "mention_names", "template_open", "last_at")},
           "narrations": c["narrations"], "history": nr.history(15), "variables": ["date", "time", "hour", "weekday", "name", "mail_personal", "mail_work", "whatsapp_important", "whatsapp_keywords", "alerts", "sms"]}
    try:
        out["now"] = _now_text()
    except Exception as e:  # noqa: BLE001
        out["now"] = {"error": str(e)[:120]}
    return out


TEST_FILE = os.path.join(os.environ.get("TEMP", "/tmp"), "bridge-narration-test.ogg").replace("\\", "/")


def audio_path(name):
    """רק קובצי ogg מהמטמון של ההקראות או קובץ הניסוי האחרון (בלי נתיבים חיצוניים)."""
    if name == "test":
        return TEST_FILE if os.path.exists(TEST_FILE) else None
    if not re.fullmatch(r"[0-9a-f]{20}\.ogg", name or ""):
        return None
    p = f"{CACHE}/{name}"
    return p if os.path.exists(p) else None


def act(d):
    import narration as nr
    do = d.get("do")
    if do == "save":  # שינוי חלקי של ההגדרות (סדר, כבויים, קולות, מריע)
        nr.patch(d.get("changes") or {})
        return {"ok": True}
    if do == "test":  # האזנה: יוצר הקראה ומחזיר קובץ לנגן בדפדפן; where=phone גם משמיע בטלפון
        text = str(d.get("text") or "").strip()[:600]
        if not text:
            return {"ok": False, "error": "אין טקסט"}
        try:
            if "{" in text:
                text = nr.render(text)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        out = TEST_FILE
        used = nr.synth(text, d.get("engine") or None, d.get("voice") or None, out)
        res = {"ok": True, "engine": used or "?", "file": "test", "text": text}
        if d.get("where") == "phone":
            vol = d.get("volume")
            res["phone"] = nr.play_on_phone(out, vol if vol is not None else nr.load()["volume"])
        nr.log_use("test", text, res["engine"], d.get("voice") or "", d.get("where") or "pc", True)
        return res
    if do == "announce_now":
        import phone_announcer as pa
        return pa.announce(bool(d.get("force")))
    if do == "run_narration":
        import phone_announcer as pa
        return pa.run_narration(str(d.get("id") or ""))
    if do == "narration_save":  # הוספה או עדכון של קריינות (לא מוחקים: אפשר לכבות)
        nid = re.sub(r"[^a-z0-9\-]+", "-", str(d.get("id") or "").lower()).strip("-")
        if not nid:
            return {"ok": False, "error": "מזהה באנגלית קטנה ומקפים (למשל morning-greeting)"}
        c = nr.load()
        old = c["narrations"].get(nid, {})
        n = {"title": str(d.get("title") or old.get("title") or nid)[:60], "kind": old.get("kind", "template"), "template": str(d.get("template", old.get("template", "")))[:600],
             "engine": d.get("engine", old.get("engine", "")) or "", "voice": d.get("voice", old.get("voice", "")) or "",
             "volume": d.get("volume", old.get("volume")), "enabled": bool(d.get("enabled", old.get("enabled", True)))}
        if n["kind"] == "template":
            try:
                nr.render(n["template"], {"date": "", "time": "", "weekday": "", "name": "", "hour": "", "mail_personal": 0, "mail_work": 0, "whatsapp_important": 0, "whatsapp_keywords": 0, "alerts": 0, "sms": 0})
            except ValueError as e:
                return {"ok": False, "error": str(e)}
        c["narrations"][nid] = n
        nr.save(c)
        nr.ensure_runbook(nid)
        return {"ok": True, "id": nid}
    return {"ok": False, "error": "פעולה לא מוכרת"}
