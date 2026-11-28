"""עורף הכלים של הגשר (יקיר 28.11: "מנגנון עורף הכלים של הגשר, דומה לעורך האוטומציות, עם פונקציות משלו"). עמוד ניהול מקומי, לשונית לכל כלי.
כרגע: 🔊 מעבדת קולות להקראה של גמיני — כל 30 הקולות, דוגמה לכל קול (נשמרת ב-Y:/YB-bridge-memory/tts-voices), הקראה חופשית עם הנחיית סגנון,
קול ברירת מחדל להקראה (agent/config.json: gemini_tts_voice), קול וניסוח להתראת הודעה נכנסת (alert_voice) והערות אליי (agent/home/tools_office/notes.json,
כמו "הערה אליי" בעורך האוטומציות — הסוכן וClaude קוראים אותן משם).

    python tools/pyenv.py run tools/toolbox_office.py [--no-open]        http://127.0.0.1:8801
תיקון 28.11: העמוד קפא כי בקשה אחת החזיקה נעילה בזמן המתנה למכסה; עכשיו המתנה בלי נעילה, בקשות חזיתיות נכשלות מיד עם הסבר, והצבר ברקע מתקדם לאט ובסבלנות."""
import base64
import re
import http.server
import io
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import wave
import webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
import tts_engines as te  # noqa: E402

PORT = 8801  # 8797 תפוס ע"י compress_server.py, 8799 ע"י שירות אחר
CONFIG = ROOT + "/agent/config.json"
NOTES = ROOT + "/agent/home/tools_office/notes.json"
STORE = "Y:/YB-bridge-memory/tts-voices"
SENTENCE = "שלום יקיר, זו הודעת בדיקה של הגשר. מזג האוויר היום נעים, ויש עוד שלוש משימות פתוחות לבדיקה."
MODEL = "gemini-2.5-flash-preview-tts"
BATCH_GAP = 21.0   # שניות בין בקשות ברקע (מכסת השכבה החינמית של גוגל נמוכה: כשלוש בדקה)
COOLDOWN = 65.0    # המתנה אחרי 429 בצבר
CHANNELS = ["וואטסאפ", "SMS", "מייל פרטי", "מייל עבודה"]
ALERT_DEFAULT = {"template": "יקיר, נמסרה הודעה ב{channel}", "channels": CHANNELS, "not_spam": True, "voice": ""}
# 30 הקולות המובנים של גמיני והאופי שלהם לפי התיעוד של גוגל (בעברית)
VOICES = [("Zephyr", "בהיר"), ("Puck", "עליז"), ("Charon", "אינפורמטיבי"), ("Kore", "תקיף"), ("Fenrir", "נלהב"), ("Leda", "צעיר"), ("Orus", "תקיף"),
          ("Aoede", "קליל"), ("Callirrhoe", "נינוח"), ("Autonoe", "בהיר"), ("Enceladus", "נושם"), ("Iapetus", "ברור"), ("Umbriel", "נינוח"),
          ("Algieba", "חלק"), ("Despina", "חלק"), ("Erinome", "ברור"), ("Algenib", "צרוד"), ("Rasalgethi", "אינפורמטיבי"), ("Laomedeia", "עליז"),
          ("Achernar", "רך"), ("Alnilam", "תקיף"), ("Schedar", "אחיד"), ("Gacrux", "בוגר"), ("Pulcherrima", "בולט"), ("Achird", "ידידותי"),
          ("Zubenelgenubi", "קז'ואל"), ("Vindemiatrix", "עדין"), ("Sadachbia", "ער"), ("Sadaltager", "בקי"), ("Sulafat", "חם")]
NAMES = [v for v, _ in VOICES]
_slot = threading.Lock()   # נעילה קצרה בלבד: רק לחישוב מועד הבקשה הבאה, לא להמתנה
_next = [0.0]
_job = {"running": False, "done": 0, "total": 0, "errors": [], "note": ""}


