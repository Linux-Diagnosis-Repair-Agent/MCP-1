from mcp.server.mcpserver import MCPServer
from mcp_sysadmin.tools.test import llm_interface_test

server = MCPServer(name="Copilot Connection Test")
server.tool()(llm_interface_test)

if __name__ == "__main__":
    import asyncio
    asyncio.run(server.run_streamable_http_async(
        host="0.0.0.0",
        port=8000,
    ))
