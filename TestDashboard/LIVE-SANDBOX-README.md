# Live scripted permission recovery check

Prerequisites: existing TestDashboard add-on, running docker-mcp-server-1 container with Docker CLI/socket access, and healthy disposable sysadmin-sandbox at mode 755 with /health returning HTTP 200 and exactly copilot-sandbox-healthy. No other target or user-defined command is accepted.

## Install update

From the school VM terminal, after copying the update ZIP to your home directory:

```bash
cd ~/MCP-1
cp -a TestDashboard "$HOME/TestDashboard-backup-$(date +%Y%m%d-%H%M%S)"
python3 -m zipfile -e ~/MCP-1-Live-Sandbox-Update.zip .
docker compose -p copilot-tests -f TestDashboard/compose.live.yaml up -d --build
docker compose -p copilot-tests -f TestDashboard/compose.live.yaml ps
```

Use the same project name copilot-tests to retain the existing reports volume and replace the old tests service rather than competing for port 8081. The original connection stack stays separate. Rebuilding this deployment does not rebuild the original MCP container: the live check uses the permissions tools actually installed in docker-mcp-server-1, while component checks use the current repository source copied at build time.

Keep the existing SSH forward to VM port 8081 open, visit http://localhost:18081/tests.html and refresh. Select Run sandbox recovery check. Download its separate report. Component and live reports are separate; the prior TC08 blocked component row remains intentional.

## Meaning of results

A live pass confirms a deterministic scripted integration check using actual tool functions inside the existing MCP container. The script records image identity, baseline and fault observations, diagnosis, requested/executed/blocked actions, three MCP tool calls maximum, one repair attempt maximum, independent HTTP/body/mode verification, audit records with a shared run ID, elapsed time, and cleanup verification. No model inference or MCP protocol session participates. This must not be presented as completion of the full STP TC08 model-driven bounded recovery workflow or Phase 1 acceptance. Independent HTTP verification checks both code and body, not merely command success.

The worker has Docker socket access and therefore has powerful VM-level Docker authority. Its only HTTP action is the fixed sandbox check. It is a separate service on an internal network with no published port; the website container has no Docker socket. Do not publish the worker or mount its socket into the website. Only run one test deployment against this sandbox at a time and avoid concurrent manual sandbox changes.

Tool audit persistence is verified before fault injection and repair, and audit results are correlated afterward. This preflight does not fix production audit failure behavior or existing adapter timeout/symlink issues. Terminal worker deadline (90 seconds) does not guarantee docker exec server-process termination. After a timeout, the worker refuses further runs until an operator inspects the sandbox/remote process and restarts the worker. Inner operator commands use five-second client timeouts and curl has its own three-second limit. Normal success and failure paths attempt baseline restoration and verify it independently. If cleanup fails, restore only the disposable sandbox manually:

```bash
docker exec sysadmin-sandbox chmod 755 /var/www/html
docker exec sysadmin-sandbox curl --silent --show-error --max-time 3 http://127.0.0.1/health
```

## Logs and verification

```bash
cd ~/MCP-1
docker compose -p copilot-tests -f TestDashboard/compose.live.yaml logs --tail=60 tests sandbox-worker
```

Python syntax and JavaScript syntax checked. Locally exercised HTTP component-runner routes and worker logic with mocked execution, including successful recovery, failed verification/cleanup, and audit-preflight denial. Actual Docker build and live sandbox execution require verification on the school VM.
