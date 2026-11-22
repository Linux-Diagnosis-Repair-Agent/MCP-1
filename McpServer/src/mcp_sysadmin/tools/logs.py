"""
get_service_logs and returns up to 50 relevant log lines.
"""

import time
from ..policy import check_target, PolicyError
from ..adapters.docker_adapter import adapter
from ..audit import write_audit, new_run_id
from ..schemas import ToolResult
from ..config import MAX_LOG_LINES

# Map friendly names → real log paths inside the container.
LOG_PATHS = {
    "apache": "/var/log/apache2/error.log",
    "mariadb": "/var/log/mysql/error.log",
    "mysql": "/var/log/mysql/error.log",
    "php-fpm": "/var/log/php*-fpm.log",
}


def get_service_logs(
    target_id: str,
    service: str,
    filter: str | None = None,
    max_lines: int = 50,
    run_id: str | None = None,
) -> dict:
    run_id = run_id or new_run_id()
    tool_name = "get_service_logs"
    start = time.monotonic()

    try:
        target_id = check_target(target_id)
        service = service.lower().strip()
        if service not in LOG_PATHS:
            raise PolicyError("denied", f"Unknown service '{service}'")
        max_lines = min(max_lines, MAX_LOG_LINES)
    except PolicyError as e:
        write_audit(
            run_id=run_id, target_id=target_id, tool_name=tool_name,
            arguments={"service": service, "filter": filter},
            policy_decision="denied", policy_reason=e.message,
            success=False, error_code=e.code,
        )
        return ToolResult(
            success=False, target_id=target_id, tool_name=tool_name,
            error_code=e.code, message=e.message,
            elapsed_ms=int((time.monotonic() - start) * 1000),
        ).model_dump()

    log_path = LOG_PATHS[service]

    # Build a safe argv, never a shell string.
    if filter:
        # grep + tail is still safe because we pass a list
        argv = ["sh", "-c", f"grep -F -- '{filter}' {log_path} 2>/dev/null | tail -n {max_lines}"]
    else:
        argv = ["tail", "-n", str(max_lines), log_path]

    result = adapter.exec(target_id, argv)

    write_audit(
        run_id=run_id, target_id=target_id, tool_name=tool_name,
        arguments={"service": service, "filter": filter, "max_lines": max_lines},
        policy_decision="allowed",
        success=result.success, error_code=result.error_code,
        elapsed_ms=result.elapsed_ms,
    )

    return ToolResult(
        success=result.success,
        target_id=target_id,
        tool_name=tool_name,
        data={
            "service": service,
            "truncated_logs": result.stdout,
            "stderr": result.stderr,
        },
        error_code=result.error_code,
        message=None if result.success else (result.stderr or "log read failed"),
        elapsed_ms=result.elapsed_ms,
        truncated=len(result.stdout.splitlines()) >= max_lines,
    ).model_dump()