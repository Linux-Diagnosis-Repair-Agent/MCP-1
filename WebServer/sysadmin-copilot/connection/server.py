import asyncio, json, os, time, uuid
from pathlib import Path
from typing import Dict, Any

from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.middleware.cors import CORSMiddleware

from mcp import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters

# Minimal persistence
DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
JOBS = DATA_DIR / "incidents"
JOBS.mkdir(parents=True, exist_ok=True)

TARGET_ID = os.environ.get("TARGET_ID", "sysadmin-sandbox")
HEALTH_URL = os.environ.get("HEALTH_URL", "http://127.0.0.1:8085/health")

# Connect to the dockerized MCP server via docker exec + stdio
SERVER_CONTAINER = os.environ.get("MCP_SERVER_CONTAINER", "mcp-server-1")
SERVER_CMD = [
    "docker", "exec", "-i", SERVER_CONTAINER, "python", "-m", "mcp_sysadmin.server"
]

# ---- helpers ----

def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

def load(job_id: str) -> Dict[str, Any] | None:
    path = JOBS / f"{job_id}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text())

def save(job: Dict[str, Any]):
    (JOBS / f"{job['id']}.json").write_text(json.dumps(job, indent=2))

async def mcp_call(tool: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    params = StdioServerParameters(command=SERVER_CMD[0], args=SERVER_CMD[1:])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool, arguments=arguments)
            failed = bool(getattr(result, "isError", False))
            content = [getattr(item, "text", None) for item in result.content]
            payload = None
            for c in result.content:
                if hasattr(c, "json") and c.json is not None:
                    payload = c.json
            return {"failed": failed, "content": content, "json": payload}

# ---- API routes ----

async def mcp_check(request):
    r = await mcp_call("llm_interface_test", {"echo_message": "Website connection successful"})
    return JSONResponse({"ok": not r.get("failed", False), "content": r.get("content", [])}, status_code=200 if not r.get("failed", False) else 502)

async def targets(request):
    # One target for now; ask MCP health_check
    r = await mcp_call("health_check", {"target_id": TARGET_ID, "url": HEALTH_URL})
    http = (r.get("json") or {}).get("data", {}).get("response_code")
    status = "healthy" if http in ("200", "301", "302") else ("unhealthy" if http else "unavailable")
    return JSONResponse({
        "targets": [{
            "target_id": TARGET_ID,
            "status": status,
            "observed": bool(http),
            "http_code": http,
            "checked_at": now_iso(),
        }]
    })

async def list_incidents(request):
    items = []
    for p in sorted(JOBS.glob("*.json")):
        try:
            items.append(json.loads(p.read_text()))
        except Exception:
            continue
    items.sort(key=lambda x: x.get("created_at",""), reverse=True)
    # Only return high-level fields that UI expects
    items = [{
        "id": j["id"],
        "target_id": j.get("target_id"),
        "status": j.get("status"),
        "created_at": j.get("created_at"),
        "total_calls": j.get("total_calls",0),
        "remediation_attempts": j.get("remediation_attempts",0),
        "elapsed_ms": j.get("elapsed_ms",0),
        "incident": j.get("incident",""),
    } for j in items]
    return JSONResponse({"incidents": items})

async def get_incident(request):
    job_id = request.path_params["job_id"]
    job = load(job_id)
    if not job:
        return JSONResponse({"error":"Incident not found"}, status_code=404)
    return JSONResponse(job)

