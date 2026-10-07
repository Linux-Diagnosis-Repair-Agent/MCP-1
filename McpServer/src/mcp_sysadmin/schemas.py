"""
Typed input/output contracts for every MCP tool.

Using Pydantic guarantees that the LLM can only send well-formed arguments 
and that every response has a predictable shape.
"""

from typing import Any, Optional, List, Literal
from pydantic import BaseModel, Field


class ToolResult(BaseModel):
    """
    Common envelope returned by every tool.
    The orchestrator and LLM always see the same fields.
    """
    success: bool
    target_id: str
    tool_name: str
    data: Optional[Any] = None
    error_code: Optional[str] = None
    message: Optional[str] = None
    elapsed_ms: int = 0
    truncated: bool = False


# Inspects file or directory existence, owner, group, and octal permission mode for approved paths.
class AuditPermissionsInput(BaseModel):
    target_id: str = Field(..., description="Exact container name or ID")
    path: str = Field(..., description="Absolute path inside the container")

# Traces symbolic link chains and detects missing, cyclic, or out-of-root targets.
class TraceSymlinkInput(BaseModel):
    target_id: str
    path: str
    max_depth: int = Field(default=10, ge=1, le=20)

# Retrieves filtered log lines for specified services up to a maximum of 50 lines.
class CheckLogsInput(BaseModel):
    target_id: str
    service: Literal["apache", "mariadb"]
    filter: Optional[str] = Field(default=None, description="Optional grep pattern")
    max_lines: int = Field(default=50, ge=1, le=50)

# Queries and returns normalized operational status for a designated service inside the target.
class ServiceStatusInput(BaseModel):
    target_id: str
    service: str

# Verifies whether a network port is bound and retrieves listener process metadata.
class VerifyPortInput(BaseModel):
    target_id: str
    port: int

# Dedicated repair tool that safely restores file or directory octal permission modes.
class SetPermissionsInput(BaseModel):
    target_id: str
    path: str
    mode: str = Field(..., pattern=r"^[0-7]{3,4}$", description="Octal mode, e.g. 755")

# Performs independent service or HTTP health checks following remediation.
class HealthCheckInput(BaseModel):
    target_id: str
    url: str = Field(default="http://127.0.0.1/", description="URL to probe inside container")

# Executes allowlisted binaries with explicit argument vectors under policy and timeout limits.
class BoundedExecInput(BaseModel):
    target_id: str
    binary: str
    args: List[str] = Field(default_factory=list)

# get_service_logs and return recent filtered logs for a service.
class GetServiceLogsInput(BaseModel):
    target_id: str = Field(..., description="Container name or ID")
    service: Literal["apache", "mariadb", "mysql", "php-fpm"] = Field(
        ..., description="Which service’s logs to read"
    )
    filter: Optional[str] = Field(
        default=None, description="Optional grep-style filter (safe subset)"
    )
    max_lines: int = Field(default=50, ge=1, le=50)


# get_permissions – inspect a single path (alias of audit_permissions).
class GetPermissionsInput(BaseModel):
    target_id: str
    path: str

# health_check – independent verification of a service or HTTP endpoint.
class HealthCheckInput(BaseModel):
    target_id: str
    service: Optional[str] = Field(
        default=None, description="Service name (apache2, mariadb, …)"
    )
    url: Optional[str] = Field(
        default="http://127.0.0.1/",
        description="HTTP URL to probe (used when service is a web server)"
    )

# get_allowed_paths – tell the LLM which paths it is allowed to touch.
class GetAllowedPathsInput(BaseModel):
    target_id: str

# start / restart / stop a service (bounded).
class ServiceControlInput(BaseModel):
    target_id: str
    service: str
    action: Literal["start", "restart", "stop", "reload"]

# execute_bounded_command – last-resort general command (heavily guarded).
class BoundedCommandInput(BaseModel):
    target_id: str
    binary: str
    args: List[str] = Field(default_factory=list)