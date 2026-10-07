"""
audit_permissions  - read-only inspection
set_permissions    - bounded remediation
"""

import time
from ..policy import check_target, canonicalize_path, PolicyError
from ..adapters.docker_adapter import adapter
from ..audit import write_audit, new_run_id
from ..schemas import ToolResult


def audit_permissions(target_id: str, path: str, run_id: str | None = None) -> dict:
    """
    Return file type, owner, group and mode for an approved path.
    """
    run_id = run_id or new_run_id()
    tool_name = "audit_permissions"
    start = time.monotonic()

    try:
        target_id = check_target(target_id)
        path = canonicalize_path(path)
    except PolicyError as e:
        write_audit(
            run_id=run_id,
            target_id=target_id,
            tool_name=tool_name,
            arguments={"path": path},
            policy_decision="denied",
            policy_reason=e.message,
            success=False,
            error_code=e.code,
        )
        return ToolResult(
            success=False,
            target_id=target_id,
            tool_name=tool_name,
            error_code=e.code,
            message=e.message,
            elapsed_ms=int((time.monotonic() - start) * 1000),
        ).model_dump()

    # Use `stat` – safe, allow-listed binary
    argv = ["stat", "-c", "%F|%U|%G|%a|%n", path]
    result = adapter.exec(target_id, argv)

    write_audit(
        run_id=run_id,
        target_id=target_id,
        tool_name=tool_name,
        arguments={"path": path},
        policy_decision="allowed",
        success=result.success,
        error_code=result.error_code,
        elapsed_ms=result.elapsed_ms,
    )

    if not result.success:
        return ToolResult(
            success=False,
            target_id=target_id,
            tool_name=tool_name,
            error_code=result.error_code,
            message=result.stderr or "stat failed",
            elapsed_ms=result.elapsed_ms,
        ).model_dump()

    # Parse "regular file|www-data|www-data|755|/var/www/html"
    parts = result.stdout.strip().split("|")
    data = {
        "file_type": parts[0] if len(parts) > 0 else None,
        "owner": parts[1] if len(parts) > 1 else None,
        "group": parts[2] if len(parts) > 2 else None,
        "mode": parts[3] if len(parts) > 3 else None,
        "path": parts[4] if len(parts) > 4 else path,
        "raw": result.stdout.strip(),
    }

    return ToolResult(
        success=True,
        target_id=target_id,
        tool_name=tool_name,
        data=data,
        elapsed_ms=result.elapsed_ms,
        truncated=False,
    ).model_dump()


def set_permissions(target_id: str, path: str, mode: str, run_id: str | None = None) -> dict:
    """
    Bounded remediation tool.
    Restores a known good mode.
    """
    run_id = run_id or new_run_id()
    tool_name = "set_permissions"
    start = time.monotonic()

    try:
        target_id = check_target(target_id)
        path = canonicalize_path(path)
        # mode already validated by Pydantic pattern
    except PolicyError as e:
        write_audit(
            run_id=run_id,
            target_id=target_id,
            tool_name=tool_name,
            arguments={"path": path, "mode": mode},
            policy_decision="denied",
            policy_reason=e.message,
            success=False,
            error_code=e.code,
        )
        return ToolResult(
            success=False,
            target_id=target_id,
            tool_name=tool_name,
            error_code=e.code,
            message=e.message,
            elapsed_ms=int((time.monotonic() - start) * 1000),
        ).model_dump()

    argv = ["chmod", mode, path]
    result = adapter.exec(target_id, argv)

    write_audit(
        run_id=run_id,
        target_id=target_id,
        tool_name=tool_name,
        arguments={"path": path, "mode": mode},
        policy_decision="allowed",
        success=result.success,
        error_code=result.error_code,
        elapsed_ms=result.elapsed_ms,
    )

    return ToolResult(
        success=result.success,
        target_id=target_id,
        tool_name=tool_name,
        data={"path": path, "mode": mode, "stdout": result.stdout, "stderr": result.stderr},
        error_code=result.error_code,
        message=None if result.success else (result.stderr or "chmod failed"),
        elapsed_ms=result.elapsed_ms,
    ).model_dump()

def get_permissions(target_id: str, path: str, run_id: str | None = None) -> dict:
    return audit_permissions(target_id, path, run_id=run_id)