async def create_incident(request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error":"Invalid JSON"}, status_code=400)

    job = {
        "id": uuid.uuid4().hex,
        "target_id": body.get("target_id") or TARGET_ID,
        "profile": body.get("profile") or "default",
        "incident": body.get("incident") or "web returns 403",
        "status": "running",
        "created_at": now_iso(),
        "events": [],
        "total_calls": 0,
        "remediation_attempts": 0,
        "elapsed_ms": 0,
    }
    save(job)

    async def run_flow():
        t0 = time.monotonic()
        try:
            # Observe
            job["events"].append({"stage":"observe","detail":"auditing permissions"})
            r1 = await mcp_call("audit_permissions", {"target_id": job["target_id"], "path": "/var/www/html"})
            job["total_calls"] += 1
            job["events"].append({"tool":"audit_permissions","result": r1.get("json")})

            # Verify health
            r2 = await mcp_call("health_check", {"target_id": job["target_id"], "url": HEALTH_URL})
            job["total_calls"] += 1
            job["events"].append({"tool":"health_check","result": r2.get("json")})
            http = (r2.get("json") or {}).get("data", {}).get("response_code")

            # If clearly unhealthy (403 or not 200/301/302), propose and apply fix
            if http not in ("200","301","302"):
                job["events"].append({"stage":"remediate","detail":"setting 755 on /var/www/html"})
                r3 = await mcp_call("set_permissions", {"target_id": job["target_id"], "path":"/var/www/html", "mode":"755"})
                job["remediation_attempts"] += 1
                job["total_calls"] += 1
                job["events"].append({"tool":"set_permissions","result": r3.get("json")})
                # Re-verify
                r4 = await mcp_call("health_check", {"target_id": job["target_id"], "url": HEALTH_URL})
                job["total_calls"] += 1
                job["events"].append({"tool":"health_check","result": r4.get("json")})
                http = (r4.get("json") or {}).get("data", {}).get("response_code")

            # Outcome
            job["elapsed_ms"] = int((time.monotonic()-t0)*1000)
            if http in ("200","301","302"):
                job["status"] = "recovered"
            else:
                job["status"] = "not recovered"
            save(job)
        except Exception as e:
            job["status"] = "blocked"
            job["error"] = str(e)
            job["elapsed_ms"] = int((time.monotonic()-t0)*1000)
            save(job)

    asyncio.create_task(run_flow())
    return JSONResponse({"id": job["id"]})

# --- External reporting endpoints (for CLI to stream events) ---
async def external_start(request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error":"Invalid JSON"}, status_code=400)
    job = {
        "id": uuid.uuid4().hex,
        "target_id": body.get("target_id") or TARGET_ID,
        "profile": body.get("profile") or "default",
        "incident": body.get("incident") or "manual LLM remediation",
        "status": "running",
        "created_at": now_iso(),
        "events": [],
        "total_calls": 0,
        "remediation_attempts": 0,
        "elapsed_ms": 0,
    }
    save(job)
    return JSONResponse({"id": job["id"]})

async def external_event(request):
    job_id = request.path_params["job_id"]
    job = load(job_id)
    if not job:
        return JSONResponse({"error":"Incident not found"}, status_code=404)
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error":"Invalid JSON"}, status_code=400)
    job.setdefault("events", []).append(body)
    # allow partial counters to be included
    if "total_calls" in body: job["total_calls"] = body["total_calls"]
    if "remediation_attempts" in body: job["remediation_attempts"] = body["remediation_attempts"]
    save(job)
    return JSONResponse({"ok": True})

async def external_finish(request):
    job_id = request.path_params["job_id"]
    job = load(job_id)
    if not job:
        return JSONResponse({"error":"Incident not found"}, status_code=404)
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error":"Invalid JSON"}, status_code=400)
    for k in ("status","total_calls","remediation_attempts","elapsed_ms","cause","verification","cleanup","error"):
        if k in body:
            job[k] = body[k]
    save(job)
    return JSONResponse({"ok": True})

routes = [
    Route("/api/mcp-check", mcp_check, methods=["POST"]),
    Route("/api/targets", targets, methods=["GET"]),
    Route("/api/incidents", list_incidents, methods=["GET"]),
    Route("/api/incidents", create_incident, methods=["POST"]),
    Route("/api/incidents/{job_id}", get_incident, methods=["GET"]),
    # External reporting
    Route("/api/incidents/external/start", external_start, methods=["POST"]),
    Route("/api/incidents/{job_id}/events", external_event, methods=["POST"]),
    Route("/api/incidents/{job_id}/finish", external_finish, methods=["POST"]),
]

app = Starlette(routes=routes)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_credentials=False, allow_methods=["*"], allow_headers=["*"]
)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

