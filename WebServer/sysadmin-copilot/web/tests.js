'use strict';
const byId=id=>document.getElementById(id);let report;
function node(tag,text){const n=document.createElement(tag);n.textContent=text;return n}
function render(data){report=data;byId('results').replaceChildren();if(!data.results?.length)return;
 const counts={};for(const r of data.results)counts[r.status]=(counts[r.status]||0)+1;
 byId('status').textContent=Object.entries(counts).map(([k,v])=>`${v} ${k}`).join(' · ')+` | Run ${data.run_id} | ${data.elapsed_ms} ms`;
 const meta=node('p',`Source SHA-256: ${data.source_sha256}`);meta.style.overflowWrap='anywhere';byId('results').append(meta);
 for(const r of data.results){const section=node('article','');section.className='panel';section.style.marginBottom='14px';
  const title=node('h2',`${r.id} — ${r.status.toUpperCase()}`);title.style.color=r.status==='pass'?'#78e2b7':r.status==='blocked'?'#e8c58f':'#ffabab';section.append(title);
  const details=node('details','');details.append(node('summary','Result and evidence'),node('pre',r.detail),node('pre',JSON.stringify(r.evidence,null,2)));section.append(details);byId('results').append(section)}
 byId('download').disabled=false}
byId('run').onclick=async()=>{byId('run').disabled=true;byId('status').textContent='Running assertions…';try{const r=await fetch('/api/tests/run',{method:'POST',headers:{'X-Copilot-Test':'run'},signal:AbortSignal.timeout(65000)});const d=await r.json();if(!r.ok)throw Error(d.error+(d.detail?'\n'+d.detail:''));render(d)}catch(e){byId('status').textContent=e.message}finally{byId('run').disabled=false}};
byId('download').onclick=()=>{if(!report)return;const u=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));const a=node('a','');a.href=u;a.download=`component-tests-${report.run_id}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)};
fetch('/api/tests/latest').then(r=>r.ok?r.json():Promise.reject()).then(render).catch(()=>{byId('status').textContent='Runner unavailable. Start the test dashboard service.'});

let sandboxReport;
function sandboxResult(data){sandboxReport=data;byId('sandbox-result').textContent=JSON.stringify(data,null,2);byId('sandbox-download').disabled=false}
byId('sandbox').onclick=async()=>{byId('sandbox').disabled=true;byId('run').disabled=true;byId('sandbox-result').textContent='Running live fault, repair and independent verification…';try{const r=await fetch('/api/tests/sandbox',{method:'POST',headers:{'X-Copilot-Test':'run'},signal:AbortSignal.timeout(110000)});const d=await r.json();if(!r.ok)throw Error(JSON.stringify(d));sandboxResult(d)}catch(e){byId('sandbox-result').textContent=e.message}finally{byId('sandbox').disabled=false;byId('run').disabled=false}};
byId('sandbox-download').onclick=()=>{if(!sandboxReport)return;const u=URL.createObjectURL(new Blob([JSON.stringify(sandboxReport,null,2)],{type:'application/json'}));const a=node('a','');a.href=u;a.download=`sandbox-${sandboxReport.run_id}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)};
fetch('/api/tests/sandbox/latest').then(r=>r.ok?r.json():{}).then(d=>{if(d.run_id)sandboxResult(d)}).catch(()=>{});
