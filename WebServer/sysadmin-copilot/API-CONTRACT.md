# Proposed integration contract — not implemented

The website currently has no fetch/API calls. Its simulator is in web/app.js. Replace the simulator with a same-origin client only when the actual Python API exists. Tool names in demo records are placeholders; agree on them with the MCP developer. The dashboard talks to the orchestrator, never directly to Docker, the Proxmox API, or an unrestricted executor.

Suggested endpoints:

| Endpoint | Behavior |
| --- | --- |
| GET /api/targets | Return allowlisted target IDs and measured status, with source/timestamp. |
| POST /api/incidents | Accept explicit target_id and incident text; create a bounded run. |
| GET /api/incidents/{id} | Return current stage, counters, outcome, and sanitized report. |
| GET /api/incidents/{id}/events | SSE stream of ordered, sanitized audit events; support reconnect. |
| GET /api/incidents/{id}/report | Return durable JSON report. |

Do not include fault injection in the autonomous incident endpoint. Keep it in a separate operator/test workflow. Backend owns target uniqueness, per-target locks, typed tools, canonical path checks, default denial, command/output caps, subprocess termination, no repeated failing calls, and independent verification. Audits must persist before modifications; failures must block modification. Terminal statuses: recovered, not recovered, blocked, inconclusive.

Proposed report fields: schema_version, run_id, target_id, incident, evidence, cause, requested_actions, executed_actions, blocked_actions, verification, status, total_calls, remediation_attempts, elapsed_ms, audit. Audit entries should include timestamp, sanitized arguments, policy decision/reason, execution outcome, timeout flag, duration and resulting agent state. Never expose secrets or unlimited raw logs.

A real backend requires operator authentication, session authorization, CSRF protection for mutations, request-size limits, and private service access. Keep local model and MCP transport private. Add a same-origin /api reverse proxy only after these controls exist. Phase-two approvals, checkpoints, rollback and regression suites remain separate extensions.
