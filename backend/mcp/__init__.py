"""
Versus.AI MCP (Model Context Protocol) server package.

Exposes the backend as an MCP server for AI agents (Claude Desktop, etc.).
"""
from backend.mcp.server import mcp

# HTTP ASGI app for mounting into FastAPI at /mcp
# path="/" because the parent app.mount("/mcp", ...) provides the prefix
# Use SSE transport for broad client compatibility (Kilo Code, Claude Desktop, etc.)
mcp_http_app = mcp.http_app(path="/", transport="sse")

__all__ = ["mcp", "mcp_http_app"]
