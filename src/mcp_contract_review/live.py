"""Read the tool catalog using the official MCP client without invoking any tool."""

from __future__ import annotations

from .core import snapshot


async def capture(command: list[str], timeout: float) -> dict:
    try:
        import anyio
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
    except ImportError as exc:
        raise ValueError("install mcp-contract-review[live] to capture a server") from exc
    tools: list[dict] = []
    seen: set[str] = set()
    cursor: str | None = None
    params = StdioServerParameters(command=command[0], args=command[1:])
    with anyio.fail_after(timeout):
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            while True:
                page = await session.list_tools(cursor=cursor)
                tools.extend(
                    t.model_dump(by_alias=True, exclude_none=True, mode="json") for t in page.tools
                )
                cursor = page.nextCursor
                if cursor is None:
                    break
                if cursor in seen:
                    raise ValueError("server repeated a pagination cursor")
                seen.add(cursor)
    return snapshot({"tools": tools})
