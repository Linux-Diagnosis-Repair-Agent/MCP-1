# Functional scripted recovery dashboard

This update replaces the simulated main dashboard with a functional interface to the verified permission-recovery script. It adds asynchronous incidents, observed progress, measured sandbox health, durable reports, JSON export, and links to the existing tests and MCP connection check.

## Prerequisites

Existing MCP-1 repository on the school VM, TestDashboard add-on, running docker-mcp-server-1 and sysadmin-sandbox containers, and the copilot-connection stack/network. The sandbox must start with mode 755 and /health returning HTTP 200 and copilot-sandbox-healthy. The worker still uses actual installed permission tools in docker-mcp-server-1. Component tests use the repository source copied when building the dashboard image. This update does not modify MCP, LLM, sandbox configuration, or policy source.

## Install

In Windows PowerShell, with this ZIP downloaded into Downloads:

```powershell
scp "C:\Users\jacob\Downloads\MCP-1-Functional-Demo.zip" mcp-1-sysadmin@10.74.42.20:/home/mcp-1-sysadmin/
```

In the school VM terminal:

```bash
cd ~/MCP-1
backup_dir="$HOME/copilot-demo-backup-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$backup_dir"
cp -a TestDashboard "$backup_dir/"
cp -a WebServer/sysadmin-copilot/web "$backup_dir/web"
python3 -m zipfile -e ~/MCP-1-Functional-Demo.zip .
docker compose -p copilot-tests -f TestDashboard/compose.demo.yaml up -d --build --force-recreate
docker compose -p copilot-tests -f TestDashboard/compose.demo.yaml ps
```

Use project copilot-tests so the existing report volume and port are preserved. Force recreation restarts the worker with the new streaming implementation; do not deploy during a live test. If the external copilot-connection_backend network is missing, start the existing connection stack using its existing compose.connection.yaml before retrying. The dashboard proxies the exact /api/mcp-check endpoint to that existing bridge. No Docker socket is mounted in the dashboard container.

Keep the Windows SSH tunnel open:

```powershell
ssh -N -L 18081:127.0.0.1:8081 mcp-1-sysadmin@10.74.42.20
```

If that forward is already running, keep using it. Open http://localhost:18081/ and refresh with Ctrl+F5.

## Demonstration

1. Overview: select Refresh health. Confirm mode 755 and HTTP 200 from a measured observation.
2. New incident: the only accepted target is sysadmin-sandbox and the only profile is web-root-mode-0700. Operator notes are descriptive and never executed.
3. Select Run scripted recovery. The worker verifies the baseline, injects mode 700, confirms 403, inspects through the permission tool, states the fixed cause, repairs through set_permissions, verifies mode/body/HTTP independently, and cleans up.
4. Activity shows observed worker events rather than a timed simulation. A fast run may finish between browser polls; all observed events remain in its final report.
5. Open recovery report. Confirm verification and cleanup. Export JSON.
6. Refresh the page or restart the dashboard and reopen the report from Recent incidents or Recovery reports. Completed reports persist in the reports volume. A run interrupted by a dashboard restart becomes inconclusive and is not automatically replayed.
7. Run tests opens the component/live check page. Check MCP connection uses the separate llm_interface_test service through the existing bridge from this same website address.

The new incident history contains runs launched from New incident. Earlier standalone component/live reports remain available through the test page's latest-report endpoints, but are not imported into incident history.

## Status and limits

A recovered incident requires the worker's pass, mode 755, HTTP 200, expected body, successful cleanup, and counters within the three-call/one-repair limits. Missing evidence results in inconclusive. The UI displays blocked, not recovered and inconclusive rather than inventing success. API origin/header validation, exact target/profile checks, and a run lock prevent arbitrary command requests and overlapping runs within this deployment. Do not operate a second worker against the same sandbox.

The repair script invokes MCP tool implementations directly inside the MCP container. No model inference or MCP protocol session participates in recovery. The separate connection check exercises MCP transport. This is a functional scripted demonstration, not full model-driven STP TC08 acceptance.

The internal worker receives the Docker socket and therefore has powerful Docker authority. Its endpoint accepts only this fixed workflow, has no published port, and is accessible on an internal Docker network. The website/API stays bound to VM loopback and has no application user authentication. Access through SSH/VPN. Production access controls and remaining executor/policy hardening are separate work.

Five-second operator client timeouts and a three-second curl timeout are configured. The existing MCP Docker adapter does not guarantee remote process termination. A 90-second worker deadline latches further runs until operator inspection and worker restart. A dashboard response timeout or restart does not prove that the remote process stopped. Inspect remote execution and verify the sandbox before retrying. Normal cleanup restores only /var/www/html on sysadmin-sandbox and verifies it.

## Troubleshooting

```bash
cd ~/MCP-1
docker compose -p copilot-tests -f TestDashboard/compose.demo.yaml logs --tail=80 tests sandbox-worker
```

If needed, restore the disposable sandbox manually:

```bash
docker exec sysadmin-sandbox chmod 755 /var/www/html
docker exec sysadmin-sandbox curl --silent --show-error --max-time 3 http://127.0.0.1/health
```

Reports have no automatic retention policy in this demonstration. Export and back them up. The old test-only/live compose files remain on disk for rollback but must not be started alongside compose.demo.yaml under a different project using the same port or sandbox.

## Validation performed

Python and JavaScript syntax checks. Exercised the HTTP API with a local fake worker replaying the supplied verified sandbox report: real asynchronous progress delivery, duplicate-run rejection, exact target validation, origin rejection, durable report/history after restart, MCP bridge routing, failed recovery, and incomplete-evidence rejection. Exercised worker payload logic with mocked execution: success with correlated audits, failed verification/cleanup, and audit-preflight failure. Exercised frontend logic with a DOM stub for health display, submission, terminal result, history, and export availability. These checks do not constitute a new live sandbox run. Rendered browser QA and Docker deployment require verification on the school VM.
