"""הקלטה מראש בגמיני של ההקראות הקבועות (יקיר 29.11: "כשגמיני חוזר תקליט ותשמור הקראת שעות של כל שעות היום, והודעות מערכת חוזרות").

מה מוקלט: הכרזת כל שעה עגולה (לפי "hourly" בהגדרות), משפט הווליום הנמוך, משפטי המריע הקבועים, וכל טקסט קצר של מערכת שהושמע לפחות פעמיים ביומן ההקראות.
איפה: Y:/YB-bridge-memory/tts-cache/gemini-fixed/<מפתח>.ogg (המפתח: טקסט + קול). שרת ההקראה מעדיף אותן על הקלטות Edge שבמטמון הרגיל, ולכן ההקלטה הקבועה תמיד בקול הטוב.
מתי: משימה מתוזמנת (YB narration prerecord, כל 30 דקות). אם גמיני חסום או שהמכסה היומית שלנו נגמרה, יוצאים בשקט; ההקלטה ממשיכה בריצה הבאה.
לא נוגע בתקרת הקריאות של הגלגל: נעצרים כשנשארו פחות מ-RESERVE קריאות עד התקרה היומית.

    python tools/pyenv.py run tools/narration_prerecord.py            מקליט מה שחסר (עד MAX_PER_RUN בריצה)
    python tools/pyenv.py run tools/narration_prerecord.py status     מה קיים ומה חסר, בלי להקליט"""
import collections
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
import narration as nr  # noqa: E402
import tts_server as ts  # noqa: E402

MAX_PER_RUN = 12
RESERVE = 15
SYSTEM_IDS = ("wake-ack", "announcer", "hourly-time", "date-time")


def _ssh_phone(n, *rest):
    """Owner 01.12: ssh to the phone through phone_net (adb forward + Git ssh; Windows ssh.exe hangs on this PC)."""
    import phone_net
    return phone_net.ssh_argv(n, *rest, stdin=True)  # both callers feed the file through stdin


def phrases():
    """רשימת הטקסטים הקבועים, בלי כפילויות, לפי סדר חשיבות."""
    c = nr.load()
    out = []
    h = c.get("hourly") or {}
    tmpl = (c["narrations"].get("hourly-time") or {}).get("template") or "השעה {hour}."
    for hr in range(int(h.get("from", 5)), int(h.get("to", 17)) + 1):
        out.append(tmpl.replace("{hour}", f"{hr:02d}:00"))
    out.append(nr.LOW_VOLUME_TEXT)
    try:
        import phone_announcer as pa
        one = {"mail_personal": 0, "mail_work": 0, "sms": 0, "whatsapp_important": 0, "whatsapp_keywords": 0, "alerts": 0}
        for k in one:
            g = dict(one)
            g[k] = 1
            t = pa.compose(g, c)
            if t:
                out.append(t)
    except Exception:  # noqa: BLE001
        pass
    seen = collections.Counter()
    for r in nr.history(2000):
        if r.get("id") in SYSTEM_IDS and 0 < len(r.get("text", "")) <= 140:
            seen[r["text"].strip()] += 1
    out += [t for t, n in seen.most_common() if n >= 2]
    return list(dict.fromkeys(t.strip() for t in out if t and t.strip()))


def status():
    cfg = ts.cfg()
    voice = (nr.load().get("voices") or {}).get("gemini") or cfg.get("gemini_tts_voice", "Kore")
    cfg["gemini_tts_voice"] = voice
    have, missing = [], []
    for t in phrases():
        (have if os.path.exists(ts.fixed_path(t, cfg)) else missing).append(t)
    return cfg, have, missing


def run():
    import tts_engines as te
    cfg, have, missing = status()
    if not missing:
        return {"ok": True, "why": "הכל כבר מוקלט", "have": len(have)}
    if te._blocked():
        return {"ok": False, "why": "גמיני חסום (כל הדגמים), ממתינים לאיפוס", "missing": len(missing), "have": len(have)}
    cap = int(cfg.get("gemini_daily_cap", 60))
    os.makedirs(ts.FIXED, exist_ok=True)
    done = []
    for t in missing[:MAX_PER_RUN]:
        if ts.usage("gemini") >= cap - RESERVE:
            return {"ok": bool(done), "why": "נשמרת מכסה לגלגל", "recorded": len(done), "missing": len(missing) - len(done)}
        dst = ts.fixed_path(t, cfg)
        try:
            src = te.gemini(t, dst[:-4] + ".src", cfg)  # גמיני בלבד, בלי נפילה למנוע אחר
            secs = ts.to_ogg(src, dst + ".tmp.ogg")
            os.remove(src)
            if secs < len(t) / 14 * 0.4:
                os.remove(dst + ".tmp.ogg")
                raise RuntimeError(f"קצר מדי ({secs:.1f}s)")
            os.replace(dst + ".tmp.ogg", dst)
            ts.usage("gemini", 1)
            done.append(t)
        except Exception as e:  # noqa: BLE001
            return {"ok": bool(done), "why": "נעצר: " + str(e)[:120], "recorded": len(done), "missing": len(missing) - len(done)}
        time.sleep(4)
    return {"ok": True, "recorded": len(done), "missing": len(missing) - len(done)}


