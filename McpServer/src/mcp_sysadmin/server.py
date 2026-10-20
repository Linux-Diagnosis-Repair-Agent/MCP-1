"""
MCPServer entry-point.

Registers every tool with a clear docstring so the LLM understands when to call it.
This is the only process the orchestrator / local LLM ever talks to.
"""

from mcp.server.mcpserver import MCPServer
from .tools.permissions import audit_permissions, set_permissions, get_permissions
from .tools.logs import get_service_logs
from .tools.health import health_check
from .tools.meta import get_allowed_paths
from .tools.service import service_control
from .tools.test import llm_interface_test

# Create the MCP server instance.
mcp = MCPServer(
    name="SysAdmin-Copilot",
    instructions="You are a Linux sysadmin agent. ..." # What ever you want to tell the LLM.
)

"""
Tool registration
The decorator automatically builds the JSON schema from the function signature and docstring.
"""
# Read-only / diagnostic
@mcp.tool()
def get_service_logs(target_id: str, service: str, filter: str = None, max_lines: int = 50) -> dict:
    """Return the most recent log lines for a service (apache, mariadb, …). Max 50 lines."""
    return get_service_logs(target_id, service, filter, max_lines)

@mcp.tool()
def get_permissions(target_id: str, path: str) -> dict:
    """Inspect existence, type, owner, group and mode of a path."""
    return get_permissions(target_id, path)

@mcp.tool()
def health_check(target_id: str, service: str = None, url: str = "http://127.0.0.1/") -> dict:
    """Check whether a service is healthy (systemctl or HTTP probe)."""
    return health_check(target_id, service, url)

@mcp.tool()
def get_allowed_paths(target_id: str) -> dict:
    """Return the list of path roots the agent is allowed to inspect or modify."""
    return get_allowed_paths(target_id)

# Remediation
@mcp.tool()
def set_permissions(target_id: str, path: str, mode: str) -> dict:
    """Change the permission mode of an approved path (e.g. 755)."""
    return set_permissions(target_id, path, mode)

@mcp.tool()
def service_control(target_id: str, service: str, action: str) -> dict:
    """Start, restart, stop or reload an allowed service."""
    return service_control(target_id, service, action)

@mcp.tool()
def llm_interface_test(echo_message: str = "Interface Connection Successful") -> dict:
    """A simple interface test tool to verify the connection between the LLM and the MCP server."""
    return llm_interface_test(echo_message)


if __name__ == "__main__":
    mcp.run()