import asyncio
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def run_test():
    # Parameters to connect to the dockerized server
    # Since we are running this script ON the VM, we can use docker exec
    server_params = StdioServerParameters(
        command="docker",
        args=["exec", "-i", "docker-mcp-server-1", "python", "-m", "mcp_sysadmin.server"],
        env=None
    )

    print("Connecting to MCP server...")
    try:
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                # Initialize the session
                await session.initialize()
                print("Connection initialized.")

                # List available tools
                tools = await session.list_tools()
                print(f"Available tools: {[tool.name for tool in tools.tools]}")

                # Call the llm_interface_test tool
                print("Calling llm_interface_test...")
                result = await session.call_tool("llm_interface_test", arguments={"echo_message": "Hello from Test Script!"})
                print(f"Result: {result.content[0].text}")

    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(run_test())
