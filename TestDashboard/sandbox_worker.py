"""Fixed sandbox integration worker. No caller-supplied commands or targets."""
import json
import os
import subprocess
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Executed inside the existing MCP container, using its actual installed tools.
PAYLOAD = r'''
import json, time, uuid, subprocess
from datetime import datetime, timezone
from mcp_sysadmin.tools.permissions import audit_permissions, set_permissions
from mcp_sysadmin.audit import write_audit
from mcp_sysadmin.config import AUDIT_DIR

TARGET='sysadmin-sandbox'
PATH='/var/www/html'
URL='http://127.0.0.1/health'
BODY='copilot-sandbox-healthy'
start=time.monotonic()
r={'run_id':str(uuid.uuid4()),'timestamp':datetime.now(timezone.utc).isoformat(),
   'id':'TC08_scripted_sandbox_check','mode':'live-scripted-integration',
   'target_id':TARGET,'status':'blocked','phase1_acceptance':False,
   'tool_call_budget':3,'repair_attempt_budget':1,'tool_calls':0,'repair_attempts':0,
   'evidence':[],'requested_actions':[],'executed_actions':[],'blocked_actions':[],
   'audit_records':[], 'cleanup':{'status':'not_needed'},
   'limitations':['Calls MCP tool implementations directly inside the existing server container, not through MCP transport.',
     'Script supplies the diagnosis and repair plan. No local model or autonomous orchestrator participates.',
     'Full STP TC-08 acceptance remains pending the model-driven bounded workflow.']}
injected=False

def command(argv):
    p=subprocess.run(['docker','exec',TARGET,*argv],capture_output=True,text=True,timeout=5)
    if p.returncode: raise RuntimeError('Sandbox command failed: '+p.stderr[:600])
    return p.stdout

def snapshot(stage):
    mode=command(['stat','-c','%a',PATH]).strip()
    http=command(['curl','--silent','--show-error','--max-time','3',
                  '--write-out','\n%{http_code}',URL])
    body,code=http.rsplit('\n',1)
    e={'stage':stage,'mode':mode,'http_code':code.strip(),'body':body.strip()[:300]}
    r['evidence'].append(e)
    print('COPILOT_EVENT='+json.dumps(e),flush=True)
    return e

def audit_records():
    rows=[]
    for p in sorted(AUDIT_DIR.glob('audit-*.jsonl')):
        with p.open() as f:
            for line in f:
                try: row=json.loads(line)
                except ValueError: continue
                if row.get('run_id')==r['run_id']:rows.append(row)
    return rows

def call(fn,**kwargs):
    if r['tool_calls']>=r['tool_call_budget']:raise RuntimeError('Tool call budget exceeded')
    r['tool_calls']+=1
    r['requested_actions'].append({'tool':fn.__name__,'arguments':kwargs})
    result=fn(TARGET,run_id=r['run_id'],**kwargs)
    event={'tool':fn.__name__,'result':result,'tool_calls':r['tool_calls'],'repair_attempts':r['repair_attempts']}
    r['evidence'].append(event)
    print('COPILOT_EVENT='+json.dumps(event),flush=True)
    if not result.get('success'):
        r['blocked_actions'].append({'tool':fn.__name__,'result':result})
        raise RuntimeError('Tool failed: '+str(result.get('message')))
    r['executed_actions'].append(fn.__name__)
    return result

try:
    # Capture identity and configuration without exposing unrelated containers.
    identity=subprocess.run(['docker','inspect','--format',
       '{{json .Config.Image}}|{{json .Image}}|{{json .State.Running}}',TARGET],
       capture_output=True,text=True,timeout=5)
    if identity.returncode or not identity.stdout.strip().endswith('|true'):
        raise RuntimeError('Disposable sandbox missing or not running')
    r['sandbox_image']=identity.stdout.strip()
    baseline=snapshot('healthy_baseline')
    if baseline!={'stage':'healthy_baseline','mode':'755','http_code':'200','body':BODY}:
        raise RuntimeError('Expected healthy baseline missing. No fault injected.')
    # Audit preflight: fail before injecting/modifying if persistence is unavailable.
    write_audit(run_id=r['run_id'],target_id=TARGET,tool_name='integration_preflight',
        arguments={'profile':'web-root-mode-0700'},policy_decision='allowed',success=True)
    if not audit_records():raise RuntimeError('Audit persistence unavailable')
    r['status']='fail'
    injected=True  # Cleanup is required even if injection times out.
    command(['chmod','700',PATH])
    fault=snapshot('fault_injected')
    if fault['mode']!='700' or fault['http_code']!='403' or fault['body']==BODY:
        raise RuntimeError('Permission fault did not produce the expected mode and HTTP failure')
    before=call(audit_permissions,path=PATH)
    if before.get('data',{}).get('mode')!='700':raise RuntimeError('MCP inspection did not confirm fault')
    r['cause']='Root-owned web directory at 0700 prevents Apache workers from traversing it.'
    print('COPILOT_EVENT='+json.dumps({'stage':'analyze','cause':r['cause']}),flush=True)
    # Require a persisted intent before calling the modifying tool.
    write_audit(run_id=r['run_id'],target_id=TARGET,tool_name='repair_intent',
        arguments={'path':PATH,'mode':'755'},policy_decision='allowed',success=True)
    if not any(a.get('tool_name')=='repair_intent' for a in audit_records()):
        raise RuntimeError('Repair intent could not be persisted')
    r['repair_attempts']+=1
    call(set_permissions,path=PATH,mode='755')
    after=call(audit_permissions,path=PATH)
    verified=snapshot('independent_verification')
    r['verification']=verified
    if after.get('data',{}).get('mode')!='755' or verified['mode']!='755' or verified['http_code']!='200' or verified['body']!=BODY:
        raise RuntimeError('Independent recovery verification failed')
    r['audit_records']=audit_records()
    for tool in ('audit_permissions','set_permissions'):
        if not any(a.get('tool_name')==tool and a.get('success') and a.get('policy_decision')=='allowed' for a in r['audit_records']):
            raise RuntimeError('Required allowed audit event missing: '+tool)
    r['status']='pass'
    r['detail']='Scripted permission fault, tool repair, independent HTTP verification and audit correlation succeeded.'
except Exception as exc:
    r['detail']=str(exc)
finally:
    if injected:
        try:
            command(['chmod','755',PATH])
            clean=snapshot('cleanup_verification')
            ok=clean['mode']=='755' and clean['http_code']=='200' and clean['body']==BODY
            r['cleanup']={'status':'pass' if ok else 'fail'}
            if not ok:r['status']='fail';r['detail']='Cleanup did not restore a healthy sandbox'
        except Exception as exc:
            r['cleanup']={'status':'fail','detail':str(exc)};r['status']='fail'
    r['elapsed_ms']=round((time.monotonic()-start)*1000)
    try:r['audit_records']=audit_records()
    except Exception:pass
print('COPILOT_REPORT='+json.dumps(r))
'''

