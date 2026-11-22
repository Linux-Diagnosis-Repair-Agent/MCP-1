# STP component test dashboard

This add-on runs actual unittest assertions against the repository's MCP Python functions. It mocks only execution and audit dependencies as prescribed by the STP. It makes no Docker API calls, launches no LLM, and does not repair any container. The test-only adapter seam is installed inside an isolated runner subprocess; production code is unchanged.

## Install on the school VM

Copy MCP-1-Test-Runner-Addon.zip into your home directory. From the VM terminal:

```bash
cd ~/MCP-1
python3 -m zipfile -e ~/MCP-1-Test-Runner-Addon.zip .
python3 TestDashboard/install.py
docker compose -p copilot-tests -f TestDashboard/compose.yaml up -d --build
docker compose -p copilot-tests -f TestDashboard/compose.yaml ps
curl -sS -X POST -H 'X-Copilot-Test: run' http://127.0.0.1:8081/api/tests/run
```

This only adds TestDashboard/, tests.html, and tests.js, then patches the sidebar with a backup. It does not replace your bridge, connection page, original compose files, MCP tools, or previous Docker stacks. Start it from the repository root that contains McpServer/, LLM/, and WebServer/. Docker needs to download the Python base image and dependencies during build. No sudo or Docker socket mount is required. The add-on starts a separate copy of your dashboard on VM loopback port 8081. The existing port 8080 deployment continues separately.

On Windows, open a separate PowerShell window:

```powershell
ssh -N -L 18081:127.0.0.1:8081 mcp-1-sysadmin@SCHOOL_VM_ADDRESS
```

Use your actual VM address and school VPN if required. Leave SSH open and visit http://localhost:18081/. Select Run component tests in the sidebar, or open http://localhost:18081/tests.html. The existing Check MCP connection link may not work in this separate deployment because its bridge is intentionally not included. Continue using your existing port-8080 stack for that check.

## Test coverage and results

On the exact uploaded MCP-1-main source, verified locally:

- TC01–TC07: pass, including separate HTTP 200, 301 and 302 subtests, alias comparison, and independent denial calls.
- EXTRA_long_single_line: fail. logs.py uses character count to set the truncation flag. One long line is incorrectly flagged.
- EXTRA_nonweb_service: fail. health.py uses the nonempty default URL for MariaDB, selecting curl instead of systemctl.
- TC08: blocked, not executed. The uploaded fault injector is empty and there is no complete bounded recovery orchestrator or configured live sandbox workflow in this snapshot. Do not report Phase 1 acceptance based on this suite.

Results are computed each run. There are no hard-coded pass/fail outcomes for component tests. Reports contain timestamp, run ID, source SHA-256, assertion errors, captured tool results and mocked audit arguments. The durable Docker volume retains latest.json and up to 50 run reports. The UI exports a JSON copy. Mock elapsed_ms fixtures are not performance measurements.

TC02 checks the exact benign command required by the supplied plan. It does not execute grep/tail or establish shell-injection safety. The current production logs.py interpolates filter text into sh -c; do not expose arbitrary log-filter input or real remediation based on these component results. More-than-50-line execution tests and full timeout/audit-persistence/authorization coverage remain outside this component add-on. Path denial fixtures replace canonicalize_path, so they do not establish actual symlink isolation.

## Update, inspect, stop

After source changes, rebuild so the new snapshot is tested:

```bash
cd ~/MCP-1
docker compose -p copilot-tests -f TestDashboard/compose.yaml up -d --build
docker compose -p copilot-tests -f TestDashboard/compose.yaml logs --tail=60 tests
```

Stop only this add-on:

```bash
docker compose -p copilot-tests -f TestDashboard/compose.yaml down
```

Do not add --volumes if you want to keep reports. Server access stays bound to VM loopback; this small local development server is not a replacement for authenticated production hosting.

## Authoring verification

Ran the component suite and checked HTTP page delivery, execution API, latest-report persistence, missing-header denial and cross-origin denial. JavaScript passes node --check. Docker build and rendered-browser checks were not available in the authoring environment; deployment must be verified on the school VM.
