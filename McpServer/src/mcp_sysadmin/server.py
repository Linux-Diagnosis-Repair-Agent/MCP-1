"""
MCPServer entry-point.

Registers every tool with a clear docstring so the LLM understands when to call it.
This is the only process the orchestrator / local LLM ever talks to.
"""
import logging
import sys
from mcp.server.mcpserver import MCPServer
from .tools import health as health_tool
from .tools import logs as logs_tool
from .tools import meta as meta_tool
from .tools import permissions as permissions_tool
from .tools import service as service_tool
from .tools import test as test_tool

# Configure logging to sys.stderr so MCP stdio communication (stdout) is not disrupted
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("mcp_sysadmin")
# Create the MCP server instance.
mcp = MCPServer(
    name="SysAdmin-Copilot",
    instructions="You are a Linux triage sysadmin agent." 
)

"""
Tool registration
The decorator automatically builds the JSON schema from the function signature and docstring.
"""

@mcp.tool()
def get_service_logs(target_id: str, service: str, filter: str = None, max_lines: int = 50) -> dict:
    
    """Return the most recent log lines for a service (apache, mariadb, …). Max 50 lines."""
    logger.info("Executing get_service_logs for target=%s service=%s", target_id, service)
    return logs_tool.get_service_logs(target_id, service, filter, max_lines)

@mcp.tool()
def audit_permissions(target_id: str, path: str) -> dict:
    """Inspect existence, type, owner, group and mode of a path."""
    logger.info("Executing get_permissions for target=%s path=%s", target_id, path)
    return permissions_tool.audit_permissions(target_id, path)

@mcp.tool()
def health_check(target_id: str, service: str = None, url: str = "http://127.0.0.1/") -> dict:
    """Check whether a service is healthy (systemctl or HTTP probe)."""
    logger.info("Executing health_check for target=%s service=%s url=%s", target_id, service, url)
    return health_tool.health_check(target_id, service, url)

@mcp.tool()
def get_allowed_paths(target_id: str) -> dict:
    """Return the list of path roots the agent is allowed to inspect or modify."""
    logger.info("Executing get_allowed_paths for target=%s", target_id)
    return meta_tool.get_allowed_paths(target_id)

# Remediation
@mcp.tool()
def set_permissions(target_id: str, path: str, mode: str) -> dict:
    """Change the permission mode of an approved path (e.g. 755)."""
    logger.info("Executing set_permissions for target=%s path=%s mode=%s", target_id, path, mode)
    return permissions_tool.set_permissions(target_id, path, mode)

@mcp.tool()
def service_control(target_id: str, service: str, action: str) -> dict:
    """Start, restart, stop or reload an allowed service."""
    logger.info("Executing service_control for target=%s service=%s action=%s", target_id, service, action)
    return service_tool.service_control(target_id, service, action)

@mcp.tool()
def llm_interface_test(echo_message: str = "Interface Connection Successful") -> dict:
    """A simple interface test tool to verify the connection between the LLM and the MCP server."""
    logger.info("Executing llm_interface_test with echo_message=%s", echo_message)
    return test_tool.llm_interface_test(echo_message)


if __name__ == "__main__":
    logger.info("Starting SysAdmin-Copilot MCP server...")
    mcp.run()