"""Scripted incident dashboard and component test API. Local/VPN demonstration only."""
import json, os, re, subprocess, sys, threading, time, uuid
import urllib.request, urllib.error
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

HERE=Path(__file__).resolve().parent
WEB=HERE.parent/'WebServer/sysadmin-copilot/web'
REPORTS=Path(os.environ.get('REPORT_DIR',str(HERE/'reports')))
JOBS=REPORTS/'incidents';JOBS.mkdir(parents=True,exist_ok=True)
WORKER=os.environ.get('WORKER_URL','http://sandbox-worker:8001')
BRIDGE=os.environ.get('BRIDGE_URL','http://bridge:8000')
LOCK=threading.Lock();FILES=threading.RLock()
TERMINAL={'recovered','not recovered','blocked','inconclusive'}

def now():return datetime.now(timezone.utc).isoformat()
def write(path,data):
    with FILES:
        tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,indent=2));tmp.replace(path)
def all_jobs():
    with FILES:
        rows=[]
        for p in JOBS.glob('*.json'):
            try:rows.append(json.loads(p.read_text()))
            except (ValueError,OSError):continue
    return sorted(rows,key=lambda x:x['created_at'],reverse=True)
def load(job_id):
    if not re.fullmatch(r'[0-9a-f-]{36}',job_id):return None
    with FILES:
        p=JOBS/(job_id+'.json')
        return json.loads(p.read_text()) if p.exists() else None
def request_json(url,method='GET',headers=None,timeout=20):
    req=urllib.request.Request(url,method=method,headers=headers or {})
    with urllib.request.urlopen(req,timeout=timeout) as response:return json.load(response)
def stage(event):
    if event.get('tool')=='audit_permissions' and event.get('result',{}).get('data',{}).get('mode')=='755':return 'verify'
    return event.get('stage') or {'audit_permissions':'observe','set_permissions':'act'}.get(event.get('tool'),'observe')

def incident_job(job):
    path=JOBS/(job['id']+'.json');start=time.monotonic()
    result={}
    def execute():
        try:result['report']=request_json(WORKER+'/run','POST',{'X-Copilot-Test':'run','X-Job-ID':job['id']},timeout=100)
        except Exception as exc:result['error']=str(exc)
    try:
        job.update(status='running',stage='starting');write(path,job)
        thread=threading.Thread(target=execute,daemon=True);thread.start()
        while thread.is_alive():
            try:
                progress=request_json(WORKER+'/progress',timeout=2)
                if progress.get('job_id')==job['id']:
                    job['events']=progress['events']
                    if job['events']:
                        job['stage']=stage(job['events'][-1])
                        tool_events=[e for e in job['events'] if 'tool_calls' in e]
                        if tool_events:
                            job['total_calls']=tool_events[-1]['tool_calls'];job['remediation_attempts']=tool_events[-1]['repair_attempts']
                    write(path,job)
            except Exception:pass
            thread.join(.25)
        if 'error' in result:
            job.update(status='inconclusive',stage='terminal',error=result['error'],verification='Worker response unavailable. Inspect sandbox and worker before retrying.')
        else:
            report=result['report'];job['report']=report;job['events']=report.get('evidence',[])
            job['status']={'pass':'recovered','fail':'not recovered','blocked':'blocked'}.get(report.get('status'),'inconclusive')
            if job['status']=='recovered':
                v=report.get('verification',{})
                valid=(v.get('mode')=='755' and v.get('http_code')=='200' and v.get('body')=='copilot-sandbox-healthy' and report.get('cleanup',{}).get('status')=='pass' and report.get('tool_calls',999)<=3 and report.get('repair_attempts',999)<=1)
                if not valid:job.update(status='inconclusive',error='Worker returned pass without complete independent recovery evidence.')
            job.update(stage='terminal',cause=report.get('cause','Not established'),total_calls=report.get('tool_calls',0),remediation_attempts=report.get('repair_attempts',0),verification=report.get('verification'),cleanup=report.get('cleanup'),audit=report.get('audit_records',[]))
            write(REPORTS/'sandbox-latest.json',report)
            write(REPORTS/('sandbox-'+report['run_id']+'.json'),report)
        job.update(elapsed_ms=round((time.monotonic()-start)*1000),completed_at=now())
        write(path,job)
    except Exception as exc:
        job.update(status='inconclusive',stage='terminal',error=str(exc),completed_at=now());write(path,job)
    finally:LOCK.release()

# A restart never silently resumes a potentially modifying action.
for existing in all_jobs():
    if existing['status'] not in TERMINAL:
        existing.update(status='inconclusive',stage='terminal',error='Dashboard restarted during this run. Inspect worker and sandbox before retrying.',completed_at=now())
        write(JOBS/(existing['id']+'.json'),existing)

