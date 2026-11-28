"""עורף הכלים של הגשר (יקיר 28.11: "מנגנון עורף הכלים של הגשר, דומה לעורך האוטומציות, עם פונקציות משלו"). עמוד ניהול מקומי, לשונית לכל כלי.
כרגע: 🔊 מעבדת קולות להקראה של גמיני — כל 30 הקולות, דוגמה לכל קול (נשמרת ב-Y:/YB-bridge-memory/tts-voices), הקראה של טקסט חופשי עם הנחיית סגנון,
בחירת קול ברירת מחדל (agent/config.json: gemini_tts_voice) והכנת כל הדוגמאות בלחיצה אחת.

    python tools/pyenv.py run tools/toolbox_office.py [--no-open]        http://127.0.0.1:8797
לשוניות נוספות (התראות קוליות מהטלפון, ועוד) יתווספו כאן באותו מבנה: TABS."""
import base64
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
import http.server
import webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
import tts_engines as te  # noqa: E402

PORT = 8801  # 8797 תפוס ע"י compress_server.py, 8799 ע"י שירות אחר
CONFIG = ROOT + "/agent/config.json"
STORE = "Y:/YB-bridge-memory/tts-voices"
SENTENCE = "שלום יקיר, זו הודעת בדיקה של הגשר. מזג האוויר היום נעים, ויש עוד שלוש משימות פתוחות לבדיקה."
MODEL = "gemini-2.5-flash-preview-tts"
GAP = 7.5  # שניות בין בקשות (מכסת השכבה החינמית)
# 30 הקולות המובנים של גמיני, והאופי שלהם לפי התיעוד של גוגל (בעברית)
VOICES = [("Zephyr", "בהיר"), ("Puck", "עליז"), ("Charon", "אינפורמטיבי"), ("Kore", "תקיף"), ("Fenrir", "נלהב"), ("Leda", "צעיר"), ("Orus", "תקיף"),
          ("Aoede", "קליל"), ("Callirrhoe", "נינוח"), ("Autonoe", "בהיר"), ("Enceladus", "נושם"), ("Iapetus", "ברור"), ("Umbriel", "נינוח"),
          ("Algieba", "חלק"), ("Despina", "חלק"), ("Erinome", "ברור"), ("Algenib", "צרוד"), ("Rasalgethi", "אינפורמטיבי"), ("Laomedeia", "עליז"),
          ("Achernar", "רך"), ("Alnilam", "תקיף"), ("Schedar", "אחיד"), ("Gacrux", "בוגר"), ("Pulcherrima", "בולט"), ("Achird", "ידידותי"),
          ("Zubenelgenubi", "קז'ואל"), ("Vindemiatrix", "עדין"), ("Sadachbia", "ער"), ("Sadaltager", "בקי"), ("Sulafat", "חם")]
NAMES = [v for v, _ in VOICES]
_lock = threading.Lock()
_last = [0.0]
_job = {"running": False, "done": 0, "total": 0, "errors": []}


def current_voice():
    try:
        return json.load(open(CONFIG, encoding="utf-8")).get("gemini_tts_voice", "Kore")
    except (OSError, ValueError):
        return "Kore"


def set_default(voice):
    if voice not in NAMES:
        raise ValueError("קול לא מוכר")
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    cfg["gemini_tts_voice"] = voice
    tmp = CONFIG + ".tmp"
    json.dump(cfg, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG)
    return voice


