const button=document.getElementById('check'),output=document.getElementById('result');
button.onclick=async()=>{button.disabled=true;output.textContent='Connecting…';try{const r=await fetch('/api/mcp-check',{method:'POST',signal:AbortSignal.timeout(30000)});const d=await r.json();output.textContent=JSON.stringify(d,null,2)}catch(e){output.textContent=e.message}finally{button.disabled=false}};
