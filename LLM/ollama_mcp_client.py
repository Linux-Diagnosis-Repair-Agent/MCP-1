import asyncio
import json
import ollama
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# System prompt guiding the LLM's behavior
SYSTEM_PROMPT = (
    "You are a cautious Linux triage sysadmin agent operating via an MCP server.\n"
    "- Target: only the container named 'sysadmin-sandbox'.\n"
    "- Policy: default-deny. Only touch approved paths and services exposed by tools. Never assume shell access.\n"
    "- Tool discipline: call tools only when needed to gather evidence or perform a bounded, reversible change. Never call 'llm_interface_test' unless explicitly asked to check connection.\n"
    "- Workflow: 1) Observe (get_service_logs, audit_permissions, health_check). 2) Propose the minimal safe fix (e.g., set_permissions to 755) with reasoning. 3) Perform at most one bounded remediation per step. 4) Independently verify recovery (health_check, audit_permissions).\n"
    "- Output: be concise; list used tools, key results, and next action. Do not reveal chain-of-thought. Do not print the raw arguments and response from tool calls unless explicitly requested.\n"
)


def mcp_tools_to_ollama(mcp_tools) -> list[dict]:
    """Convert MCP tool schemas to Ollama/OpenAI tool call format."""
    ollama_tools = []
    for tool in mcp_tools:
        ollama_tools.append({
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": tool.input_schema,
            },
        })
    return ollama_tools


async def run(model: str, container_name: str, host: str = "http://localhost:11434"):
    # Configure Ollama client (points to local VM Ollama instance)
    client = ollama.AsyncClient(host=host)

    # Use docker exec -i to communicate with the MCP server container via stdio
    server_params = StdioServerParameters(
        command="docker",
        args=["exec", "-i", container_name, "python", "-m", "mcp_sysadmin.server"],
    )

    print(f"Connecting to MCP server in container '{container_name}'...")
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # Discover tools from MCP server
            tools_response = await session.list_tools()
            tools = mcp_tools_to_ollama(tools_response.tools)
            tool_names = [t for t in tools_response.tools if t != 'llm_interface_test']
            print(f"Connected to MCP Server. {len(tools)} tools available: {tool_names}\n")

            # Seed conversation with a system prompt
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT}
            ]

            while True:
                # Non-blocking user prompt for CLI
                user_input = await asyncio.to_thread(input, "\nYou: ")
                if not user_input.strip():
                    continue
                if user_input.strip().lower() in ("quit", "exit"):
                    print("Exiting...")
                    break

                messages.append({"role": "user", "content": user_input})

                # Query Ollama model with available MCP tools
                response = await client.chat(
                    model=model,
                    messages=messages,
                    tools=tools,
                    options={"temperature": 0.1},
                )

                # Process tool calls in a loop until the model generates a final response
                while response.message.tool_calls:
                    # Append the assistant's tool-call request message to history
                    messages.append(response.message)

                    for tool_call in response.message.tool_calls:
                        name = tool_call.function.name
                        args = tool_call.function.arguments

                        # Ensure arguments are parsed as a dictionary
                        if isinstance(args, str):
                            try:
                                args = json.loads(args)
                            except json.JSONDecodeError:
                                args = {}

                        print(f"  → [Tool Call] {name}({json.dumps(args)})")

                        try:
                            result = await session.call_tool(name, arguments=args)
                            
                            # Extract text from MCP tool result content
                            content_texts = []
                            for c in result.content:
                                if hasattr(c, "text"):
                                    content_texts.append(c.text)
                                else:
                                    content_texts.append(str(c))
                            tool_output = "\n".join(content_texts) if content_texts else "Success"
                        except Exception as e:
                            tool_output = f"Error executing tool {name}: {str(e)}"

                        print(f"  ← [Tool Result] {tool_output}")

                        # Append tool response message
                        messages.append({
                            "role": "tool",
                            "content": tool_output,
                        })

                    # Let the model synthesize results or decide on further tool calls
                    response = await client.chat(
                        model=model,
                        messages=messages,
                        tools=tools,
                        options={"temperature": 0.1},
                    )

                # Final textual response from assistant
                print(f"\nAssistant: {response.message.content}")
                messages.append(response.message)


if __name__ == "__main__":
    # Specify your Ollama model and Docker container name
    MODEL_NAME = "llama3.1:latest"             # Set to the model you pulled in Ollama
    CONTAINER_NAME = "docker-mcp-server-1" # Or 'mcp-server' depending on docker compose name

    asyncio.run(run(
        model=MODEL_NAME,
        container_name=CONTAINER_NAME,
    ))
