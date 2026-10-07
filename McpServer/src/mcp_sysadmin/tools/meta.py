"""
Let the LLM discover the policy boundary.
"""

import time
from ..policy import check_target, PolicyError
from ..config import APPROVED_PATH_ROOTS
from ..audit import write_audit, new_run_id
from ..schemas import ToolResult


def get_allowed_paths(target_id: str, run_id: str | None = None) -> dict:
    run_id = run_id or new_run_id()
    tool_name = "get_allowed_paths"
    start = time.monotonic()

    try:
        target_id = check_target(target_id)
    except PolicyError as e:
        write_audit(
            run_id=run_id, target_id=target_id, tool_name=tool_name,
            arguments={}, policy_decision="denied", policy_reason=e.message,
            success=False, error_code=e.code,
        )
        return ToolResult(
            success=False, target_id=target_id, tool_name=tool_name,
            error_code=e.code, message=e.message,
            elapsed_ms=int((time.monotonic() - start) * 1000),
        ).model_dump()

    write_audit(
        run_id=run_id, target_id=target_id, tool_name=tool_name,
        arguments={}, policy_decision="allowed", success=True, elapsed_ms=0,
    )

    return ToolResult(
        success=True,
        target_id=target_id,
        tool_name=tool_name,
        data={"allowed_paths": APPROVED_PATH_ROOTS},
        elapsed_ms=int((time.monotonic() - start) * 1000),
    ).model_dump()