def _cfg():
    try:
        return json.load(open(CONFIG, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_cfg(key, value):
    cfg = _cfg()
    cfg[key] = value
    tmp = CONFIG + ".tmp"
    json.dump(cfg, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG)


def notes():
    try:
        d = json.load(open(NOTES, encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d.setdefault("voices", {})
    d.setdefault("general", "")
    a = dict(ALERT_DEFAULT)
    a.update(d.get("alerts") or {})
    if not a.get("voice"):
        a["voice"] = _cfg().get("alert_voice") or _cfg().get("gemini_tts_voice", "Kore")
    d["alerts"] = a
    return d


def save_notes(d):
    cur = notes()
    if isinstance(d.get("voices"), dict):
        cur["voices"].update({k: str(v)[:2000] for k, v in d["voices"].items() if k in NAMES})
        cur["voices"] = {k: v for k, v in cur["voices"].items() if v.strip()}
    if "general" in d:
        cur["general"] = str(d["general"])[:4000]
    if isinstance(d.get("alerts"), dict):
        a = d["alerts"]
        if a.get("voice") in NAMES:
            cur["alerts"]["voice"] = a["voice"]
            _save_cfg("alert_voice", a["voice"])
        if "template" in a:
            cur["alerts"]["template"] = str(a["template"])[:300] or ALERT_DEFAULT["template"]
        if isinstance(a.get("channels"), list):
            cur["alerts"]["channels"] = [c for c in a["channels"] if c in CHANNELS]
        if "not_spam" in a:
            cur["alerts"]["not_spam"] = bool(a["not_spam"])
    os.makedirs(os.path.dirname(NOTES), exist_ok=True)
    cur["saved_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    tmp = NOTES + ".tmp"
    json.dump(cur, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    os.replace(tmp, NOTES)
    return cur


def current_voice():
    return _cfg().get("gemini_tts_voice", "Kore")


def set_default(voice):
    if voice not in NAMES:
        raise ValueError("קול לא מוכר")
    _save_cfg("gemini_tts_voice", voice)
    return voice


def _wait_turn(gap):
    """מקצה מועד לבקשה הבאה ומחכה לו מחוץ לנעילה, כך שהעמוד והבקשות האחרות לא נתקעות."""
    with _slot:
        t = max(time.time(), _next[0])
        _next[0] = t + gap
    d = t - time.time()
    if d > 0:
        time.sleep(d)


def synth(voice, text, style="", patient=False):
    """pcm של הטקסט בקול הנתון. patient=True (הצבר ברקע): ממתין בין בקשות ומנסה שוב אחרי 429. אחרת נכשל מיד עם הסבר."""
    key = te._key("gemini-tts.key")
    if not key:
        raise RuntimeError("אין מפתח gemini-tts.key")
    prompt = (style.strip() + ": " if style.strip() else "") + text
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    for attempt in range(4 if patient else 1):
        if patient:
            _wait_turn(BATCH_GAP)
        try:
            raw = te._post(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
                           {"Content-Type": "application/json", "X-goog-api-key": key}, body, 90)
            return base64.b64decode(json.loads(raw)["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
        except urllib.error.HTTPError as e:
            if e.code == 429:
                if patient:
                    _job["note"] = f"מכסת גוגל מלאה, ממתין {int(COOLDOWN)} שניות ומנסה שוב"
                    with _slot:
                        _next[0] = max(_next[0], time.time() + COOLDOWN)
                    continue
                raise RuntimeError("גוגל חסמה זמנית (מכסה בשכבה החינמית). לנסות שוב בעוד כדקה; הצבר ברקע ממשיך לבד")
            raise RuntimeError(f"גמיני החזיר {e.code}" + (" (טקסט קצר מדי: להוסיף עוד מילים)" if e.code == 400 else ""))
    raise RuntimeError("חרגנו ממכסת גמיני גם אחרי ניסיונות חוזרים")


def wav_bytes(pcm):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(pcm)
    return b.getvalue()


def sample_path(v):
    return f"{STORE}/{v}.wav"


def make_sample(v, patient=False):
    os.makedirs(STORE, exist_ok=True)
    open(sample_path(v), "wb").write(wav_bytes(synth(v, SENTENCE, patient=patient)))


def make_all():
    if _job["running"]:
        return
    todo = [v for v in NAMES if not os.path.exists(sample_path(v))]
    _job.update(running=True, done=0, total=len(todo), errors=[], note="")

    def run():
        for v in todo:
            try:
                make_sample(v, patient=True)
                _job["note"] = ""
            except Exception as e:  # noqa: BLE001
                _job["errors"].append(f"{v}: {e}")
            _job["done"] += 1
        _job["running"] = False
    threading.Thread(target=run, daemon=True).start()


# ---------------------------------------------------------------- מפת ההקשרים (עץ החדרים והמסדרונות, סוגי ההזרקה, עריכה)
INJECTIONS = [
    {"name": "חוקת הגשר וכללי הבסיס (שכבות 0–1)", "kind": "חוקים", "when": "כל הרצה, בחדר הקבלה", "pinned": True, "where": "agent/home/bridge_rules.md ← context_nodes (אב-טיפוס)", "note": "לא מוחלפים לעולם"},
    {"name": "מקרא חדר הקבלה: הדלתות והכלים", "kind": "מקרא", "when": "כל הרצה, מההתחלה", "pinned": True, "where": "agent/home/context/nodes.json", "note": "שמוליק מעדכן בכל שינוי"},
    {"name": "כללי מסדרון (שכבה 3)", "kind": "חוקים", "when": "בכניסה לדלת; יוצאים כשעוזבים", "pinned": False, "where": "agent/home/context/rule_map.json", "note": "מחליפים את הקודמים באותו מסדרון"},
    {"name": "כרטיסי כלים (טיוטה, SMS, זהויות, דואר)", "kind": "כלים", "when": "כשהבקשה דורשת את הכלי", "pinned": False, "where": "nodes.json → tools", "note": "כלי הוא לא הקשר קבוצה"},
    {"name": "כללי השיחה (קובץ הקבוצה)", "kind": "הקשר שיחה", "when": "לפי הקבוצה, כל הרצה", "pinned": False, "where": "agent/home/groups/*.md · agent/agent.py:group_prompt", "note": "שכבה 4"},
    {"name": "זהות הקבוצה ומטרתה", "kind": "הקשר שיחה", "when": "כל הרצה בקבוצה", "pinned": False, "where": "agent/agent.py:group_prompt", "note": "שם, מזהה, מטרה"},
    {"name": "העברת סשן (handoff)", "kind": "הקשר שיחה", "when": "בתחילת סשן חדש", "pinned": False, "where": "agent/home/handoff-*.md", "note": "סיכום מהשיחה הקודמת"},
    {"name": "היסטוריית השיחה", "kind": "הקשר שיחה", "when": "סשן חדש או ספק חדש", "pinned": False, "where": "agent/agent.py:conversation_pack", "note": "דינמי"},
    {"name": "הוראות קבועות לסשן (reply rules)", "kind": "הוראות", "when": "פעם אחת לסשן", "pinned": False, "where": "agent/agent.py (T['prompt'], ctx_blocks['reply'])", "note": ""},
    {"name": "בקשות פתוחות של יקיר (asks)", "kind": "הקשר פעילות", "when": "כל הרצה", "pinned": False, "where": "agent/asks.py · ctx_blocks['asks']", "note": "דינמי"},
    {"name": "העדפות נלמדות ותיקוני מילון", "kind": "הקשר פעילות", "when": "כל הרצה", "pinned": False, "where": "ctx_blocks['learned'] · dictionary_hints", "note": "דינמי"},
    {"name": "מקרא יכולות הגשר (מי שיש לו גישה למה)", "kind": "מקרא", "when": "כל ספק", "pinned": False, "where": "agent/context_index.py:caps_map_line", "note": "מקור אפשרי לבלבול; להעביר לכרטיסי כלים"},
    {"name": "תוצאות prefetch (למשל get_weather, מניית מיילים)", "kind": "נתונים חיים", "when": "לפי הבקשה", "pinned": False, "where": "agent/prefetch.py", "note": "ספק שקיבל מספר בלי הקשר יכול לענות עליו (2000 מיילים ללא פירוט)"},
]


def ctx_map():
    import context_nodes as cn
    nodes, rmap = cn.load()
    rules = cn.rules_by_key()
    by = {}
    for k, m in rmap.items():
        if k in rules:
            r = rules[k]
            by.setdefault(m["node"], []).append({"key": k, "title": r["title"], "short": r["title"].split("(")[0].strip(" :*"), "tier": m["tier"], "body": r["body"], "size": len(r["title"]) + len(r["body"])})
    def pack(nid, v, parent, kind):
        rs = sorted(by.get(nid, []), key=lambda x: (x["tier"], x["short"]))
        return {"id": nid, "title": v["title"], "parent": parent, "kind": kind, "legend": v.get("legend", ""), "toc": v.get("toc", ""), "budget": v.get("budget_chars"),
                "what": v.get("what", ""), "open": v.get("open", ""), "rules": rs, "used": sum(x["size"] for x in rs)}
    tree = [pack("reception", {"title": nodes["reception"]["title"], "legend": nodes["reception"]["legend"], "budget_chars": nodes["reception"].get("budget_chars")}, None, "room")]
    tree += [pack(k, v, v["parent"], "node") for k, v in nodes["nodes"].items()]
    tree += [pack("tool:" + k, v, "tools", "tool") for k, v in nodes.get("tools", {}).items()]
    full = len(open(ROOT + "/agent/home/bridge_rules.md", encoding="utf-8").read())
    groups = []
    gd = ROOT + "/agent/home/groups"
    if os.path.isdir(gd):
        groups = [{"file": f, "size": len(open(gd + "/" + f, encoding="utf-8").read())} for f in sorted(os.listdir(gd))]
    return {"tree": tree, "tiers": nodes["tiers"], "four_parts": nodes["four_parts"], "routes": nodes["routes"], "full_rules_chars": full,
            "injections": INJECTIONS, "group_files": groups, "legend_chars": len(cn.legend(nodes)), "lint": cn.lint()}


def rb_load():
    p = ROOT + "/agent/home/context/runbooks.json"
    return json.load(open(p, encoding="utf-8"))


def rb_save_one(d):
    """הוספה או עדכון של פקודה/סקריפט שמור (חדר הכלים). לא מוחקים: disabled=true מסתיר. נרשם מתי עודכן."""
    import tools_catalog
    j = rb_load()
    rid = re.sub(r"[^a-z0-9-]+", "-", str(d.get("id", "")).lower()).strip("-")
    if not rid:
        raise ValueError("חסר מזהה באנגלית (a-z, 0-9, מקף)")
    row = next((r for r in j["runbooks"] if r["id"] == rid), None)
    if row is None:
        row = {"id": rid}
        j["runbooks"].append(row)
    for k in ("title", "task", "command", "where", "notes"):
        if k in d:
            row[k] = str(d[k])[:3000]
    row["disabled"] = bool(d.get("disabled"))
    row["updated"] = time.strftime("%Y-%m-%d %H:%M")
    tmp = ROOT + "/agent/home/context/runbooks.json.tmp"
    json.dump(j, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    os.replace(tmp, ROOT + "/agent/home/context/runbooks.json")
    tools_catalog.build()
    return rid


def tools_overview():
    import tools_catalog
    d = tools_catalog.load_cat()
    return {"categories": d["categories"], "total": len(d["tools"]), "reception_chars": len(tools_catalog.reception_block()),
            "runbooks": rb_load()["runbooks"], "connections": [t for t in d["tools"] if t["kind"] == "connection"]}


def ctx_save_legend(d):
    import context_nodes as cn
    nodes = json.load(open(cn.NODES, encoding="utf-8"))
    nid = d["id"]
    if nid == "reception":
        tgt = nodes["reception"]
    elif nid.startswith("tool:"):
        tgt = nodes["tools"][nid[5:]]
    else:
        tgt = nodes["nodes"][nid]
    for k in ("legend", "toc", "title", "what", "open"):
        if k in d and d[k] is not None:
            tgt[k] = str(d[k])
    if d.get("budget"):
        tgt["budget_chars"] = int(d["budget"])
    tmp = cn.NODES + ".tmp"
    json.dump(nodes, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    os.replace(tmp, cn.NODES)


def ctx_move(d):
    import context_nodes as cn
    rmap = json.load(open(cn.MAP, encoding="utf-8"))
    m = rmap[d["key"]]
    if "node" in d:
        m["node"] = d["node"]
    if "tier" in d:
        m["tier"] = int(d["tier"])
    tmp = cn.MAP + ".tmp"
    json.dump(rmap, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, cn.MAP)



def state():
    n = notes()
    return {"current": current_voice(), "sentence": SENTENCE, "job": _job, "notes": n, "channels": CHANNELS,
            "voices": [{"name": v, "desc": d, "sample": os.path.exists(sample_path(v))} for v, d in VOICES]}


PAGE = r"""<!doctype html><html lang="he" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>עורף הכלים של הגשר</title>
<style>
:root{--bg:#f6f3ee;--card:#fff;--ink:#1f2933;--mut:#6b7280;--acc:#1f7a4d;--line:#e2ddd3;--warn:#b45309}
@media (prefers-color-scheme:dark){:root{--bg:#171a1c;--card:#22272a;--ink:#e8eaed;--mut:#9aa3ab;--acc:#5fc794;--line:#33393d;--warn:#f0b35a}}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 "Segoe UI",Arial,sans-serif}
header{background:var(--acc);color:#fff;padding:12px 18px;display:flex;gap:14px;align-items:center;flex-wrap:wrap}header h1{font-size:20px;margin:0}.tabs a{color:#fff;background:#fff3;border-radius:8px;padding:6px 14px;text-decoration:none;margin-inline-end:6px}.tabs a:hover{background:#fff5}
main{max-width:940px;margin:0 auto;padding:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin-bottom:14px}
textarea,input[type=text],select{box-sizing:border-box;font:inherit;padding:7px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink)}
textarea{width:100%}
button.b{background:var(--acc);color:#fff;border:0;border-radius:8px;padding:7px 14px;font:inherit;cursor:pointer}button.o{background:transparent;color:var(--acc);border:1px solid var(--acc);border-radius:8px;padding:5px 12px;font:inherit;cursor:pointer}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px}
.v{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:var(--card)}.v.cur{border-color:var(--acc);box-shadow:0 0 0 2px var(--acc) inset}.v.al{border-color:var(--warn)}
.v b{font-size:17px}.v small{color:var(--mut)}.v audio{width:100%;margin-top:6px}.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:6px}
.msg{color:var(--warn);margin-top:6px;min-height:1.2em;white-space:pre-wrap}progress{width:100%}.note{font-size:14px;min-height:42px;margin-top:6px}
.tag{font-size:12px;border-radius:10px;padding:0 8px;border:1px solid var(--line);color:var(--mut)}
</style></head><body>
<header><h1>🧰 עורף הכלים של הגשר</h1><nav class="tabs"><a href="#" onclick="location.hash='';location.reload();return false">🔊 קולות (ישן: הקריינות בדשבורד ← הגדרות ← קריינות)</a><a href="#ctx" onclick="location.hash='ctx';location.reload();return false">🗺️ מפת ההקשרים</a></nav><span id="st" style="margin-inline-start:auto;font-size:14px"></span></header>
<main id="m">טוען…</main>
<script>
const $=s=>document.querySelector(s),esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let S=null,saveT={};
function st(t,c){const e=$("#st");e.textContent=t;e.style.color=c||"#fff"}
async function api(p,body,blob){try{const r=await fetch(p,body===undefined?{}:{method:"POST",body:JSON.stringify(body)});if(!r.ok){let j={};try{j=await r.json()}catch(e){}throw new Error(j.error||("שגיאה "+r.status))}return blob?await r.blob():await r.json()}catch(e){st("❌ "+e.message,"#ffd0d0");throw e}}
async function load(redraw=true){S=await api("/api/voices");if(redraw)draw();else progress()}
function noteSave(name,val){clearTimeout(saveT[name]);st("לא נשמר","#ffe08a");saveT[name]=setTimeout(async()=>{await api("/api/notes",{voices:{[name]:val}});st("✅ נשמר "+new Date().toLocaleTimeString("he-IL"))},700)}
function draw(){const n=S.notes,a=n.alerts;
 $("#m").innerHTML=`<div class="card"><b>הקול הנוכחי של ההקראה (🛞 והודעות קול): ${esc(S.current)}</b>
 <div class="row"><button class="b" id="all">הכן את כל הדוגמאות החסרות</button><span id="prog"></span></div><progress id="pg" max="1" value="0" style="display:none"></progress><div class="msg" id="err"></div>
 <small>הכנת דוגמאות רצה ברקע בקצב איטי (מכסת גוגל בשכבה החינמית). אפשר להמשיך לעבוד בינתיים.</small></div>
 <div class="card" style="border-color:var(--warn)"><b>📣 התראה קולית על הודעה נכנסת</b> <span class="tag">לשימוש עתידי מהטלפון</span>
  <div class="row"><label>קול: <select id="avs">${S.voices.map(v=>`<option ${v.name===a.voice?"selected":""}>${v.name}</option>`).join("")}</select></label>
  <input type="text" id="atp" value="${esc(a.template)}" style="flex:1;min-width:260px"><small>{channel} = הערוץ</small></div>
  <div class="row">${S.channels.map(c=>`<label><input type="checkbox" data-c="${esc(c)}" ${a.channels.includes(c)?"checked":""}> ${esc(c)}</label>`).join(" ")}
   <label><input type="checkbox" id="ans" ${a.not_spam?"checked":""}> רק אם זה לא ספאם</label></div>
  <div class="row"><button class="o" id="aplay">▶ השמע דוגמה</button><button class="b" id="asave">שמור את ההתראה</button><audio id="aout" controls style="display:none"></audio></div></div>
 <div class="card"><b>📝 הערה כללית אליי</b> <small>(אני קורא אותה, כמו "הערה אליי" בעורך האוטומציות)</small><textarea id="gn" class="note" rows="2" placeholder="למשל: אני מחפש קול נשי, רגוע, לא מהיר מדי">${esc(n.general)}</textarea></div>
 <div class="card"><b>הקראה חופשית</b><textarea id="t" rows="3" placeholder="טקסט להקראה (משפט שלם עובד הכי טוב)">${esc(S.sentence)}</textarea>
 <div class="row"><input type="text" id="sty" placeholder="הנחיית סגנון (לא חובה), למשל: אמור בשמחה ובמהירות" style="flex:1;min-width:220px"><select id="vs">${S.voices.map(v=>`<option ${v.name===S.current?"selected":""}>${v.name}</option>`).join("")}</select><button class="b" id="say">▶ הקרא</button></div>
 <audio id="out" controls style="width:100%;margin-top:8px;display:none"></audio><div class="msg" id="e2"></div></div>
 <div class="grid">${S.voices.map(v=>`<div class="v ${v.name===S.current?"cur":""} ${v.name===a.voice?"al":""}"><b>${v.name}</b> <small>${esc(v.desc)}</small>
 ${v.sample?`<audio controls preload="none" src="/audio/${v.name}.wav"></audio>`:`<div class="row"><small>אין עדיין דוגמה</small> <button class="o" data-s="${v.name}">הכן עכשיו</button></div>`}
 <div class="row"><button class="${v.name===S.current?"b":"o"}" data-d="${v.name}">${v.name===S.current?"✔ קול ההקראה":"קבע כקול ההקראה"}</button>${v.name===a.voice?'<span class="tag">קול ההתראה</span>':""}</div>
 <textarea class="note" data-n="${v.name}" placeholder="הערה אליי על הקול הזה">${esc(n.voices[v.name]||"")}</textarea></div>`).join("")}</div>`;
 $("#all").onclick=async()=>{await api("/api/make_all",{});load(false)};
 $("#gn").oninput=e=>{clearTimeout(saveT.g);st("לא נשמר","#ffe08a");saveT.g=setTimeout(async()=>{await api("/api/notes",{general:e.target.value});st("✅ נשמר "+new Date().toLocaleTimeString("he-IL"))},700)};
 document.querySelectorAll("[data-n]").forEach(t=>t.oninput=()=>noteSave(t.dataset.n,t.value));
 document.querySelectorAll("[data-s]").forEach(b=>b.onclick=async()=>{b.textContent="⏳ מכין…";b.disabled=true;try{await api("/api/sample",{voice:b.dataset.s});load()}catch(e){b.textContent="נכשל, לנסות שוב";b.disabled=false}});
 document.querySelectorAll("[data-d]").forEach(b=>b.onclick=async()=>{await api("/api/default",{voice:b.dataset.d});st("✅ נשמר "+new Date().toLocaleTimeString("he-IL"));load()});
 const alert1=()=>({voice:$("#avs").value,template:$("#atp").value,channels:[...document.querySelectorAll("[data-c]")].filter(x=>x.checked).map(x=>x.dataset.c),not_spam:$("#ans").checked});
 $("#asave").onclick=async()=>{await api("/api/notes",{alerts:alert1()});st("✅ ההתראה נשמרה "+new Date().toLocaleTimeString("he-IL"));load()};
 $("#aplay").onclick=async()=>{const a=alert1();const ch=a.channels[0]||"וואטסאפ";$("#err").textContent="⏳ מכין…";try{const b=await api("/api/say",{voice:a.voice,text:a.template.replace("{channel}",ch)+(a.not_spam?"":""),style:""},true);const o=$("#aout");o.src=URL.createObjectURL(b);o.style.display="inline-block";o.play();$("#err").textContent=""}catch(e){$("#err").textContent=e.message}};
 $("#say").onclick=async()=>{$("#e2").textContent="⏳ מכין הקראה…";try{const b=await api("/api/say",{voice:$("#vs").value,text:$("#t").value,style:$("#sty").value},true);const o=$("#out");o.src=URL.createObjectURL(b);o.style.display="block";o.play();$("#e2").textContent=""}catch(e){$("#e2").textContent=e.message}};
 progress()}
function progress(){const j=S.job,pg=$("#pg");if(!pg)return;if(j.total){pg.style.display="block";pg.max=j.total;pg.value=j.done;$("#prog").textContent=`${j.done} מתוך ${j.total}`+(j.note?" · "+j.note:"")}
 if(j.errors&&j.errors.length)$("#err").textContent="שגיאות: "+j.errors.join(" | ")}
setInterval(async()=>{if(S&&S.job&&S.job.running){const was=S.voices.filter(v=>v.sample).length;S=await api("/api/voices");progress();const now=S.voices.filter(v=>v.sample).length;if(now!==was&&!document.activeElement.matches("textarea,input"))draw()}},4000);
if(location.hash!=="#ctx")load();
</script>
<script>CTX_SCRIPT</script></body></html>"""
CTX_JS = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "toolbox_ctx.js"), encoding="utf-8").read()
PAGE = PAGE.replace("CTX_SCRIPT", CTX_JS)


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, code=200, ctype="application/json; charset=utf-8"):
        b = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        p = urllib.parse.unquote(self.path.split("?")[0])
        if p == "/":
            return self._send(PAGE, ctype="text/html; charset=utf-8")
        if p == "/api/ctx/map":
            return self._send(json.dumps(ctx_map(), ensure_ascii=False))
        if p == "/api/ctx/tools":
            return self._send(json.dumps(tools_overview(), ensure_ascii=False))
        if p == "/api/ctx/assemble":
            import context_nodes as cn
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            names = [x for x in (q.get("nodes", [""])[0].split(",")) if x]
            txt = cn.assemble(names)
            return self._send(json.dumps({"text": txt, "size": len(txt)}, ensure_ascii=False))
        if p == "/api/voices":
            return self._send(json.dumps(state(), ensure_ascii=False))
        if p.startswith("/audio/") and p.endswith(".wav") and p[7:-4] in NAMES and os.path.exists(sample_path(p[7:-4])):
            return self._send(open(sample_path(p[7:-4]), "rb").read(), ctype="audio/wav")
        return self._send("", code=404)

    def do_POST(self):
        try:
            data = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8") or "{}")
            if self.path == "/api/make_all":
                make_all()
                return self._send('{"ok":true}')
            if self.path == "/api/sample":
                make_sample(data["voice"] if data.get("voice") in NAMES else "Kore")
                return self._send('{"ok":true}')
            if self.path == "/api/default":
                set_default(data.get("voice", ""))
                return self._send('{"ok":true}')
            if self.path == "/api/ctx/runbook":
                return self._send(json.dumps({"ok": True, "id": rb_save_one(data)}, ensure_ascii=False))
            if self.path == "/api/ctx/legend":
                ctx_save_legend(data)
                return self._send('{"ok":true}')
            if self.path == "/api/ctx/move":
                ctx_move(data)
                return self._send('{"ok":true}')
            if self.path == "/api/ctx/rule":
                import rules_keeper as rk
                r = rk.edit_rule(data["title"], data["body"], bool(data.get("intentional")), data.get("reason", ""))
                return self._send(json.dumps(r, ensure_ascii=False), code=200 if r.get("ok") else 409)
            if self.path == "/api/notes":
                save_notes(data)
                return self._send('{"ok":true}')
            if self.path == "/api/say":
                v = data.get("voice") if data.get("voice") in NAMES else current_voice()
                return self._send(wav_bytes(synth(v, (data.get("text") or "").strip()[:900], data.get("style", ""))), ctype="audio/wav")
        except Exception as e:  # noqa: BLE001
            return self._send(json.dumps({"error": str(e)}, ensure_ascii=False), code=400)
        return self._send("", code=404)


def main(argv):
    http.server.ThreadingHTTPServer.allow_reuse_address = False  # ב-Windows ברירת המחדל מאפשרת שני שרתים על אותו פורט; עדיף שייכשל בקול
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H)
    if "--no-open" not in argv:
        threading.Timer(0.8, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}/")).start()
    print(f"http://127.0.0.1:{PORT}/", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main(sys.argv[1:])