def synth(voice, text, style=""):
    """wav של הטקסט בקול הנתון; הנחיית סגנון (למשל "אמור בשמחה") נכנסת לפני הטקסט. מכבד מרווח בין בקשות ומנסה שוב על 429."""
    key = te._key("gemini-tts.key")
    if not key:
        raise RuntimeError("אין מפתח gemini-tts.key")
    prompt = (style.strip() + ": " if style.strip() else "") + text
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    last = None
    for attempt in range(3):
        with _lock:
            wait = GAP - (time.time() - _last[0])
            if wait > 0:
                time.sleep(wait)
            _last[0] = time.time()
        try:
            raw = te._post(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
                           {"Content-Type": "application/json", "X-goog-api-key": key}, body, 90)
            return base64.b64decode(json.loads(raw)["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
        except urllib.error.HTTPError as e:
            last = e.code
            if e.code == 429:
                time.sleep(20 * (attempt + 1))
                continue
            raise RuntimeError(f"גמיני החזיר {e.code}" + (" (טקסט קצר מדי: להוסיף עוד מילים)" if e.code == 400 else ""))
    raise RuntimeError(f"חרגנו ממכסת גמיני ({last}); לנסות שוב בעוד דקה")


def wav_bytes(pcm):
    import io
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(pcm)
    return b.getvalue()


def sample_path(v):
    return f"{STORE}/{v}.wav"


def make_sample(v):
    os.makedirs(STORE, exist_ok=True)
    open(sample_path(v), "wb").write(wav_bytes(synth(v, SENTENCE)))


def make_all():
    if _job["running"]:
        return
    todo = [v for v in NAMES if not os.path.exists(sample_path(v))]
    _job.update(running=True, done=0, total=len(todo), errors=[])

    def run():
        for v in todo:
            try:
                make_sample(v)
            except Exception as e:  # noqa: BLE001
                _job["errors"].append(f"{v}: {e}")
            _job["done"] += 1
        _job["running"] = False
    threading.Thread(target=run, daemon=True).start()


def voices_state():
    cur = current_voice()
    return {"current": cur, "sentence": SENTENCE, "job": _job,
            "voices": [{"name": v, "desc": d, "sample": os.path.exists(sample_path(v))} for v, d in VOICES]}


PAGE = r"""<!doctype html><html lang="he" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>עורף הכלים של הגשר</title>
<style>
:root{--bg:#f6f3ee;--card:#fff;--ink:#1f2933;--mut:#6b7280;--acc:#1f7a4d;--line:#e2ddd3;--warn:#b45309}
@media (prefers-color-scheme:dark){:root{--bg:#171a1c;--card:#22272a;--ink:#e8eaed;--mut:#9aa3ab;--acc:#5fc794;--line:#33393d;--warn:#f0b35a}}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 "Segoe UI",Arial,sans-serif}
header{background:var(--acc);color:#fff;padding:12px 18px;display:flex;gap:14px;align-items:center;flex-wrap:wrap}header h1{font-size:20px;margin:0}
nav button{background:#fff3;color:#fff;border:0;border-radius:8px;padding:6px 14px;font:inherit;cursor:pointer}nav button.on{background:#fff;color:var(--acc)}
main{max-width:900px;margin:0 auto;padding:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin-bottom:14px}
textarea,input[type=text]{width:100%;box-sizing:border-box;font:inherit;padding:8px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink)}
button.b{background:var(--acc);color:#fff;border:0;border-radius:8px;padding:7px 14px;font:inherit;cursor:pointer}button.o{background:transparent;color:var(--acc);border:1px solid var(--acc);border-radius:8px;padding:5px 12px;font:inherit;cursor:pointer}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:10px}
.v{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:var(--card)}.v.cur{border-color:var(--acc);box-shadow:0 0 0 2px var(--acc) inset}
.v b{font-size:17px}.v small{color:var(--mut)}.v audio{width:100%;margin-top:6px}.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:6px}
.msg{color:var(--warn);margin-top:6px;min-height:1.2em}progress{width:100%}
</style></head><body>
<header><h1>🧰 עורף הכלים של הגשר</h1><nav id="tabs"></nav></header>
<main id="m"></main>
<script>
const TABS=[["voices","🔊 קולות הקראה (גמיני)"]];let S=null,cur="voices";
const $=s=>document.querySelector(s),esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
function tabs(){$("#tabs").innerHTML=TABS.map(([k,t])=>`<button data-k="${k}" class="${k===cur?"on":""}">${t}</button>`).join("");document.querySelectorAll("nav button").forEach(b=>b.onclick=()=>{cur=b.dataset.k;draw()})}
async function load(){S=await (await fetch("/api/voices")).json();draw()}
function draw(){tabs();if(cur==="voices")voices()}
function voices(){const j=S.job;
 $("#m").innerHTML=`<div class="card"><b>הקול הנוכחי של ההקראה: ${esc(S.current)}</b> <small>(🛞 והודעות קול של הגשר)</small>
 <div class="row"><button class="b" id="all">הכן את כל הדוגמאות החסרות</button><span id="prog"></span></div><progress id="pg" max="1" value="0" style="display:none"></progress><div class="msg" id="err"></div></div>
 <div class="card"><b>הקראה חופשית</b><textarea id="t" rows="3" placeholder="טקסט להקראה (משפט שלם עובד הכי טוב)">${esc(S.sentence)}</textarea>
 <div class="row"><input type="text" id="st" placeholder="הנחיית סגנון (לא חובה), למשל: אמור בשמחה ובמהירות" style="flex:1;min-width:220px"><select id="vs">${S.voices.map(v=>`<option ${v.name===S.current?"selected":""}>${v.name}</option>`).join("")}</select><button class="b" id="say">▶ הקרא</button></div>
 <audio id="out" controls style="width:100%;margin-top:8px;display:none"></audio><div class="msg" id="e2"></div></div>
 <div class="grid">${S.voices.map(v=>`<div class="v ${v.name===S.current?"cur":""}"><b>${v.name}</b> <small>${esc(v.desc)}</small>
 ${v.sample?`<audio controls preload="none" src="/audio/${v.name}.wav"></audio>`:`<div class="row"><button class="o" data-s="${v.name}">הכן דוגמה</button></div>`}
 <div class="row"><button class="${v.name===S.current?"b":"o"}" data-d="${v.name}">${v.name===S.current?"✔ הקול הנוכחי":"קבע כקול ברירת מחדל"}</button></div></div>`).join("")}</div>`;
 $("#all").onclick=async()=>{await fetch("/api/make_all",{method:"POST"});poll()};
 document.querySelectorAll("[data-s]").forEach(b=>b.onclick=async()=>{b.textContent="⏳ מכין…";const r=await fetch("/api/sample",{method:"POST",body:JSON.stringify({voice:b.dataset.s})});const j=await r.json();if(!r.ok)$("#err").textContent=j.error;load()});
 document.querySelectorAll("[data-d]").forEach(b=>b.onclick=async()=>{await fetch("/api/default",{method:"POST",body:JSON.stringify({voice:b.dataset.d})});load()});
 $("#say").onclick=async()=>{$("#e2").textContent="⏳ מכין הקראה…";const r=await fetch("/api/say",{method:"POST",body:JSON.stringify({voice:$("#vs").value,text:$("#t").value,style:$("#st").value})});
  if(!r.ok){$("#e2").textContent=(await r.json()).error;return}const u=URL.createObjectURL(await r.blob());const a=$("#out");a.src=u;a.style.display="block";a.play();$("#e2").textContent=""};
 if(j.running)poll();else showJob()}
function showJob(){const j=S.job;if(j.errors&&j.errors.length)$("#err").textContent="שגיאות: "+j.errors.join(" | ")}
async function poll(){const pg=$("#pg");pg.style.display="block";for(;;){S=await (await fetch("/api/voices")).json();const j=S.job;pg.max=j.total||1;pg.value=j.done;$("#prog").textContent=`${j.done} מתוך ${j.total}`;if(!j.running)break;await new Promise(r=>setTimeout(r,2500))}draw()}
load();
</script></body></html>"""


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
        if p == "/api/voices":
            return self._send(json.dumps(voices_state(), ensure_ascii=False))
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
