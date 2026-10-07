"""
Deny-by-default security gate.

Every tool MUST call these helpers before any side effect.
"""

import os
import re
from typing import List, Tuple
from .config import (
    ALLOWED_TARGET_CONTAINERS,
    APPROVED_PATH_ROOTS,
    ALLOWED_BINARIES,
    ALLOWED_SERVICES,
    ALLOWED_PORTS,
)


class PolicyError(Exception):
    """
    Raised when a request violates policy.
    Carries a machine-readable code.
    """
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def check_target(target_id: str) -> str:
    """
    Ensure the requested container is on the allow-list.
    Returns the cleaned target_id or raises PolicyError.
    """
    target_id = target_id.strip()
    if not target_id:
        raise PolicyError("ambiguous_target", "target_id is empty")
    if target_id not in ALLOWED_TARGET_CONTAINERS:
        raise PolicyError(
            "denied",
            f"Target '{target_id}' is not in the allowed container list"
        )
    return target_id


def canonicalize_path(path: str) -> str:
    """
    Normalize a path and reject anything that tries to escape the approved paths.
    """
    if not path.startswith("/"):
        raise PolicyError("denied", "Only absolute paths are allowed")

    # Collapse .. and // 
    normalized = os.path.normpath(path)

    # After normpath a leading ".." would have been removed, but we still double-check.
    if ".." in normalized.split(os.sep):
        raise PolicyError("denied", "Path traversal detected")

    # Must live under at least one approved root.
    if not any(normalized == root or normalized.startswith(root + "/") for root in APPROVED_PATH_ROOTS):
        raise PolicyError(
            "denied",
            f"Path '{normalized}' is outside approved roots: {APPROVED_PATH_ROOTS}"
        )
    return normalized


def validate_binary_and_args(binary: str, args: List[str]) -> Tuple[str, List[str]]:
    """
    Allow list the executable and reject any shell metacharacters in the argument vector.
    """
    binary = binary.strip()
    if binary not in ALLOWED_BINARIES:
        raise PolicyError("denied", f"Binary '{binary}' is not allowed")

    # Characters that would be dangerous if we ever used shell=True.
    dangerous = re.compile(r"[;|&`$()<>]")
    for a in args:
        if dangerous.search(a):
            raise PolicyError("denied", f"Argument contains shell metacharacters: {a}")

    return binary, args


def check_service(service: str) -> str:
    service = service.strip().lower()
    if service not in ALLOWED_SERVICES:
        raise PolicyError("denied", f"Service '{service}' is not allowed")
    return service


def check_port(port: int) -> int:
    if port not in ALLOWED_PORTS:
        raise PolicyError("denied", f"Port {port} is not allowed")
    return port