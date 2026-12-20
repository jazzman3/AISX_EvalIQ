'use strict';
const $=id=>document.getElementById(id);
let token='',person=null,datasets=[],runs=[],pairId=null,selectedRun=null;
const say=(text,error=false)=>{$('status').textContent=text;$('status').className=error?'negative':''};
const element=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text);if(cls)e.className=cls;return e};
async function api(path,method='GET',data){
 const res=await fetch(path,{method,headers:{Authorization:'Bearer '+token,...(data?{'Content-Type':'application/json'}:{})},body:data?JSON.stringify(data):undefined});
 const result=await res.json();if(!res.ok)throw Error(typeof result.detail==='string'?result.detail:'Invalid request');return result
}
function task(fn){return async ev=>{ev?.preventDefault();try{await fn(ev)}catch(e){say(e.message,true)}}}
function table(target,headers,rows){
 const wrap=element('div',undefined,'tablewrap'),t=element('table'),head=element('thead'),hr=element('tr');
 headers.forEach(h=>hr.append(element('th',h)));head.append(hr);t.append(head);const body=element('tbody');
 rows.forEach(row=>{const tr=element('tr');row.forEach(v=>{const td=element('td');td.append(v instanceof Node?v:document.createTextNode(String(v??'—')));tr.append(td)});body.append(tr)});
 t.append(body);wrap.append(t);target.replaceChildren(wrap);
}
function options(select,records,label){const old=select.value;select.replaceChildren();records.forEach(x=>{const opt=element('option',label(x));opt.value=x.id;select.append(opt)});if(records.some(r=>r.id===old))select.value=old}
function button(label,action){const b=element('button',label);b.addEventListener('click',task(action));return b}
function page(name){document.querySelectorAll('.page').forEach(p=>p.hidden=p.id!==name);document.querySelectorAll('[data-page]').forEach(b=>b.setAttribute('aria-current',b.dataset.page===name?'page':'false'))}
function percent(v){return typeof v==='number'?(v*100).toFixed(1)+'%':'—'}
function statusText(v){return element('span',v?'PASS':'FAIL',v?'positive':'negative')}
async function refresh(){
 [datasets,runs]=await Promise.all([api('/v1/datasets'),api('/v1/runs')]);
 $('datasetcount').textContent=datasets.length;$('runcount').textContent=runs.length;$('passcount').textContent=runs.filter(x=>x.quality_pass).length;$('passrate').textContent=runs.length?percent(runs[0].summary.pass_rate):'—';
 table($('datasetlist'),['Dataset','Version','Cases','Digest','UUID'],datasets.map(d=>[d.name,d.version,d.cases,d.digest.slice(0,12),d.id]));
 const rows=runs.map(r=>[r.model,r.model_revision,r.judge_identity,statusText(r.quality_pass),percent(r.summary.pass_rate),r.summary.p95_latency_ms.toFixed(0)+' ms','$'+r.summary.cost_usd.toFixed(5),button('Inspect',async()=>{await detail(r.id);page('runs')})]);
 table($('runlist'),['Model','Revision','Judge','Quality','Pass rate','P95 latency','Cost','Evidence'],rows);
 $('models').replaceChildren();runs.slice(0,12).forEach(r=>{const box=element('div',undefined,'evidence');const label=element('strong',r.model+' / '+r.model_revision+' — '+percent(r.summary.mean_score));const bar=element('progress');bar.max=1;bar.value=r.summary.mean_score;bar.setAttribute('aria-label',r.model+' mean score');box.append(label,bar,element('p',r.judge_identity+' | '+r.dataset_digest.slice(0,12)+' | '+(r.quality_pass?'Quality pass':'Quality fail')));$('models').append(box)});
 for(const id of ['comparecandidate','comparebaseline','gatecandidate'])options($(id),runs,r=>r.model+' / '+r.model_revision+' / '+r.id.slice(0,8));
 say('Workspace loaded. '+runs.length+' recent runs.');
}
async function detail(id){const r=await api('/v1/runs/'+id);$('rundetail').replaceChildren(element('p',r.model+' · Dataset '+r.dataset_id+' · '+r.assurance));
 const target=element('div');$('rundetail').append(target);table(target,['Case','Kind','Score','Result','Metrics','Reasons','Answer'],r.result.cases.map(c=>[c.case_id,c.kind,percent(c.score),statusText(c.passed),Object.entries(c.metrics).map(([k,v])=>k+': '+percent(v)).join('\n'),c.reasons.join('; '),c.observation.answer]));}
