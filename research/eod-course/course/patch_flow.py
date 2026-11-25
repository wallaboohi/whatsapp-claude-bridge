import io
p='index.html'; s=io.open(p,encoding='utf-8').read()
if 'id="flow"' in s: raise SystemExit('already')
css='''
    html,body{max-width:100%;overflow-x:hidden}
    .wrap,.card,.q,details,figure,.kpi,.grid2,.g-stages{min-width:0;max-width:100%}
    .wrap{overflow-wrap:anywhere}
    img,video,svg{max-width:100%;height:auto}
    pre{max-width:100%;overflow-x:auto;white-space:pre-wrap}
    .tblwrap{overflow-x:auto;max-width:100%}
    .stepper{display:flex;gap:8px;margin:10px 0;flex-wrap:wrap}
    .stepper .st{flex:1 1 140px;padding:10px;border-radius:12px;text-align:center;background:#142235;border:1px solid #32506d;font-weight:700;color:var(--muted)}
    .stepper .st.on{background:#1d4ed8;border-color:#2b63f3;color:#fff}
    .stepper .st.done{background:#14532d;border-color:#34d399;color:#d1fae5}
    .ltabs{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:8px;margin:10px 0}
    .ltabs button.on{background:#1d4ed8;border-color:#7dd3fc}
    .chlist{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0}
    .chlist button{width:auto;padding:6px 12px;font-size:.9rem;background:#22364b;border-color:#35506f;font-weight:400}
    .chlist button.on{background:#1d4ed8;border-color:#7dd3fc;font-weight:700}
    .chlist button.read::after{content:" ✓";color:#34d399}
    .chapter{background:#142235;border:1px solid #32506d;border-radius:14px;padding:14px 16px;margin:10px 0;line-height:1.7}
    .chapter h3{font-size:1.15rem;color:var(--accent);margin-top:0}
    .chapter ul,.chapter ol{padding-inline-start:22px}
    .lnav{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px}
'''
s=s.replace('  </style>',css+'  </style>',1)
html='''  <div class="card" id="flow"><h2>🧭 מסלול הקורס</h2>
    <div class="stepper"><div class="st on" id="stp1">1 · 📚 חומר לימוד EOD 1+2+3</div><div class="st" id="stp2">2 · 🎮 מבחן</div></div>
    <div id="learn">
      <p class="muted">קוראים את הפרקים של כל שלב לפי הסדר (EOD 1, אחר כך 2 ו-3). בסוף הלימוד עוברים למבחן.</p>
      <div class="ltabs" id="ltabs"></div>
      <div id="lprog" class="g-bar"><i></i></div>
      <div class="chlist" id="chlist"></div>
      <div id="lbody"></div>
      <div class="lnav"><button class="secondary" id="lprev">➜ הקודם</button><button id="lnext">הבא ⬅</button></div>
      <button class="good" id="toExam" style="margin-top:12px">🎮 סיימתי ללמוד — למבחן</button>
    </div>
  </div>
'''
s=s.replace('  <div class="card game" id="game">',html+'  <div class="card game hidden" id="game"><button class="secondary" id="backLearn" style="margin-bottom:10px">⬅ חזרה לחומר הלימוד</button>',1)
# study/exam secondary details collapsed text
s=s.replace('📚 חומר לימוד, מצב קלאסי ופרטים טכניים','⚙️ מצב קלאסי, זיהוי ופרטים טכניים',1)
js=r'''<script>
(function(){
const $=id=>document.getElementById(id);
let cur=0,ch=0;const KEY='eod_flow_read';
const rd=()=>{try{return JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){return {}}};
const mark=()=>{const r=rd();r[STAGES[cur].id+':'+ch]=1;localStorage.setItem(KEY,JSON.stringify(r))};
function tabs(){const r=rd();$('ltabs').innerHTML=STAGES.map((st,i)=>{const n=st.study.filter((m,k)=>r[st.id+':'+k]).length;return '<button data-i="'+i+'" class="'+(i===cur?'on':'secondary')+'">'+st.label+'<br><small>'+n+'/'+st.study.length+' פרקים</small></button>'}).join('');
 $('ltabs').querySelectorAll('button').forEach(b=>b.onclick=()=>{cur=+b.dataset.i;ch=0;draw()})}
function draw(){
  const st=STAGES[cur],m=st.study[ch],r=rd();mark();const r2=rd();
  const total=STAGES.reduce((a,x)=>a+x.study.length,0),done=Object.keys(r2).length;
  $('lprog').firstElementChild.style.width=Math.min(100,done/total*100)+'%';
  tabs();
  $('chlist').innerHTML=st.study.map((x,k)=>'<button data-k="'+k+'" class="'+(k===ch?'on ':'')+(r2[st.id+':'+k]&&k!==ch?'read':'')+'">'+(k+1)+'. '+x.t.replace(/^\d+[.)\s-]*/,'').slice(0,28)+'</button>').join('');
  $('chlist').querySelectorAll('button').forEach(b=>b.onclick=()=>{ch=+b.dataset.k;draw()});
  $('lbody').innerHTML='<div class="chapter anim-in"><div class="muted">'+st.label+' · פרק '+(ch+1)+' מתוך '+st.study.length+'</div><h3>'+m.t+'</h3><div>'+m.b+'</div><div class="src">מקור: '+m.s+'</div></div>';
  $('lprev').disabled=cur===0&&ch===0;
  const last=cur===STAGES.length-1&&ch===st.study.length-1;
  $('lnext').textContent=last?'סוף החומר ✔':(ch===st.study.length-1?'לשלב הבא ⬅':'הבא ⬅');$('lnext').disabled=last;
  window.scrollTo({top:$('flow').offsetTop-8,behavior:'smooth'});
}
$('lnext').onclick=()=>{if(ch<STAGES[cur].study.length-1)ch++;else if(cur<STAGES.length-1){cur++;ch=0}draw()};
$('lprev').onclick=()=>{if(ch>0)ch--;else if(cur>0){cur--;ch=STAGES[cur].study.length-1}draw()};
function step(exam){$('learn').classList.toggle('hidden',exam);$('game').classList.toggle('hidden',!exam);
  $('stp1').className='st '+(exam?'done':'on');$('stp2').className='st '+(exam?'on':'');
  window.scrollTo({top:$('flow').offsetTop-8,behavior:'smooth'})}
$('toExam').onclick=()=>step(true);$('backLearn').onclick=()=>step(false);
draw();window.scrollTo(0,0);
})();
</script>
'''
i=s.rindex('</body>'); s=s[:i]+js+s[i:]
s=s.replace('בטא 1.6','בטא 1.7')
io.open(p,'w',encoding='utf-8').write(s)
