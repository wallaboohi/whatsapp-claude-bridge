// לשונית "קריינות" בדשבורד (יקיר 28.11): סדר עדיפויות של מנועי הקראה, האזנה וניסוי, בחירת קול, המריע, הקריינויות והיומן.
// הנתונים והפעולות: dash/narration_api.py (GET /narration/state, POST /narration/act). נטען אחרי app.js; משתמש ב-$, esc, L, base מהדף.
(function () {
  let S = null, busy = false;
  const root = () => document.getElementById("narrPane");
  const api = (path, opt) => fetch(base() + path, opt).then(r => r.json());
  const act = a => api("/narration/act", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(a) });
  const save = changes => act({ do: "save", changes }).then(() => load(true));
  const sel = (id, opts, cur, extra = "") => `<select class="btn small sel" id="${id}" ${extra}>${opts.map(([v, t]) => `<option value="${esc(v)}"${String(v) === String(cur) ? " selected" : ""}>${esc(t)}</option>`).join("")}</select>`;

  async function load(quiet) {
    if (!root()) return;
    if (!quiet) root().innerHTML = '<p class="note tight">…</p>';
    try { S = await api("/narration/state"); } catch (e) { S = { error: String(e) }; }
    render();
  }

  function engineRow(e, i, n) {
    const chip = !e.has_key ? `<span class="note tight" style="color:#b45309">חסר מפתח · <a href="${esc(e.signup)}" target="_blank" rel="noopener">הרשמה</a> · הקובץ המקומי: secrets</span>`
      : e.id === "gemini" ? `<span class="note tight">נוצלו היום: ${e.used_today}</span>` : e.used_today ? `<span class="note tight">נוצלו היום: ${e.used_today}</span>` : "";
    const models = e.id === "gemini" ? `<div class="note tight" style="margin-inline-start:34px">דגמים לפי סדר: ${S.gemini_models.map(m => `${m.blocked_until ? "⛔" : "✅"} ${esc(m.id.replace("gemini-", "").replace("-tts", "").replace("-preview", ""))}${m.blocked_until ? " (חסום עד " + m.blocked_until + ")" : ""}`).join(" · ")}</div>` : "";
    return `<li class="item" style="list-style:none;padding:6px 8px" data-eng="${e.id}">
      <div class="row tight" style="align-items:center;gap:6px;flex-wrap:wrap">
        <b style="min-width:20px">${i + 1}</b>
        <button class="btn small" data-up="${e.id}"${i === 0 ? " disabled" : ""} aria-label="העלה">▲</button>
        <button class="btn small" data-down="${e.id}"${i === n - 1 ? " disabled" : ""} aria-label="הורד">▼</button>
        <label><input type="checkbox" data-en="${e.id}"${e.enabled ? " checked" : ""}> ${esc(e.label)}</label>
        ${e.voices.length ? sel("v-" + e.id, e.voices.map(v => [v.id, v.label]), e.voice, `data-voice="${e.id}"`) : ""}
        ${chip}
      </div>${models}</li>`;
  }

  function render() {
    const R = root();
    if (!R) return;
    if (!S || S.error) { R.innerHTML = `<p class="note">שגיאה בטעינת הקריינות: ${esc(S && S.error)}</p>`; return; }
    const byId = Object.fromEntries(S.engines.map(e => [e.id, e]));
    const A = S.announcer, ann = A.announce || {};
    const now = S.now || {};
    const engOpts = [["", "אוטומטי (לפי סדר העדיפויות)"], ...S.engines.map(e => [e.id, e.label])];
    R.innerHTML = `
    <details class="item set-sec" open><summary><strong>🔊 סדר עדיפויות של הקול</strong></summary>
      <p class="note tight">ההקראה מנסה מהראשון למטה. כשמנוע נכשל או נגמרה לו המכסה היא עוברת לבא אחריו. מנוע שחסר לו מפתח מדולג עד שיתווסף.</p>
      <ol style="padding:0;margin:0;display:grid;gap:4px">${S.order.map((id, i) => engineRow(byId[id], i, S.order.length)).join("")}</ol>
      <p class="note tight">בפועל עכשיו: ${S.effective_order.map(id => esc(byId[id].label.split(" (")[0].split(":")[0])).join(" ← ")}</p>
    </details>

    <details class="item set-sec" open><summary><strong>🎧 האזנה וניסוי</strong></summary>
      <textarea id="nTestText" rows="2" style="width:100%" aria-label="טקסט לניסוי">יקיר, יש לך שני מיילים חדשים בג'ימייל הפרטי, והודעת ווצאפ חשובה אחת ממתינה.</textarea>
      <div class="row tight" style="gap:6px;flex-wrap:wrap;align-items:center">
        ${sel("nTestEng", engOpts, "")}
        <span id="nTestVoiceBox"></span>
        <label>עוצמה בטלפון <input type="number" id="nTestVol" min="0" max="15" value="${A.volume}" style="width:56px"></label>
        <button class="btn small primary" id="nTestPc">▶ נגן כאן</button>
        <button class="btn small" id="nTestPhone">📱 נגן בטלפון</button>
      </div>
      <audio id="nAudio" controls style="width:100%;margin-top:6px" hidden></audio>
      <p class="note tight" id="nTestMsg">בטקסט אפשר להשתמש במשתנים: ${S.variables.map(v => "<code>{" + v + "}</code>").join(" ")} (יוחלפו בערכים של הרגע).</p>
    </details>

    <details class="item set-sec" open><summary><strong>📣 המריע בטלפון</strong></summary>
      <div class="row tight" style="gap:10px;flex-wrap:wrap;align-items:center">
        <label><input type="checkbox" id="aEn"${A.enabled ? " checked" : ""}> פעיל</label>
        <label>עוצמה (0–15) <input type="number" id="aVol" min="0" max="15" value="${A.volume}" style="width:56px"></label>
        <label>לא יותר מפעם ב-<input type="number" id="aInt" min="1" value="${A.min_interval_min}" style="width:56px"> דקות</label>
        <label>שעות שקט <input id="aQuiet" value="${esc(A.quiet)}" style="width:100px" placeholder="23:00-07:00"></label>
      </div>
      <div class="row tight" style="gap:10px;flex-wrap:wrap">
        ${[["mail_personal", "מייל פרטי"], ["mail_work", "מייל עבודה"], ["whatsapp_important", "ווצאפ מאנשים חשובים"], ["whatsapp_keywords", "ווצאפ עם מילת מפתח או אזכור"], ["alerts", "התראות מההקלטות"], ["sms", "SMS"]]
          .map(([k, t]) => `<label><input type="checkbox" data-ann="${k}"${ann[k] ? " checked" : ""}> ${t}</label>`).join("")}
      </div>
      <div class="row tight" style="gap:10px;flex-wrap:wrap">
        <label>מילות מפתח (מופרדות בפסיק) <input id="aKw" value="${esc((A.keywords || []).join(", "))}" style="width:260px"></label>
        <label>שמות שמזכירים אותך <input id="aNames" value="${esc((A.mention_names || []).join(", "))}" style="width:180px"></label>
      </div>
      <p class="note tight">נספר רק מה שחדש ועוד לא נפתח: במייל, מה שעדיין לא נקרא בתיבה; בווצאפ, הודעה שעוד לא ענית עליה בצ'אט שלה. בשעות שקט אין הכרזה, והדחוף עובר בצלצול הרגיל של הטלפון. אנשים חשובים נקראים ממאגר הזהויות.</p>
      <div class="row tight" style="gap:6px;flex-wrap:wrap">
        <button class="btn small" id="aSave">💾 שמור</button>
        <button class="btn small" id="aNow">❓ מה חדש עכשיו</button>
        <button class="btn small" id="aGo">📣 הכרז עכשיו</button>
      </div>
      <p class="note tight" id="aMsg">${now.error ? esc(now.error) : now.would_say ? "הייתי אומר: " + esc(now.would_say) : "אין כרגע חדש שלא נפתח."}${now.quiet_now ? " (עכשיו שעות שקט)" : ""}</p>
    </details>

    <details class="item set-sec"><summary><strong>🗂️ קריינויות</strong> <span class="note tight">כל קריינות היא כלי: אחרי ההפעלה הראשונה נוצרת לה פעולה בארגז</span></summary>
      ${Object.entries(S.narrations).map(([id, n]) => `<div class="item" data-nid="${esc(id)}" style="padding:6px 8px;display:grid;gap:4px">
        <div class="row tight" style="gap:8px;flex-wrap:wrap;align-items:center"><b>${esc(n.title)}</b> <code>${esc(id)}</code>
          <label><input type="checkbox" data-nen${n.enabled ? " checked" : ""}> פעילה</label>
          <button class="btn small" data-nrun>▶ הפעל בטלפון</button></div>
        ${n.kind === "dynamic" ? '<span class="note tight">הטקסט נבנה מההודעות החדשות (ראה "המריע").</span>'
          : `<textarea rows="2" data-ntpl style="width:100%">${esc(n.template)}</textarea><div class="row tight"><button class="btn small" data-nsave>💾 שמור</button></div>`}</div>`).join("")}
      <div class="item" style="padding:6px 8px;display:grid;gap:4px"><b>➕ קריינות חדשה</b>
        <div class="row tight" style="gap:6px;flex-wrap:wrap"><input id="nnId" placeholder="מזהה באנגלית (morning)" style="width:160px"><input id="nnTitle" placeholder="שם בעברית" style="width:180px"></div>
        <textarea id="nnTpl" rows="2" style="width:100%" placeholder="הטקסט, למשל: בוקר טוב יקיר, היום יום {weekday}, {date}."></textarea>
        <div class="row tight"><button class="btn small primary" id="nnAdd">➕ הוסף</button><span class="note tight" id="nnMsg"></span></div></div>
    </details>

    <details class="item set-sec"><summary><strong>📜 יומן הקראות</strong></summary>
      ${S.history.length ? `<ul style="padding:0;margin:0;list-style:none;display:grid;gap:3px">${S.history.map(h => `<li class="note tight">${esc(h.at.replace("T", " ").slice(5, 16))} · <b>${esc(h.id)}</b> · ${esc(h.engine)}${h.where ? " · " + esc(h.where) : ""}${h.ok ? "" : " ⚠"} — ${esc(h.text.slice(0, 90))}</li>`).join("")}</ul>` : '<p class="note tight">עוד אין הקראות.</p>'}
    </details>

    <details class="item set-sec"><summary><strong>🔑 ספקים נוספים</strong></summary>
      <p class="note tight">כל ספק מופעל אוטומטית כשהמפתח שלו נשמר בקובץ מקומי בתיקיית secrets של הגשר (לא נשלח לשום מקום). מוסרים את המפתח ל-Claude והוא שומר אותו.</p>
      ${S.engines.filter(e => e.needs_key && e.signup).map(e => `<div class="note tight">${e.has_key ? "✅" : "⬜"} ${esc(e.label)} · <a href="${esc(e.signup)}" target="_blank" rel="noopener">דף הרשמה</a></div>`).join("")}
    </details>`;
    fillTestVoice();
  }

  function fillTestVoice() {
    const e = document.getElementById("nTestEng"), box = document.getElementById("nTestVoiceBox");
    if (!e || !box) return;
    const eng = S.engines.find(x => x.id === e.value);
    box.innerHTML = eng && eng.voices.length ? sel("nTestVoice", [["", "הקול שנבחר"], ...eng.voices.map(v => [v.id, v.label])], "") : "";
  }

  async function play(where) {
    const msg = document.getElementById("nTestMsg"), text = document.getElementById("nTestText").value;
    msg.textContent = "מכין הקראה…";
    const v = document.getElementById("nTestVoice");
    const r = await act({ do: "test", text, engine: document.getElementById("nTestEng").value, voice: v ? v.value : "", where, volume: Number(document.getElementById("nTestVol").value) });
    if (!r.ok) { msg.textContent = "שגיאה: " + (r.error || "?"); return; }
    msg.textContent = `הושמע במנוע: ${r.engine}${where === "phone" ? (r.phone ? " · נשלח לטלפון" : " · ההשמעה בטלפון נכשלה") : ""} — "${r.text}"`;
    if (where !== "phone") { const a = document.getElementById("nAudio"); a.hidden = false; a.src = base() + "/narration/audio?f=test&t=" + Date.now(); a.play().catch(() => {}); }
  }

  document.addEventListener("click", async e => {
    const R = root();
    if (!R || !R.contains(e.target)) return;
    const t = e.target.closest("button");
    if (!t) return;
    const up = t.dataset.up, down = t.dataset.down;
    if (up || down) {
      const id = up || down, o = S.order.slice(), i = o.indexOf(id), j = i + (up ? -1 : 1);
      if (j < 0 || j >= o.length) return;
      [o[i], o[j]] = [o[j], o[i]];
      return save({ order: o });
    }
    if (t.id === "nTestPc") return play("pc");
    if (t.id === "nTestPhone") return play("phone");
    if (t.id === "aSave") {
      const g = id => document.getElementById(id), ann = {};
      R.querySelectorAll("[data-ann]").forEach(c => ann[c.dataset.ann] = c.checked);
      const list = s => s.split(/[,\n]/).map(x => x.trim()).filter(Boolean);
      await save({ enabled: g("aEn").checked, volume: Number(g("aVol").value), min_interval_min: Number(g("aInt").value), quiet: g("aQuiet").value.trim(), announce: ann, keywords: list(g("aKw").value), mention_names: list(g("aNames").value) });
      document.getElementById("aMsg").textContent = "נשמר.";
      return;
    }
    if (t.id === "aNow") { document.getElementById("aMsg").textContent = "בודק…"; return load(true); }
    if (t.id === "aGo") {
      document.getElementById("aMsg").textContent = "מכריז…";
      const r = await act({ do: "announce_now", force: true });
      document.getElementById("aMsg").textContent = r.ok ? `הוכרז (${r.engine}): ${r.text}` : "לא הוכרז: " + (r.why || r.error || "?");
      return;
    }
    const card = t.closest("[data-nid]");
    if (card && t.hasAttribute("data-nrun")) {
      t.textContent = "…";
      const r = await act({ do: "run_narration", id: card.dataset.nid });
      t.textContent = r.ok ? "✅ הושמע" : "⚠ " + (r.why || r.error || "נכשל");
      return;
    }
    if (card && t.hasAttribute("data-nsave")) {
      const r = await act({ do: "narration_save", id: card.dataset.nid, template: card.querySelector("[data-ntpl]").value });
      t.textContent = r.ok ? "✅ נשמר" : "⚠ " + r.error;
      return;
    }
    if (t.id === "nnAdd") {
      const r = await act({ do: "narration_save", id: document.getElementById("nnId").value, title: document.getElementById("nnTitle").value, template: document.getElementById("nnTpl").value });
      if (r.ok) return load(true);
      document.getElementById("nnMsg").textContent = "⚠ " + r.error;
    }
  });

  document.addEventListener("change", e => {
    const R = root();
    if (!R || !R.contains(e.target)) return;
    const t = e.target;
    if (t.dataset.en) {
      const dis = new Set(S.engines.filter(x => !x.enabled).map(x => x.id));
      t.checked ? dis.delete(t.dataset.en) : dis.add(t.dataset.en);
      return save({ disabled: [...dis] });
    }
    if (t.dataset.voice) return save({ voices: { [t.dataset.voice]: t.value } });
    if (t.id === "nTestEng") return fillTestVoice();
    const card = t.closest("[data-nid]");
    if (card && t.hasAttribute("data-nen")) return act({ do: "narration_save", id: card.dataset.nid, enabled: t.checked });
  });

  window.narrLoad = load;
  window.toolsLoad = async function () {
    const box = document.getElementById("toolsPane");
    if (!box) return;
    const f = document.getElementById("toolsFrame");
    if (f && f.src) return;
    box.querySelector(".note").textContent = "מפעיל את עורף הכלים…";
    const r = await api("/tools/open", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    if (!r.ok) { box.querySelector(".note").textContent = "שגיאה: " + (r.error || "?"); return; }
    box.querySelector(".note").innerHTML = `עורף הכלים: מפת ההקשרים, חדר הכלים והפעולות, הקולות וההערות. <a href="${esc(r.url)}" target="_blank" rel="noopener">↗ בחלון נפרד</a>`;
    f.src = r.url;
    f.hidden = false;
  };
})();
