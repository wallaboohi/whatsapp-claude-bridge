import io
p='index.html'; s=io.open(p,encoding='utf-8').read()
if 'id="game"' in s: raise SystemExit('already')
css='''
    .game{background:linear-gradient(160deg,#16314d,#1b2a4a);border:1px solid #3b6a9a}
    .g-top{display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:space-between;margin-bottom:10px}
    .g-chip{padding:4px 12px;border-radius:999px;background:#0f2236;border:1px solid #3b6a9a;font-weight:700}
    .g-bar{height:12px;border-radius:99px;background:#0f2236;overflow:hidden;margin:6px 0 14px}
    .g-bar>i{display:block;height:100%;width:0;background:linear-gradient(90deg,#34d399,#7dd3fc);transition:width .4s}
    .g-q{font-size:1.15rem;font-weight:700;margin:6px 0 12px;line-height:1.5}
    .g-opt{display:block;width:100%;text-align:right;margin:8px 0;padding:14px;border-radius:14px;background:#1f3a58;border:2px solid #3b6a9a;font-weight:400;transition:transform .15s}
    .g-opt:hover:not(:disabled){transform:scale(1.015);border-color:#7dd3fc}
    .g-opt.ok{background:#14532d;border-color:#34d399;animation:pop .4s}
    .g-opt.no{background:#5b1d1d;border-color:#f87171;animation:shake .35s}
    .g-fb{margin:10px 0;padding:12px;border-radius:12px;background:#0f2236;border:1px solid #3b6a9a}
    .g-stages{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin:10px 0}
    .g-stages button{padding:18px;font-size:1.05rem}
    @keyframes pop{50%{transform:scale(1.04)}}
    @keyframes shake{25%{transform:translateX(6px)}75%{transform:translateX(-6px)}}
    @media (prefers-reduced-motion: reduce){.g-opt{animation:none!important;transition:none}}
'''
s=s.replace('  </style>',css+'  </style>',1)
html='''  <div class="card game" id="game"><h2>🎮 משחק ההסמכה — EOD 1+2+3</h2>
    <p class="muted">שאלה אחת בכל מסך, משוב מיידי עם הסבר ומקור, בלי שעון ובלי לחץ. צוברים נקודות ורצפים 🔥. הציון נשמר למערכת הרגילה (עובר: 70).</p>
    <div id="gameBody"></div></div>
'''
s=s.replace('  <div id="stages"></div>',html+'  <h2 style="margin-top:24px">📖 מצב קלאסי — לימוד ומבחן בטופס</h2>\n  <div id="stages"></div>',1)
js=r'''<script>
(function(){
const G={};const body=document.getElementById('gameBody');
const CHEER=['יפה מאוד! 🎯','בול! 💥','מקצוען! 🫡','נכון, ממשיכים! 🚀','חד כמו סכין! ⚡','אלוף! 🏆'];
const SOFT=['כמעט! קורה לטובים ביותר 💪','לא נורא, זה בדיוק מה שלומדים ממנו 📘','אופס, שווה לזכור את זה 🧠'];
const pick=a=>a[Math.floor(Math.random()*a.length)];
const shuf=a=>{a=a.slice();for(let i=a.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[a[i],a[j]]=[a[j],a[i]]}return a};
function home(){
  const done=STAGES.map(st=>st.questions.filter(q=>document.querySelector('input[name="'+q.id+'"]:checked')).length);
  body.innerHTML='<div class="g-stages">'+STAGES.map((st,i)=>'<button data-i="'+i+'">▶ '+st.label+'<br><small>'+st.questions.length+' שאלות · נענו '+done[i]+'</small></button>').join('')+'</div>';
  body.querySelectorAll('button').forEach(b=>b.onclick=()=>start(+b.dataset.i));
}
function start(i){G.st=STAGES[i];G.qs=shuf(G.st.questions);G.n=0;G.pts=0;G.streak=0;G.best=0;G.ok=0;G.answers={};show();}
function show(){
  const q=G.qs[G.n],tot=G.qs.length;
  const order=shuf(q.opts.map((o,i)=>i));
  body.innerHTML='<div class="g-top"><span class="g-chip">'+G.st.label+'</span><span class="g-chip">שאלה '+(G.n+1)+'/'+tot+'</span><span class="g-chip">⭐ '+G.pts+'</span><span class="g-chip">🔥 '+G.streak+'</span></div>'+
   '<div class="g-bar"><i style="width:'+(G.n/tot*100)+'%"></i></div><div class="g-q">'+q.q+'</div>'+
   (q.img?'<figure class="visual" style="margin:8px 0"><img src="'+q.img+'" alt="'+(q.alt||'תמונה')+'"><figcaption><span class="cap-title">'+(q.imgTitle||'')+'</span><span class="src">רישיון: '+(q.imgLic||'')+' · '+(q.imgSrc||'')+'</span></figcaption></figure>':'')+
   '<div id="gOpts">'+order.map(i=>'<button class="g-opt" data-i="'+i+'">'+q.opts[i]+'</button>').join('')+'</div><div id="gFb"></div>';
  body.querySelectorAll('.g-opt').forEach(b=>b.onclick=()=>answer(q,+b.dataset.i));
}
function answer(q,i){
  const good=i===q.a;
  body.querySelectorAll('.g-opt').forEach(b=>{b.disabled=true;const k=+b.dataset.i;if(k===q.a)b.classList.add('ok');else if(k===i)b.classList.add('no');});
  if(good){G.ok++;G.streak++;G.best=Math.max(G.best,G.streak);G.pts+=10+Math.min(G.streak-1,5)*2;}else G.streak=0;
  const r=document.querySelector('input[name="'+q.id+'"][value="'+i+'"]');if(r){r.checked=true;if(typeof update==='function')update();}
  const last=G.n===G.qs.length-1;
  document.getElementById('gFb').innerHTML='<div class="g-fb"><b>'+(good?pick(CHEER)+(G.streak>=3?' רצף של '+G.streak+' 🔥':''):pick(SOFT))+'</b><br>'+(good?'':'התשובה הנכונה: <b>'+q.opts[q.a]+'</b><br>')+'<span class="src">מקור: '+q.src+'</span></div><button id="gNext">'+(last?'לסיכום 🏁':'הבאה ➜')+'</button>';
  document.getElementById('gNext').onclick=()=>{G.n++;last?end():show();};
  document.getElementById('gNext').focus();
}
function end(){
  const tot=G.qs.length,sc=Math.round(G.ok/tot*100),pass=sc>=PASS;
  const medal=sc>=90?'🥇':sc>=80?'🥈':pass?'🥉':'💪';
  body.innerHTML='<div style="text-align:center"><div style="font-size:3rem">'+medal+'</div><h2>'+(pass?'עברת את '+G.st.label+'!':'כמעט ב-'+G.st.label+' — עוד סיבוב ותעבור')+'</h2>'+
   '<div class="kpi"><div class="box"><div class="muted">ציון</div><div class="n">'+sc+'</div></div><div class="box"><div class="muted">נכונות</div><div class="n">'+G.ok+'/'+tot+'</div></div><div class="box"><div class="muted">רצף שיא</div><div class="n">🔥 '+G.best+'</div></div><div class="box"><div class="muted">נקודות</div><div class="n">⭐ '+G.pts+'</div></div></div>'+
   '<div style="margin-top:14px" class="grid2"><button id="gAgain">🔁 שוב (שאלות בסדר חדש)</button><button class="secondary" id="gHome">🏠 לבחירת שלב</button></div></div>';
  document.getElementById('gAgain').onclick=()=>start(STAGES.indexOf(G.st));
  document.getElementById('gHome').onclick=home;
}
home();
})();
</script>
'''
i=s.rindex('</script>')+len('</script>')
s=s[:i]+'\n'+js+s[i:]
io.open(p,'w',encoding='utf-8').write(s)