class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('X-Content-Type-Options','nosniff');self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY');super().end_headers()
    def reply(self,status,data):
        payload=json.dumps(data).encode();self.send_response(status)
        self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(payload)))
        self.end_headers();self.wfile.write(payload)
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=='/api/incidents':return self.reply(200,{'incidents':all_jobs()})
        if path.startswith('/api/incidents/'):
            job_id=path.split('/')[3];job=load(job_id)
            return self.reply(200,job) if job else self.reply(404,{'error':'Incident not found'})
        if path=='/api/targets':
            try:
                target=request_json(WORKER+'/status',timeout=20);target['checked_at']=now()
                return self.reply(200,{'targets':[target]})
            except Exception:return self.reply(200,{'targets':[{'target_id':'sysadmin-sandbox','status':'unavailable','observed':False,'checked_at':now()}]})
        if path in ('/api/tests/latest','/api/tests/sandbox/latest'):
            p=REPORTS/('latest.json' if path=='/api/tests/latest' else 'sandbox-latest.json')
            return self.reply(200,json.loads(p.read_text()) if p.exists() else {'results':[]})
        if path.startswith('/api/'):return self.reply(404,{'error':'Unknown endpoint'})
        if path=='/tests':self.path='/tests.html'
        # Serve only intended web assets, never backups or directory listings.
        if self.path.split('?')[0] not in ('/','/index.html','/app.js','/style.css','/tests.html','/tests.js','/connection.html','/connection.js'):
            return self.reply(404,{'error':'Not found'})
        super().do_GET()
    def do_POST(self):
        path=urlsplit(self.path).path
        origin=self.headers.get('Origin')
        if origin and urlsplit(origin).netloc!=self.headers.get('Host'):return self.reply(403,{'error':'Origin rejected'})
        if path=='/api/mcp-check':
            try:return self.reply(200,request_json(BRIDGE+'/api/mcp-check','POST',timeout=25))
            except Exception:return self.reply(502,{'ok':False,'error':'Existing connection bridge unavailable. Check copilot-connection services.'})
        if self.headers.get('X-Copilot-Test')!='run':return self.reply(403,{'error':'Required request header missing'})
        if path=='/api/incidents':
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=6000:raise ValueError('Invalid request size')
                data=json.loads(self.rfile.read(length))
                if not isinstance(data,dict):raise ValueError('Expected JSON object')
                if data.get('target_id')!='sysadmin-sandbox' or data.get('profile')!='web-root-mode-0700':raise ValueError('Unsupported target or profile')
                description=data.get('incident','')
                if not isinstance(description,str) or not 1<=len(description.strip())<=2000:raise ValueError('Incident description required (maximum 2000 characters)')
            except (ValueError,TypeError) as exc:return self.reply(400,{'error':str(exc)})
            if not LOCK.acquire(False):return self.reply(409,{'error':'Another run is active. Wait for it to finish.'})
            job={'id':str(uuid.uuid4()),'created_at':now(),'target_id':'sysadmin-sandbox','profile':'web-root-mode-0700','incident':description.strip(),'status':'queued','stage':'queued','mode':'live-scripted-integration','events':[],'total_calls':0,'remediation_attempts':0,'elapsed_ms':0,'phase1_acceptance':False}
            try:write(JOBS/(job['id']+'.json'),job)
            except Exception:LOCK.release();return self.reply(500,{'error':'Incident could not be saved. No run started.'})
            threading.Thread(target=incident_job,args=(job,),daemon=True).start()
            return self.reply(202,{'id':job['id'],'status':'queued'})
        if path not in ('/api/tests/run','/api/tests/sandbox'):return self.reply(404,{'error':'Unknown endpoint'})
        if not LOCK.acquire(False):return self.reply(409,{'error':'Another run is active'})
        try:
            if path=='/api/tests/sandbox':
                report=request_json(WORKER+'/run','POST',{'X-Copilot-Test':'run'},timeout=100)
                write(REPORTS/'sandbox-latest.json',report);write(REPORTS/('sandbox-'+report['run_id']+'.json'),report)
                return self.reply(200,report)
            p=subprocess.run([sys.executable,str(HERE/'run_tests.py')],cwd=HERE,capture_output=True,text=True,timeout=60)
            if p.returncode:return self.reply(500,{'error':'Test runner failed','detail':p.stderr[-2000:]})
            report=json.loads(p.stdout);write(REPORTS/'latest.json',report);write(REPORTS/(report['run_id']+'.json'),report)
            return self.reply(200,report)
        except Exception as exc:return self.reply(502,{'error':str(exc)[:1000]})
        finally:LOCK.release()

if __name__=='__main__':ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8080'))),partial(Handler,directory=str(WEB))).serve_forever()
