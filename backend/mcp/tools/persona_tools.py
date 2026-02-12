"""
MCP tools for persona management.
"""
from typing import Optional

from backend.mcp.server import mcp
from backend import services


@mcp.tool()
async def list_personas(enabled_only: bool = False) -> dict:
    """List all available test personas.

    Personas are AI agents with distinct demographics and behaviors
    (e.g. a 67-year-old retiree, a 32-year-old day trader).

    Args:
        enabled_only: If true, only return enabled personas.

    Returns:
        List of persona summaries.
    """
    if not services.persona_repository:
        return {"error": "Backend not initialized"}

    personas = services.persona_repository.list_personas(enabled_only=enabled_only)
    return {
        "personas": [
            {
                "id": p.id,
                "name": p.name,
                "age": p.age,
                "archetype": p.archetype,
                "icon": p.icon,
                "metric_name": p.metric_name,
                "enabled": p.enabled,
            }
            for p in personas
        ],
        "count": len(personas),
    }


@mcp.tool()
async def get_persona(persona_id: str) -> dict:
    """Get detailed info about a specific persona.

    Args:
        persona_id: The persona ID (e.g. "margaret_67_retiree").

    Returns:
        Full persona details or error.
    """
    if not services.persona_repository:
        return {"error": "Backend not initialized"}

    persona = services.persona_repository.get_persona(persona_id)
    if not persona:
        return {"error": f"Persona {persona_id} not found"}

    return persona.model_dump(mode="json")
