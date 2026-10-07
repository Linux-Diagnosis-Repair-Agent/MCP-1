"""
start / restart / stop / reload (bounded).
"""

import time
from ..policy import check_target, check_service, PolicyError
from ..adapters.docker_adapter import adapter
from ..audit import write_audit, new_run_id
from ..schemas import ToolResult


def service_control(
    target_id: str,
    service: str,
    action: str,
    run_id: str | None = None,
) -> dict:
    run_id = run_id or new_run_id()
    tool_name = "service_control"
    start = time.monotonic()

    try:
        target_id = check_target(target_id)
        service = check_service(service)
        if action not in {"start", "restart", "stop", "reload"}:
            raise PolicyError("denied", f"Action '{action}' not allowed")
    except PolicyError as e:
        write_audit(
            run_id=run_id, target_id=target_id, tool_name=tool_name,
            arguments={"service": service, "action": action},
            policy_decision="denied", policy_reason=e.message,
            success=False, error_code=e.code,
        )
        return ToolResult(
            success=False, target_id=target_id, tool_name=tool_name,
            error_code=e.code, message=e.message,
            elapsed_ms=int((time.monotonic() - start) * 1000),
        ).model_dump()

    # Prefer systemctl, but fall back to service command if needed.
    argv = ["systemctl", action, service]
    result = adapter.exec(target_id, argv)

    write_audit(
        run_id=run_id, target_id=target_id, tool_name=tool_name,
        arguments={"service": service, "action": action},
        policy_decision="allowed",
        success=result.success, error_code=result.error_code,
        elapsed_ms=result.elapsed_ms,
    )

    return ToolResult(
        success=result.success,
        target_id=target_id,
        tool_name=tool_name,
        data={"service": service, "action": action, "stdout": result.stdout, "stderr": result.stderr},
        error_code=result.error_code,
        message=None if result.success else (result.stderr or f"{action} failed"),
        elapsed_ms=result.elapsed_ms,
    ).model_dump()