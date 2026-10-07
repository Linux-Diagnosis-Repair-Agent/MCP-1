"""
Append-only JSON audit trail.
Every tool request (including denials) produces one record.
"""

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from .config import AUDIT_DIR


def new_run_id() -> str:
    return str(uuid.uuid4())


def write_audit(
    *,
    run_id: str,
    target_id: str,
    tool_name: str,
    arguments: dict,
    policy_decision: str,
    policy_reason: Optional[str] = None,
    success: bool,
    error_code: Optional[str] = None,
    elapsed_ms: int = 0,
    extra: Optional[dict] = None,
) -> None:


    # Write one JSON line. Failures are logged to stderr but never crash the server.
    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "run_id": run_id,
        "target_id": target_id,
        "tool_name": tool_name,
        "arguments": arguments,
        "policy_decision": policy_decision,
        "policy_reason": policy_reason,
        "success": success,
        "error_code": error_code,
        "elapsed_ms": elapsed_ms,
    }
    if extra:
        record["extra"] = extra

    try:
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        path = AUDIT_DIR / f"audit-{day}.jsonl"
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, default=str) + "\n")
    except Exception as exc:  # noqa: BLE001
        # Never let audit failure take down the server
        print(f"[audit] WARNING: could not write audit record: {exc}", flush=True)