def sync_script():
    """מעתיק לטלפון את play-wa.sh כשהשתנה (טביעת אצבע ב-agent/lowvol_synced.json); אין חיבור: ינסה שוב בריצה הבאה."""
    import hashlib
    import subprocess
    files = ("play-wa.sh", "stopwa.sh", "pausewa.sh", "wa-notif.sh", "start-listener.sh", "pwrp-run.sh", "pwrp-watch.sh")  # 1.12: גם סקריפטי ההרמה
    datas = {f: open(ROOT + "/tools/phone/" + f, "rb").read() for f in files}
    data = b"".join(datas.values())
    h = hashlib.sha1(data).hexdigest()[:12]
    marker = ROOT + "/agent/playwa_script.json"
    try:
        if json.load(open(marker, encoding="utf-8")).get("sha") == h:
            return {"script": "מעודכן בטלפון"}
    except (OSError, ValueError):
        pass
    try:
        for f in files:
            r = subprocess.run(_ssh_phone(15, f"cat > ~/bin/{f}.new && sh -n ~/bin/{f}.new && chmod +x ~/bin/{f}.new && mv ~/bin/{f}.new ~/bin/{f}"),
                               input=datas[f], capture_output=True, timeout=60, creationflags=0x08000000)
            if r.returncode != 0:
                break
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"script": "לא הועתק: " + str(e)[:80]}
    if r.returncode != 0:
        return {"script": "הטלפון לא זמין, ינסה שוב"}
    json.dump({"sha": h}, open(marker, "w", encoding="utf-8"))
    return {"script": "הועתק"}


def sync_lowvol():
    """משפט "הווליום נמוך" מושמע בטלפון עצמו (play-wa.sh): מעתיקים אליו ~/lowvol.ogg. מעתיקים גרסת גמיני כשקיימת, אחרת גרסה זמנית ממנוע אחר,
    וממשיכים לנסות עד שהגרסה של גמיני בטלפון. אין חיבור לטלפון: מדלגים, והניסיון הבא בעוד חצי שעה."""
    import subprocess
    import tempfile
    marker = ROOT + "/agent/lowvol_synced.json"
    try:
        have = json.load(open(marker, encoding="utf-8")).get("engine")
    except (OSError, ValueError):
        have = None
    if have == "gemini":
        return {"lowvol": "gemini כבר בטלפון"}
    cfg = ts.cfg() if hasattr(ts, "cfg") else None
    fx = ts.fixed_path(nr.LOW_VOLUME_TEXT, cfg) if cfg is not None else None
    if fx and os.path.exists(fx):
        src, eng = fx, "gemini"
    elif have:
        return {"lowvol": "גרסה זמנית בטלפון, ממתינים לגמיני"}
    else:
        src = os.path.join(tempfile.gettempdir(), "lowvol-tmp.ogg")
        ts.say(nr.LOW_VOLUME_TEXT, None, src)
        eng = "temp"
    try:
        with open(src, "rb") as f:
            r = subprocess.run(_ssh_phone(15, "cat > ~/lowvol.ogg"), stdin=f, capture_output=True, timeout=60,
                               creationflags=0x08000000)
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"lowvol": "לא הועתק: " + str(e)[:80]}
    if r.returncode != 0:
        return {"lowvol": "הטלפון לא זמין, ינסה שוב"}
    json.dump({"engine": eng}, open(marker, "w", encoding="utf-8"))
    return {"lowvol": "הועתק (" + eng + ")"}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] and sys.argv[1] == "status":
        _c, have, missing = status()
        print(json.dumps({"have": len(have), "missing": missing}, ensure_ascii=False, indent=1))
    else:
        res = run()
        try:
            res.update(sync_script())
            res.update(sync_lowvol())
        except Exception as e:  # noqa: BLE001
            res["lowvol"] = "שגיאה: " + str(e)[:80]
        print(json.dumps(res, ensure_ascii=False))