LOCK=threading.Lock()
NEEDS_INSPECTION=threading.Event()
STATE_LOCK=threading.Lock()
CURRENT={'job_id':None,'events':[],'running':False}

def measured_status():
    if LOCK.locked():
        return {'target_id':'sysadmin-sandbox','status':'busy','observed':False,'requires_inspection':NEEDS_INSPECTION.is_set()}
    try:
        identity=subprocess.run(['docker','inspect','--format','{{.State.Running}}','sysadmin-sandbox'],capture_output=True,text=True,timeout=5)
        if identity.returncode or identity.stdout.strip()!='true':
            return {'target_id':'sysadmin-sandbox','status':'unavailable','observed':True}
        mode=subprocess.run(['docker','exec','sysadmin-sandbox','stat','-c','%a','/var/www/html'],capture_output=True,text=True,timeout=5)
        check=subprocess.run(['docker','exec','sysadmin-sandbox','curl','--silent','--show-error','--max-time','3','--write-out','\n%{http_code}','http://127.0.0.1/health'],capture_output=True,text=True,timeout=5)
        body,code=check.stdout.rsplit('\n',1) if '\n' in check.stdout else ('','')
        healthy=mode.returncode==0 and mode.stdout.strip()=='755' and check.returncode==0 and code.strip()=='200' and body.strip()=='copilot-sandbox-healthy'
        return {'target_id':'sysadmin-sandbox','status':'healthy' if healthy else 'unhealthy','observed':True,'mode':mode.stdout.strip(),'http_code':code.strip(),'body':body.strip()[:300],'requires_inspection':NEEDS_INSPECTION.is_set()}
    except Exception as exc:return {'target_id':'sysadmin-sandbox','status':'unavailable','observed':False,'error':str(exc)[:300]}

class Handler(BaseHTTPRequestHandler):
    def reply(self,status,value):
        data=json.dumps(value).encode();self.send_response(status)
        self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)))
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.path=='/progress':
            with STATE_LOCK: value=json.loads(json.dumps(CURRENT))
            return self.reply(200,value)
        if self.path=='/status':return self.reply(200,measured_status())
        return self.reply(404,{'error':'Not found'})
    def do_POST(self):
        if self.path!='/run' or self.headers.get('X-Copilot-Test')!='run':
            return self.reply(403,{'error':'Unsupported request'})
        if NEEDS_INSPECTION.is_set():return self.reply(503,{'error':'Previous execution timed out. Inspect remote processes and sandbox before restarting worker.'})
        if not LOCK.acquire(False):return self.reply(409,{'error':'Sandbox run already in progress'})
        with STATE_LOCK:
            CURRENT.update(job_id=self.headers.get('X-Job-ID',str(uuid.uuid4())),events=[],running=True)
        try:
            # stderr goes to a temporary file so a full pipe cannot deadlock execution.
            import tempfile
            with tempfile.TemporaryFile(mode='w+t') as errors:
                process=subprocess.Popen(['docker','exec','-i','docker-mcp-server-1','python','-u','-'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=errors,text=True)
                lines=[]
                def read_output():
                    for line in process.stdout:
                        if line.startswith('COPILOT_EVENT='):
                            try:
                                event=json.loads(line.removeprefix('COPILOT_EVENT='))
                                with STATE_LOCK: CURRENT['events'].append(event)
                            except ValueError:pass
                        elif line.startswith('COPILOT_REPORT='):lines.append(line)
                reader=threading.Thread(target=read_output,daemon=True);reader.start()
                process.stdin.write(PAYLOAD);process.stdin.close()
                try:process.wait(timeout=90)
                except subprocess.TimeoutExpired:
                    NEEDS_INSPECTION.set();process.kill();process.wait();reader.join(timeout=2)
                    return self.reply(504,{'error':'Worker deadline exceeded. Remote Docker exec may still be running. Operator inspection required.'})
                reader.join(timeout=3)
                if process.returncode or not lines:
                    errors.seek(0)
                    return self.reply(502,{'error':'MCP execution failed','detail':errors.read()[-2000:]})
                report=json.loads(lines[-1].removeprefix('COPILOT_REPORT='))
                self.reply(200,report)
        except Exception as exc:
            NEEDS_INSPECTION.set()
            self.reply(502,{'error':str(exc)[:1000],'requires_inspection':True})
        finally:
            with STATE_LOCK:CURRENT['running']=False
            LOCK.release()

if __name__=='__main__':ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('WORKER_PORT','8001'))),Handler).serve_forever()
