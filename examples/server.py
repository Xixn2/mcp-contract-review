"""Offline stdio example for the capture command."""

from mcp.server.fastmcp import FastMCP

server = FastMCP("catalog-example")


@server.tool()
def lookup(term: str) -> str:
    """Look up a sample term."""
    return term


if __name__ == "__main__":
    server.run(transport="stdio")
