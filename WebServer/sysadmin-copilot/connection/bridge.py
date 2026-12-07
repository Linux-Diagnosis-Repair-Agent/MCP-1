import asyncio
import logging

from mcp import ClientSession
try:
    from mcp.client.streamable_http import streamable_http_client
except ImportError:
    from mcp.client.streamable_http import streamablehttp_client as streamable_http_client

from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route
import uvicorn

logger = logging.getLogger("copilot.bridge")
lock = asyncio.Lock()

async def check(request):
    if lock.locked():
        return JSONResponse(
            {"ok": False, "error": "A connection check is already running."},
            status_code=429,
        )

    async with lock:
        try:
            async with asyncio.timeout(20):
                # Point to the real MCP stdio-over-HTTP if present; else keep test
                async with streamable_http_client("http://api:8000/mcp") as streams:
                    async with ClientSession(streams[0], streams[1]) as session:
                        await session.initialize()
                        result = await session.call_tool(
                            "llm_interface_test",
                            arguments={
                                "echo_message": "Website connection successful"
                            },
                        )

            failed = bool(getattr(result, "isError", False))
            content = [
                item.text
                for item in result.content
                if getattr(item, "text", None) is not None
            ]
            return JSONResponse(
                {
                    "ok": not failed,
                    "tool": "llm_interface_test",
                    "content": content,
                },
                status_code=502 if failed else 200,
            )
        except Exception:
            logger.exception("MCP connection check failed")
            return JSONResponse(
                {"ok": False, "error": "MCP connection failed. Check bridge logs."},
                status_code=502,
            )

app = Starlette(routes=[
    Route("/api/mcp-check", check, methods=["POST"]),
])

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
