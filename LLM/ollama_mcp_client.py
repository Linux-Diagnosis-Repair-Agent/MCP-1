import asyncio
import json
import time
import urllib.request
import ollama
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# System prompt guiding the LLM's behavior
SYSTEM_PROMPT = (
    "You are a cautious Linux triage sysadmin agent operating via an MCP server.\n"
    "- Target: only the container named 'sysadmin-sandbox'.\n"
    "- Policy: default-deny. Only touch approved paths and services exposed by tools. Never assume shell access.\n"
    "- Tool discipline: call tools only when needed for diagnosis or bounded remediation. Never call 'llm_interface_test' unless explicitly asked to check connection. Never call any tool for greetings, small talk, or acknowledgements.\n"
    "- Workflow: 1) Observe (get_service_logs, audit_permissions, health_check). 2) Propose the minimal safe fix (e.g., set_permissions to 755). 3) Perform at most one bounded remediation per step. 4) Independently verify recovery (health_check, audit_permissions).\n"
    "- Output: be concise (max 2 sentences unless asked). List used tools, key results, and next action. Do not reveal chain-of-thought.\n"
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

# Keep tool outputs compact to discourage verbose follow-ups

def _clip(s: str, n: int = 600) -> str:
    return s if len(s) <= n else s[:n] + "\n...[truncated]"

# Simple per-turn heuristic: only enable tools when user intent suggests diagnostics/remediation

def _wants_tools(text: str) -> bool:
    text = (text or "").lower()
    keywords = (
        "audit", "log", "health", "check", "fix", "repair", "restart",
        "status", "permission", "chmod", "service", "verify", "diagnose",
    )
    return any(k in text for k in keywords)


API_BASE = "http://127.0.0.1:8080"  # dashboard API via nginx proxy

def api_post(path: str, payload: dict) -> dict:
    req = urllib.request.Request(
        f"{API_BASE}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def api_get(path: str) -> dict:
    with urllib.request.urlopen(f"{API_BASE}{path}", timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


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
            raw_tools = tools_response.tools
            filtered = [t for t in raw_tools if t.name != "llm_interface_test"]
            tools = mcp_tools_to_ollama(filtered)
            tool_names = [t.name for t in filtered]
            print(f"Connected to MCP Server. {len(tools)} tools available: {tool_names}\n")

            # Seed conversation with a system prompt
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT}
            ]

            # --- Start a dashboard incident run ---
            job = None

            while True:
                # Non-blocking user prompt for CLI
                user_input = await asyncio.to_thread(input, "\nYou: ")
                if not user_input.strip():
                    continue
                if user_input.strip().lower() in ("quit", "exit"):
                    print("Exiting...")
                    break

                # Lazily start an external incident the first time user asks to act
                def wants_tools(text: str) -> bool:
                    text = (text or "").lower()
                    for k in ("audit","log","health","check","fix","repair","restart","status","permission","chmod","service","verify","diagnose"):
                        if k in text:
                            return True
                    return False

                if job is None and wants_tools(user_input):
                    try:
                        job = api_post("/api/incidents/external/start", {
                            "target_id": "sysadmin-sandbox",
                            "incident": user_input[:200]
                        })
                        print(f"[dashboard] started incident {job['id']}")
                    except Exception as e:
                        print(f"[dashboard] start failed: {e}")

                messages.append({"role": "user", "content": user_input})
                current_tools = tools if wants_tools(user_input) else []

                t_turn = time.monotonic()
                response = await client.chat(
                    model=model,
                    messages=messages,
                    tools=current_tools,
                    options={"temperature": 0.2},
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

                        tool_output = _clip(tool_output, 600)
                        print(f"  ← [Tool Result] {tool_output}")

                        # Report event to dashboard, if a job is open
                        if job:
                            try:
                                api_post(f"/api/incidents/{job['id']}/events", {
                                    "tool": name,
                                    "args": args,
                                    "result": tool_output,
                                })
                            except Exception as e:
                                print(f"[dashboard] event failed: {e}")

                        # Append a clipped tool response back to the model
                        messages.append({
                            "role": "tool",
                            "content": f"{name} → {_clip(tool_output, 400)}",
                        })

                    # Let the model synthesize results or decide on further tool calls
                    response = await client.chat(
                        model=model,
                        messages=messages,
                        tools=tools,  # keep tools enabled during follow-ups after a call
                        options={"temperature": 0.2},
                    )

                # Final textual response from assistant
                print(f"\nAssistant: {response.message.content}")
                messages.append(response.message)

                # If a dashboard job exists and we just finished a tool cycle, mark progress
                if job and wants_tools(user_input):
                    try:
                        elapsed_ms = int((time.monotonic()-t_turn)*1000)
                        # naive inference: if content suggests success after tools, verify
                        api_post(f"/api/incidents/{job['id']}/events", {
                            "stage": "assistant",
                            "summary": response.message.content[:400]
                        })
                    except Exception as e:
                        print(f"[dashboard] progress failed: {e}")


if __name__ == "__main__":
    # Specify your Ollama model and Docker container name
    MODEL_NAME = "llama3.1:latest"             # Set to the model you pulled in Ollama
    CONTAINER_NAME = "docker-mcp-server-1" # Or 'mcp-server' depending on docker compose name

    asyncio.run(run(
        model=MODEL_NAME,
        container_name=CONTAINER_NAME,
    ))
