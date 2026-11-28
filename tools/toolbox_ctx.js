/* מפת ההקשרים של הגשר (לשונית בעורף הכלים). עץ חדרים ומסדרונות + כרטיסי כלים + סוגי ההזרקה; לחיצה על צומת פותחת מקרא וכללים לעריכה (בסגנון עורך האוטומציות, בלי מראת ווצאפ).
   שמירת כלל עוברת בדיקת שימור מונחים קשיחים בשרת (rules_keeper.edit_rule). */
(function(){
if(location.hash!=="#ctx")return;
const $=s=>document.querySelector(s),esc=s=>String(s==null?"":s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let M=null,SEL="reception",OPEN={},ASM=null;
const TIERN={0:"חוקה",1:"בסיס",2:"תחום",3:"מסדרון"};
function st(t,c){const e=$("#st");e.textContent=t;e.style.color=c||"#fff"}
async function call(p,b){const r=await fetch(p,b===undefined?{}:{method:"POST",body:JSON.stringify(b)});let j={};try{j=await r.json()}catch(e){}if(!r.ok&&!j.lost&&!j.error)throw new Error("שגיאה "+r.status);return {ok:r.ok,j}}
async function load(){const r=await call("/api/ctx/map");M=r.j;draw()}
function byId(id){return M.tree.find(x=>x.id===id)}
function kids(id){return M.tree.filter(x=>x.parent===id)}
function node(n,d){const k=kids(n.id);const sel=n.id===SEL;const open=OPEN[n.id]!==false;
 const bad=n.budget&&n.used>n.budget;
 return `<div class="tn ${sel?"sel":""}" style="margin-inline-start:${d*16}px" data-id="${esc(n.id)}"><span class="tg" data-t="${esc(n.id)}">${k.length?(open?"▾":"▸"):"•"}</span> <b>${esc(n.title)}</b> <small class="${bad?"bad":""}">${n.rules.length} כללים · ${n.used} תווים${n.budget?" / "+n.budget:""}</small></div>`+(open?k.map(c=>node(c,d+1)).join(""):"")}
function draw(){
 const full=M.full_rules_chars,rec=M.tree.filter(x=>x.id==="reception")[0];
 $("#m").innerHTML=`<style>
 .wrap{display:grid;grid-template-columns:minmax(280px,360px) 1fr;gap:14px}@media(max-width:860px){.wrap{grid-template-columns:1fr}}
 .tn{padding:5px 8px;border-radius:8px;cursor:pointer;border:1px solid transparent}.tn:hover{background:#1f7a4d18}.tn.sel{background:#1f7a4d2a;border-color:var(--acc)}
 .tg{display:inline-block;width:16px;color:var(--acc)}.bad{color:#b91c1c}.pin{background:#fde68a55;border:1px solid #e6a700;border-radius:8px;padding:2px 8px;font-size:12px}
 .rule{border:1px solid var(--line);border-radius:10px;padding:10px;margin-bottom:10px;background:var(--card)}.rule textarea{min-height:110px;margin-top:6px}
 .t0{border-inline-start:5px solid #b91c1c}.t1{border-inline-start:5px solid #e6a700}.t2{border-inline-start:5px solid #3b82f6}.t3{border-inline-start:5px solid var(--acc)}
 table.inj{width:100%;border-collapse:collapse;font-size:14px}table.inj td,table.inj th{border-bottom:1px solid var(--line);padding:5px 8px;text-align:start;vertical-align:top}
 .sm{font-size:13px;color:var(--mut)}.er{color:#b91c1c;white-space:pre-wrap}
 </style>
 <div class="card"><b>המפה של מה שמוזרק לספק</b> <small class="sm">· הקובץ המלא היום: ${full} תווים · מקרא חדר הקבלה: ${M.legend_chars} · ${M.lint.length?`<span class="bad">${M.lint.length} ממצאים: ${esc(M.lint.slice(0,3).join(" | "))}</span>`:"אין ממצאי בדיקה"}</small>
 <div class="sm">עליונות: ${Object.entries(M.tiers).map(([k,v])=>`<b>${k}</b> ${esc(v)}`).join(" · ")}</div></div>
 <div class="wrap"><div><div class="card">${M.tree.filter(x=>x.parent===null).map(n=>node(n,0)).join("")}<div class="sm" style="margin-top:8px">צומת הוא חדר או מסדרון או כרטיס כלי. כרטיס כלי נטען רק כשהבקשה דורשת את הכלי.</div></div>
 <div class="card"><b>סוגי ההזרקה</b><table class="inj"><tr><th>מה</th><th>מתי</th><th>מקור בקוד</th></tr>${M.injections.map(i=>`<tr><td>${esc(i.name)} ${i.pinned?'<span class="pin">קבוע</span>':""}<div class="sm">${esc(i.kind)}${i.note?" · "+esc(i.note):""}</div></td><td>${esc(i.when)}</td><td class="sm">${esc(i.where)}</td></tr>`).join("")}
 ${M.group_files.map(g=>`<tr><td>קובץ קבוצה: ${esc(g.file)}</td><td>לפי הקבוצה</td><td class="sm">${g.size} תווים</td></tr>`).join("")}</table></div></div>
 <div id="det"></div></div>`;
 document.querySelectorAll(".tn").forEach(e=>e.onclick=ev=>{if(ev.target.classList.contains("tg")){OPEN[e.dataset.id]=OPEN[e.dataset.id]===false;draw();return}SEL=e.dataset.id;ASM=null;draw()});
 detail()}
/* חדר הכלים: סקירת הקטלוג, החיבורים, והפקודות והסקריפטים השמורים (נערכים ונשמרים כאן; "לא מוחקים": הסתרה בלבד) */
async function toolsRoom(){const r=await call("/api/ctx/tools");const T=r.j;
 $("#rl").innerHTML=`<div class="card"><b>הקטלוג שהספק מקבל מההתחלה</b> <small class="sm">· ${T.total} כלים וחיבורים ופקודות · בלוק חדר הקבלה: ${T.reception_chars} תווים (שמות בלבד, לפי קטגוריה)</small>
  <table class="inj"><tr><th>קטגוריה</th><th>כמות</th></tr>${Object.entries(T.categories).filter(([k,v])=>v.count).map(([k,v])=>`<tr><td><b>${esc(k)}</b> · ${esc(v.title)}</td><td>${v.count}</td></tr>`).join("")}</table></div>
  <div class="card"><b>חיבורים</b> <small class="sm">(מחשבים, טלפון, מנהרות; נקראים אוטומטית מ-ssh config ומכלי הטלפון)</small>
  <table class="inj">${T.connections.map(c=>`<tr><td><b>${esc(c.id)}</b><div class="sm">${esc(c.desc)}</div></td><td class="sm">${esc(c.call)}</td></tr>`).join("")}</table></div>
  <div class="card"><b>פקודות וסקריפטים שמורים למשימות</b> <small class="sm">(עריכה ושמירה כאן; שמוליק מעדכן כשהקוד משתנה)</small><div id="rbs"></div>
  <details><summary><b>＋ הוסף פקודה חדשה</b></summary><div class="rule"><label class="sm">מזהה באנגלית (a-z, מקף)</label><input type="text" id="nid" style="width:100%">
  <label class="sm">כותרת</label><input type="text" id="nti" style="width:100%"><label class="sm">למה / לאיזו משימה</label><input type="text" id="nta" style="width:100%">
  <label class="sm">הפקודה</label><textarea id="nco"></textarea><label class="sm">איפה (מחשב, קובץ)</label><input type="text" id="nwh" style="width:100%"><label class="sm">הערות</label><textarea id="nno"></textarea>
  <div class="row"><button class="b" id="nsv">שמור פקודה</button></div><div class="msg er" id="ner"></div></div></details></div>`;
 $("#rbs").innerHTML=T.runbooks.map((b,i)=>`<div class="rule ${b.disabled?"":"t3"}" data-i="${i}"><div class="row"><b>${esc(b.title)}</b><small class="sm">${esc(b.id)}${b.updated?" · עודכן "+esc(b.updated):""}</small><label class="sm"><input type="checkbox" class="dis" ${b.disabled?"checked":""}> מוסתר</label></div>
  <label class="sm">למה / לאיזו משימה</label><input type="text" class="ta" value="${esc(b.task)}" style="width:100%"><label class="sm">הפקודה</label><textarea class="co">${esc(b.command)}</textarea>
  <label class="sm">איפה</label><input type="text" class="wh" value="${esc(b.where)}" style="width:100%"><label class="sm">הערות</label><textarea class="no">${esc(b.notes)}</textarea><div class="row"><button class="b sv">שמור</button></div></div>`).join("");
 document.querySelectorAll("#rbs .rule").forEach(el=>{const b=T.runbooks[+el.dataset.i];el.querySelector(".sv").onclick=async()=>{await call("/api/ctx/runbook",{id:b.id,title:b.title,task:el.querySelector(".ta").value,command:el.querySelector(".co").value,where:el.querySelector(".wh").value,notes:el.querySelector(".no").value,disabled:el.querySelector(".dis").checked});st("✅ נשמר "+new Date().toLocaleTimeString("he-IL"));await load()}});
 $("#nsv").onclick=async()=>{try{await call("/api/ctx/runbook",{id:$("#nid").value,title:$("#nti").value,task:$("#nta").value,command:$("#nco").value,where:$("#nwh").value,notes:$("#nno").value});st("✅ נוספה");await load()}catch(e){$("#ner").textContent=e.message}}}
async function detail(){const n=byId(SEL);if(!n){return}
 const nodeIds=["reception",...M.tree.filter(x=>x.kind==="node").map(x=>x.id),...M.tree.filter(x=>x.kind==="tool").map(x=>x.id)];
 const A=await call("/api/ctx/assemble?nodes="+encodeURIComponent(n.id==="reception"?"":n.id));ASM=A.j;
 $("#det").innerHTML=`<div class="card"><h3 style="margin:0 0 6px">${esc(n.title)} <small class="sm">(${n.kind==="room"?"חדר קבלה":n.kind==="tool"?"כרטיס כלי":"מסדרון"} · ${esc(n.id)})</small></h3>
 <label class="sm">מקרא: מה מאחורי הדלת ומתי נכנסים (נטען לספק מההתחלה, בלי כללים)</label><textarea id="lg" rows="3" style="width:100%">${esc(n.legend)}</textarea>
 ${n.kind==="tool"?`<label class="sm">מה הכלי</label><input type="text" id="wh" value="${esc(n.what)}" style="width:100%"><label class="sm">איך פותחים את ההקשר</label><input type="text" id="op" value="${esc(n.open)}" style="width:100%">`:""}
 <div class="row"><label class="sm">תוכן עניינים של החדר (קבצים, כלים, הקשרים): <input type="text" id="tc" value="${esc(n.toc||"")}" style="min-width:320px"></label>
 <label class="sm">תקציב (תווים): <input type="text" id="bd" value="${n.budget||""}" style="width:90px"></label><button class="b" id="svl">שמור מקרא</button></div>
 <div class="sm">שימוש כרגע: ${n.used} תווים בכללים. מה שהספק מקבל כשנכנס לכאן (כולל חדר הקבלה): <b>${A.j.size}</b> תווים (${Math.round(A.j.size/M.full_rules_chars*100)}% מהקובץ המלא) <a href="#ctx" id="shw">הצג את הטקסט המוזרק</a></div><div id="asm" style="display:none"><textarea readonly rows="12" style="width:100%">${esc(A.j.text)}</textarea></div><div class="msg er" id="e1"></div></div>
 <div id="rl">${n.rules.length?"":'<div class="card sm">אין כללים משויכים לצומת הזה.</div>'}</div>`;
 $("#shw").onclick=e=>{e.preventDefault();const a=$("#asm");a.style.display=a.style.display==="none"?"block":"none"};
 $("#svl").onclick=async()=>{const b={id:n.id,legend:$("#lg").value,toc:$("#tc").value,budget:$("#bd").value};if(n.kind==="tool"){b.what=$("#wh").value;b.open=$("#op").value}
  try{await call("/api/ctx/legend",b);st("✅ המקרא נשמר "+new Date().toLocaleTimeString("he-IL"));await load()}catch(e){$("#e1").textContent=e.message}};
 if(n.id==="tools-room"){await toolsRoom();return}
 $("#rl").innerHTML=n.rules.map((r,i)=>`<div class="rule t${r.tier}" data-i="${i}"><div class="row"><b>${esc(r.short)}</b><small class="sm">${r.size} תווים</small>
  <label class="sm">שכבה <select class="tr">${[0,1,2,3].map(t=>`<option value="${t}" ${t===r.tier?"selected":""}>${t} ${TIERN[t]}</option>`).join("")}</select></label>
  <label class="sm">צומת <select class="nd">${nodeIds.map(x=>`<option ${x===n.id?"selected":""}>${esc(x)}</option>`).join("")}</select></label></div>
  <div class="sm">${esc(r.title)}</div><textarea class="bd">${esc(r.body)}</textarea>
  <div class="row"><button class="b sv">שמור נוסח הכלל</button><button class="o mv">העבר שיוך (צומת/שכבה)</button><label class="sm"><input type="checkbox" class="it"> הסרה מכוונת של מונחים (אם נחסם)</label></div><div class="msg er"></div></div>`).join("");
 document.querySelectorAll("#rl .rule").forEach(el=>{const r=n.rules[+el.dataset.i],er=el.querySelector(".er");
  el.querySelector(".sv").onclick=async()=>{er.textContent="";const x=await call("/api/ctx/rule",{title:r.title,body:el.querySelector(".bd").value,intentional:el.querySelector(".it").checked});
   if(x.ok){st("✅ הכלל נשמר (גיבוי ב-_recycle) "+new Date().toLocaleTimeString("he-IL"));await load()}else er.textContent=(x.j.error||"נחסם")+(x.j.lost?"\nמונחים שנעלמו: "+x.j.lost.join(" · ")+"\nאם ההסרה מכוונת, סמן 'הסרה מכוונת' ושמור שוב.":"")};
  el.querySelector(".mv").onclick=async()=>{await call("/api/ctx/move",{key:r.key,node:el.querySelector(".nd").value,tier:el.querySelector(".tr").value});st("✅ השיוך נשמר");await load()}})}
load();
})();
