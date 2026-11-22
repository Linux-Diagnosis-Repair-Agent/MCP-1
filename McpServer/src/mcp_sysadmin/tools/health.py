""" 
Independent post-repair verification.
"""

import time
from ..policy import check_target, check_service, PolicyError
from ..adapters.docker_adapter import adapter
from ..audit import write_audit, new_run_id
from ..schemas import ToolResult


def health_check(
    target_id: str,
    service: str | None = None,
    url: str = "http://127.0.0.1/",
    run_id: str | None = None,
) -> dict:
    run_id = run_id or new_run_id()
    tool_name = "health_check"
    start = time.monotonic()

    try:
        target_id = check_target(target_id)
        if service:
            service = check_service(service)
    except PolicyError as e:
        write_audit(
            run_id=run_id, target_id=target_id, tool_name=tool_name,
            arguments={"service": service, "url": url},
            policy_decision="denied", policy_reason=e.message,
            success=False, error_code=e.code,
        )
        return ToolResult(
            success=False, target_id=target_id, tool_name=tool_name,
            error_code=e.code, message=e.message,
            elapsed_ms=int((time.monotonic() - start) * 1000),
        ).model_dump()

    # If a web-ish service → curl the URL.
    # Else → systemctl is-active.
    if service in {"apache2", "httpd", "apache"} or (service is None and url):
        argv = ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "3", url]
        result = adapter.exec(target_id, argv)
        active = result.success and result.stdout.strip() in {"200", "301", "302"}
        response_code = result.stdout.strip() if result.success else None
        error = result.stderr
    else:
        argv = ["systemctl", "is-active", service]
        result = adapter.exec(target_id, argv)
        active = result.success and result.stdout.strip() == "active"
        response_code = None
        error = result.stderr

    write_audit(
        run_id=run_id, target_id=target_id, tool_name=tool_name,
        arguments={"service": service, "url": url},
        policy_decision="allowed",
        success=result.success, error_code=result.error_code,
        elapsed_ms=result.elapsed_ms,
    )

    return ToolResult(
        success=True,          # The check itself succeeded.
        target_id=target_id,
        tool_name=tool_name,
        data={
            "service": service,
            "active": active,
            "response_code": response_code,
            "error": error,
        },
        elapsed_ms=result.elapsed_ms,
    ).model_dump()