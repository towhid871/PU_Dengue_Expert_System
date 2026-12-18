(function(){
const $=(s,r=document)=>r.querySelector(s), $$=(s,r=document)=>[...r.querySelectorAll(s)];
const csrf=()=>($('meta[name=csrf-token]')||{}).content||'';
const post=(url,body)=>fetch(url,{method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':csrf()},body:JSON.stringify(body||{})}).then(r=>r.json().catch(()=>({ok:false,message:'Server error'})));

/* theme */
const root=document.documentElement;
$$('[data-theme-toggle]').forEach(b=>b.addEventListener('click',()=>{const t=root.dataset.bsTheme==='dark'?'light':'dark';root.dataset.bsTheme=t;localStorage.setItem('pu-theme',t);}));
/* sidebar (mobile) */
const sb=$('.sidebar');$$('[data-sidebar-toggle]').forEach(b=>b.addEventListener('click',()=>sb&&sb.classList.toggle('open')));
/* toasts */
$$('.toast-x .t').forEach(t=>setTimeout(()=>{t.style.transition='.4s';t.style.opacity=0;setTimeout(()=>t.remove(),400)},5500));
/* confirm */
$$('[data-confirm]').forEach(el=>el.addEventListener(el.tagName==='FORM'?'submit':'click',e=>{if(!confirm(el.dataset.confirm))e.preventDefault();}));

/* live search / filters */
$$('form[data-autosubmit]').forEach(f=>{
  let t;const key='focus:'+location.pathname;
  const search=$('input[name=q]',f);
  if(search){
    search.addEventListener('input',()=>{clearTimeout(t);t=setTimeout(()=>{sessionStorage.setItem(key,'1');f.requestSubmit();},450);});
    if(sessionStorage.getItem(key)){sessionStorage.removeItem(key);search.focus();search.setSelectionRange(search.value.length,search.value.length);}
  }
  $$('select[data-auto]',f).forEach(s=>s.addEventListener('change',()=>f.requestSubmit()));
});
document.addEventListener('keydown',e=>{if(e.key==='/'&&!/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)){const s=$('.search-box input');if(s){e.preventDefault();s.focus();}}});
$$('[data-toggle-panel]').forEach(b=>b.addEventListener('click',()=>$(b.dataset.togglePanel).classList.toggle('show')));

/* model selection (dashboard) */
$$('.model-card[data-model]').forEach(c=>c.addEventListener('click',async()=>{
  if(c.classList.contains('off'))return;
  const r=await post('/api/select-model',{model:c.dataset.model});
  if(r.ok){$$('.model-card').forEach(x=>x.classList.remove('active'));c.classList.add('active');
    $$('[data-active-model]').forEach(e=>e.textContent=r.model);}
}));

/* learning (retrain / reset / rollback) with live progress */
const ov=$('#learn-overlay');let poll;
function show(st){
  if(!ov)return;ov.classList.add('show');
  $('#learn-stage').textContent=st.stage||'Working...';$('#learn-bar').style.width=(st.progress||2)+'%';
  $('#learn-msg').textContent=st.message||'';
}
async function tick(){
  const st=await fetch('/api/learning/status').then(r=>r.json());show(st);
  if(st.state!=='running'){clearInterval(poll);
    $('#learn-title').textContent=st.state==='success'?'Learning updated':'Update failed';
    $('#learn-done').style.display='inline-block';$('#learn-spin').style.display='none';
    $('#learn-done').dataset.ok=st.state==='success'?'1':'0';}
}
function startPolling(){show({stage:'Starting...',progress:2});$('#learn-title').textContent='Updating learning';$('#learn-done').style.display='none';$('#learn-spin').style.display='inline-block';clearInterval(poll);poll=setInterval(tick,1500);tick();}
$$('[data-learn]').forEach(b=>b.addEventListener('click',async e=>{
  e.preventDefault();
  if(b.dataset.confirm&&!confirm(b.dataset.confirm))return;
  b.disabled=true;
  const r=await post('/api/learning/'+b.dataset.learn);
  b.disabled=false;
  if(b.dataset.learn==='rollback'){alert(r.ok?'Rolled back to version '+r.version:(r.message||'Rollback failed'));if(r.ok)location.reload();return;}
  if(!r.ok){alert(r.message||'Could not start.');return;}
  startPolling();
}));
const done=$('#learn-done');if(done)done.addEventListener('click',()=>location.reload());
if(ov&&ov.dataset.running==='1')startPolling();

/* patient picker (prediction form) */
const mode=$('#patient_mode');
if(mode){
  const data=JSON.parse($('#picker-data').textContent||'[]');
  const byCode=Object.fromEntries(data.map(p=>[p.code.toUpperCase(),p]));
  const nameI=$('[name=patient_name]'),gender=$('[name=Gender]'),age=$('[name=Age]'),code=$('[name=patient_code]');
  function setMode(m){
    mode.value=m;$$('.seg button[data-mode]').forEach(b=>b.classList.toggle('on',b.dataset.mode===m));
    $('#existing-box').style.display=m==='existing'?'block':'none';
    nameI.readOnly=m==='existing';nameI.required=m==='new';gender.style.pointerEvents=m==='existing'?'none':'';
    code.required=m==='existing';if(m==='new'){code.value='';}
  }
  $$('.seg button[data-mode]').forEach(b=>b.addEventListener('click',()=>setMode(b.dataset.mode)));
  code.addEventListener('input',()=>{const p=byCode[code.value.trim().toUpperCase()];
    $('#picked').innerHTML=p?'<i class="bi bi-check-circle-fill text-success"></i> '+p.name:'<span class="text-muted">Type or pick a patient ID</span>';
    if(p){nameI.value=p.name;gender.value=p.gender;if(p.age&&!age.value)age.value=p.age;}});
  setMode(mode.value||'new');
  const f=$('#fever'),d=$('[name=Duration_of_Fever]');
  if(f&&d){f.addEventListener('change',()=>{if(!f.checked)d.value=0;else if(d.value==='0'||d.value==='')d.value=1;});
    d.addEventListener('input',()=>{if(+d.value>0)f.checked=true;});}
}
/* dataset drop zone */
const dz=$('.dropzone');
if(dz){const fi=$('input[type=file]',dz);
  dz.addEventListener('click',()=>fi.click());
  ['dragover','dragenter'].forEach(ev=>dz.addEventListener(ev,e=>{e.preventDefault();dz.classList.add('over');}));
  ['dragleave','drop'].forEach(ev=>dz.addEventListener(ev,e=>{e.preventDefault();dz.classList.remove('over');}));
  dz.addEventListener('drop',e=>{fi.files=e.dataTransfer.files;fi.dispatchEvent(new Event('change'));});
  fi.addEventListener('change',()=>{if(fi.files.length){$('#fname').textContent=fi.files[0].name;$('#upload-btn').disabled=false;}});}

/* explanation + what-if (result page) */
const ex=$('#explain');
if(ex){
  fetch(ex.dataset.url).then(r=>r.json()).then(d=>{
    $('#ex-model').textContent=d.model;
    const items=d.items.filter(i=>Math.abs(i.delta)>=0.1).slice(0,6),mx=Math.max(1,...items.map(i=>Math.abs(i.delta)));
    if(!items.length){ex.innerHTML='<div class="text-muted">No single input moves this estimate noticeably.</div>';return;}
    ex.innerHTML=items.map(i=>{const w=Math.abs(i.delta)/mx*50,pos=i.delta>0;
      return '<div class="ex-row"><div class="lbl">'+i.feature+'<small>'+i.value+'</small></div><div class="ex-track"><div class="ex-bar" style="'+(pos?'left:50%':'right:50%')+';width:'+w+'%;background:'+(pos?'var(--pos)':'var(--neg)')+'"></div></div><div class="ex-val" style="color:'+(pos?'var(--pos)':'var(--neg)')+'">'+(pos?'+':'')+i.delta.toFixed(1)+' pts</div></div>';}).join('')
      +(d.stale?'<div class="text-muted small">Note: the models were updated after this prediction, so this explanation uses the current version.</div>':'');
  }).catch(()=>{ex.innerHTML='<div class="text-muted">Explanation not available.</div>';});
}
const wi=$('#whatif');
if(wi){
  const plt=$('#wi-plt'),wbc=$('#wi-wbc'),days=$('#wi-days'),a=+wi.dataset.plt,b=+wi.dataset.wbc,c=+wi.dataset.days;
  plt.min=Math.min(20000,a);plt.max=Math.max(400000,a);wbc.min=Math.min(1000,b);wbc.max=Math.max(15000,b);
  const col={Low:'#10b981',Moderate:'#f59e0b',High:'#ef4444'};let t;
  function show(){ $('#wi-plt-v').textContent=(+plt.value).toLocaleString();$('#wi-wbc-v').textContent=(+wbc.value).toLocaleString();$('#wi-days-v').textContent=days.value; }
  async function run(){
    show();
    const r=await post(wi.dataset.url,{platelet:+plt.value,wbc:+wbc.value,fever_days:+days.value});
    if(!r.ok)return;
    const p=$('#wi-prob');p.textContent=(r.probability*100).toFixed(1)+'%';p.style.color=col[r.risk];
    $('#wi-pills').innerHTML='<span class="pill '+r.risk.toLowerCase()+'">'+r.risk+' risk</span> '+(r.uncertain?'<span class="pill moderate">Uncertain</span>':'<span class="pill '+(r.label==='Positive'?'pos':'neg')+'">'+r.label+'</span>');
    $('#wi-models').textContent=Object.entries(r.models).map(([k,v])=>k+' '+(v*100).toFixed(0)+'%').join(' · ');
  }
  function reset(){plt.value=a;wbc.value=b;days.value=c;run();}
  [plt,wbc,days].forEach(e=>e.addEventListener('input',()=>{show();clearTimeout(t);t=setTimeout(run,250);}));
  $('#wi-reset').addEventListener('click',reset);reset();
}
})();
