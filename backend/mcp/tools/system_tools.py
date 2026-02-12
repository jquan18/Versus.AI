"""
MCP tools for system health and diagnostics.
"""
from backend.mcp.server import mcp
from backend import services


@mcp.tool()
async def health_check() -> dict:
    """Check Versus.AI backend health and WebSocket connection count.

    Returns:
        Health status and connection info.
    """
    ws_count = 0
    if services.connection_manager:
        ws_count = services.connection_manager.get_connection_count()

    return {
        "status": "healthy",
        "websocket_connections": ws_count,
        "services": {
            "orchestrator": services.orchestrator is not None,
            "persona_repository": services.persona_repository is not None,
            "captcha_solver": services.captcha_solver is not None,
            "connection_manager": services.connection_manager is not None,
        },
    }


@mcp.tool()
async def get_captcha_providers() -> dict:
    """Get health and stats for all registered CAPTCHA solving providers.

    Returns:
        List of provider statuses with solve rates, costs, and health.
    """
    if not services.captcha_solver:
        return {"providers": [], "message": "CAPTCHA bypass is not enabled"}

    statuses = await services.captcha_solver.get_provider_statuses()
    return {
        "providers": [
            {
                "name": s.name.value if hasattr(s.name, "value") else str(s.name),
                "enabled": s.enabled,
                "healthy": s.healthy,
                "avg_solve_time_seconds": s.avg_solve_time_seconds,
                "success_rate": s.success_rate,
                "total_solves": s.total_solves,
                "total_cost_usd": s.total_cost_usd,
                "balance_usd": s.balance_usd,
                "supported_types": [
                    t.value if hasattr(t, "value") else str(t)
                    for t in s.supported_types
                ],
            }
            for s in statuses
        ],
        "count": len(statuses),
    }