async function gate(){selectedRun=$('gatecandidate').value;if(!selectedRun)throw Error('Choose a candidate run');
 const [g,r]=await Promise.all([api('/v1/gates/'+selectedRun),api('/v1/runs/'+selectedRun)]);
 $('gatedetail').replaceChildren(element('h3',g.eligible?'Eligible for review':'Gate blocked',g.eligible?'positive':'negative'),element('p',g.assurance),element('p','Preference votes: '+g.preferences.votes+' across '+g.preferences.distinct_cases+' cases; candidate preference: '+percent(g.preferences.preference_rate)),element('p',g.decision?(g.decision.approved?'Recorded approval':'Recorded rejection'):'No decision'));
 const target=element('div');$('gatedetail').append(target);table(target,['Check','Result'],Object.entries(g.checks).map(([k,v])=>[k.replaceAll('_',' '),statusText(v)]));
 options($('caseid'),r.result.cases.map(c=>({id:c.case_id})),c=>c.id);pairId=null;$('voteform').hidden=true;$('pairdetail').replaceChildren();
}
$('loginform').addEventListener('submit',task(async()=>{token=$('token').value;try{person=await api('/v1/me')}catch(e){token='';throw e} $('token').value='';$('identity').textContent=person.tenant+' / '+person.actor+' / '+person.role;$('login').hidden=true;$('workspace').hidden=false;$('disconnect').hidden=false;document.querySelectorAll('.editor').forEach(x=>x.hidden=person.role!=='editor');document.querySelectorAll('.reviewer').forEach(x=>x.hidden=person.role!=='reviewer');$('demo').hidden=person.role!=='editor';await refresh()}));
$('disconnect').addEventListener('click',()=>location.reload());
document.querySelectorAll('[data-page]').forEach(b=>b.addEventListener('click',()=>page(b.dataset.page)));
$('refresh').addEventListener('click',task(refresh));
for(const [file,area] of [['datasetfile','datasetjson'],['runfile','runjson']])$(file).addEventListener('change',task(async()=>{const f=$(file).files[0];if(f){if(f.size>2097152)throw Error('File too large');$(area).value=await f.text()}}));
$('datasetform').addEventListener('submit',task(async()=>{const d=await api('/v1/datasets','POST',JSON.parse($('datasetjson').value));await refresh();say('Registered dataset '+d.id)}));
$('runform').addEventListener('submit',task(async()=>{say('Evaluating…');const r=await api('/v1/runs','POST',JSON.parse($('runjson').value));await refresh();await detail(r.id);say('Run recorded: '+r.id)}));
$('compareform').addEventListener('submit',task(async()=>{const q=new URLSearchParams({candidate_id:$('comparecandidate').value,baseline_id:$('comparebaseline').value});const g=await api('/v1/compare?'+q);$('comparison').replaceChildren(element('h3',g.passed?'No regressions':'Regression detected',g.passed?'positive':'negative'));const target=element('div');$('comparison').append(target);table(target,['Case','Score delta'],g.case_deltas.map(c=>[c.case_id,(c.delta*100).toFixed(1)+' percentage points']))}));
$('gateform').addEventListener('submit',task(gate));
$('pairform').addEventListener('submit',task(async()=>{if(!selectedRun||selectedRun!==$('gatecandidate').value)throw Error('Inspect selected gate first');const p=await api('/v1/preferences/pair','POST',{candidate_id:selectedRun,case_id:$('caseid').value});pairId=p.id;const t=element('div',undefined,'pair');t.append(element('div','A: '+p.A,'evidence'),element('div','B: '+p.B,'evidence'));$('pairdetail').replaceChildren(element('p','Question: '+p.prompt),element('p','Reference: '+p.reference),t);$('voteform').hidden=false}));
$('voteform').addEventListener('submit',task(async()=>{await api('/v1/preferences/'+pairId+'/vote','POST',{choice:$('votechoice').value,reason:$('votereason').value});$('votereason').value='';await gate();say('Preference recorded')}));
$('decisionform').addEventListener('submit',task(async(ev)=>{if(!selectedRun||selectedRun!==$('gatecandidate').value)throw Error('Inspect selected gate first');await api('/v1/gates/'+selectedRun+'/decision','POST',{approve:ev.submitter.value==='approve',rationale:$('decisionreason').value});await gate();say('Decision recorded')}));
$('demo').addEventListener('click',task(async()=>{say('Creating synthetic benchmark…');const sample=await (await fetch('/assets/demo.json')).json();const d=await api('/v1/datasets','POST',sample.dataset);const payload={dataset_id:d.id,judge:'rules',model:'fixture-baseline',model_revision:'synthetic-v1',observations:sample.baseline};const b=await api('/v1/runs','POST',payload);await api('/v1/runs','POST',{...payload,model:'fixture-candidate',model_revision:'synthetic-v2',observations:sample.candidate,baseline_id:b.id});await api('/v1/runs','POST',{...payload,model:'fixture-regression',model_revision:'synthetic-bad',observations:sample.regression,baseline_id:b.id});await refresh();say('Synthetic baseline, candidate and failing regression recorded')}));
