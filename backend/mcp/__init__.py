"""
Versus.AI MCP (Model Context Protocol) server package.

Exposes the backend as an MCP server for AI agents (Claude Desktop, etc.).
"""
from backend.mcp.server import mcp

# HTTP ASGI app for mounting into FastAPI at /mcp
# SSE transport: GET /mcp/sse (connection) + POST /mcp/messages/ (JSON-RPC)
mcp_http_app = mcp.http_app(transport="sse")

__all__ = ["mcp", "mcp_http_app"]
