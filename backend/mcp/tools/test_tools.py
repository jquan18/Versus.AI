"""
MCP tools for test execution and results.
"""
import asyncio
import uuid
from typing import Optional
from datetime import datetime

from backend.mcp.server import mcp
from backend import services
from backend.models import TestConfig, TestStatus, TestTarget


@mcp.tool()
async def start_test(
    target_urls: list[str],
    enabled_persona_ids: list[str],
    target_names: Optional[list[str]] = None,
    control_index: Optional[int] = None,
    network_profile: str = "4G",
    device_profile: str = "Mobile",
    locale: str = "en-US",
    ai_instruction: Optional[str] = None,
) -> dict:
    """Start a competitive test run comparing multiple signup flows.

    Launches AI persona agents that navigate both sites simultaneously,
    evaluating UX quality from each persona's perspective.

    Args:
        target_urls: List of site signup URLs to test.
        enabled_persona_ids: List of persona IDs to use (e.g. ["margaret_67_retiree"]).
        target_names: Optional list of display names aligned to target_urls.
        control_index: Optional index of the control target in target_urls.
        network_profile: Network throttling — "4G", "3G", "Slow3G", or "NoThrottle".
        device_profile: Device emulation — "Mobile", "Desktop", "Tablet", "LowEndAndroid", or "Pixel".
        locale: Browser locale for multi-language testing (e.g. "en-US", "zh-CN").
        ai_instruction: Custom instruction override for the AI agents.

    Returns:
        dict with test_id and status.
    """
    if not services.orchestrator or not services.persona_repository:
        return {"error": "Backend not initialized — start the server first"}

    try:
        targets: list[TestTarget] = []
        for idx, url in enumerate(target_urls):
            name = target_names[idx] if target_names and idx < len(target_names) else None
            targets.append(TestTarget(id=str(uuid.uuid4())[:8], url=url, name=name))

        control_target_id = None
        if control_index is not None and 0 <= control_index < len(targets):
            control_target_id = targets[control_index].id

        config = TestConfig(
            targets=targets,
            control_target_id=control_target_id,
            enabled_persona_ids=enabled_persona_ids,
            network_profile=network_profile,
            device_profile=device_profile,
            locale=locale,
            ai_instruction=ai_instruction,
        )
    except Exception as e:
        return {"error": f"Invalid config: {e}"}

    # Load personas
    personas = []
    for pid in enabled_persona_ids:
        persona = services.persona_repository.get_persona(pid)
        if persona and persona.enabled:
            personas.append(persona)

    if not personas:
        return {"error": "No valid enabled personas found for the given IDs"}

    test_id = await services.orchestrator.start_test(config, personas)
    return {"test_id": test_id, "status": "running", "message": "Test execution started"}


@mcp.tool()
async def stop_test(test_id: str) -> dict:
    """Stop a running test by its ID.

    Args:
        test_id: The test ID returned by start_test.

    Returns:
        Confirmation or error.
    """
    if not services.orchestrator:
        return {"error": "Backend not initialized"}

    success = await services.orchestrator.stop_test(test_id)
    if not success:
        record = services.orchestrator.get_test_status(test_id)
        if not record:
            return {"error": f"Test {test_id} not found"}
        return {"error": f"Test {test_id} is not running (status: {record['status']})"}

    return {"test_id": test_id, "status": "stopped", "message": "Test stopped successfully"}


@mcp.tool()
async def get_test_status(test_id: str) -> dict:
    """Check the progress of a test run.

    Args:
        test_id: The test ID to check.

    Returns:
        Status, completion rates, and timing info.
    """
    if not services.orchestrator:
        return {"error": "Backend not initialized"}

    record = services.orchestrator.get_test_status(test_id)
    if not record:
        return {"error": f"Test {test_id} not found"}

    return {
        "test_id": test_id,
        "status": str(record["status"]),
        "started_at": str(record["started_at"]),
        "completed_at": str(record.get("completed_at")) if record.get("completed_at") else None,
        "target_results": record.get("target_results", {}),
    }


@mcp.tool()
async def get_test_results(test_id: str) -> dict:
    """Get full results for a completed (or stopped/failed) test.

    Includes per-agent results, root causes, and completion rates.

    Args:
        test_id: The test ID.

    Returns:
        Complete test record or error.
    """
    if not services.orchestrator:
        return {"error": "Backend not initialized"}

    record = services.orchestrator.get_test_status(test_id)
    if not record:
        return {"error": f"Test {test_id} not found"}

    status = record["status"]
    if status not in [TestStatus.COMPLETED, TestStatus.FAILED, TestStatus.STOPPED]:
        return {"error": f"Test {test_id} is still {status} — wait for completion"}

    # Serialize for MCP (strip non-serializable objects)
    return {
        "test_id": test_id,
        "status": str(record["status"]),
        "started_at": str(record["started_at"]),
        "completed_at": str(record.get("completed_at")),
        "target_results": record.get("target_results", {}),
        "root_causes": [
            rc.model_dump(mode="json") if hasattr(rc, "model_dump") else rc
            for rc in record.get("root_causes", [])
        ],
        "agent_results": [
            {
                "persona": r.get("persona"),
                "site": r.get("site"),
                "target_id": r.get("target_id"),
                "target_name": r.get("target_name"),
                "completed": r.get("completed", False),
                "quit_reason": r.get("quit_reason"),
                "steps_taken": r.get("steps_taken", 0),
                "final_metric_value": r.get("final_metric_value", 0),
                "issues_detected": r.get("issues_detected", []),
                "final_result": r.get("final_result", ""),
            }
            for r in record.get("agent_results", [])
        ],
        "evaluation": record.get("evaluation"),
    }


@mcp.tool()
async def get_test_evaluation(test_id: str) -> dict:
    """Get structured quality metrics for a completed test.

    Returns 5 quantitative evaluation dimensions measuring test quality.

    Args:
        test_id: The test ID.

    Returns:
        Evaluation metrics or error.
    """
    if not services.orchestrator:
        return {"error": "Backend not initialized"}

    record = services.orchestrator.get_test_status(test_id)
    if not record:
        return {"error": f"Test {test_id} not found"}

    evaluation = record.get("evaluation")
    if not evaluation:
        return {"error": f"No evaluation available for test {test_id} (may still be running)"}

    return {"test_id": test_id, "evaluation": evaluation}


@mcp.tool()
async def get_agent_history(test_id: str, agent_key: str) -> dict:
    """Get the detailed thought history for a specific agent in a test.

    Args:
        test_id: The test ID.
        agent_key: Agent key in format "PersonaName-SiteURL" (e.g. "Margaret-https://deriv.com/signup").

    Returns:
        Agent thought history or error.
    """
    if not services.orchestrator:
        return {"error": "Backend not initialized"}

    record = services.orchestrator.get_test_status(test_id)
    if not record:
        return {"error": f"Test {test_id} not found"}

    for result in record.get("agent_results", []):
        if isinstance(result, dict):
            key = f"{result.get('persona', '')}-{result.get('site', '')}"
            if key == agent_key:
                return {
                    "agent_key": agent_key,
                    "persona": result.get("persona", ""),
                    "site": result.get("site", ""),
                    "thought_history": result.get("thought_history", []),
                }

    return {"error": f"Agent {agent_key} not found in test {test_id}"}


@mcp.tool()
async def create_test_schedule(
    target_urls: list[str],
    enabled_persona_ids: list[str],
    interval_minutes: int = 60,
    max_runs: int = 24,
    network_profile: str = "4G",
    device_profile: str = "Mobile",
    locale: str = "en-US",
    ai_instruction: Optional[str] = None,
    target_names: Optional[list[str]] = None,
    control_index: Optional[int] = None,
) -> dict:
    """Schedule periodic test runs for 24/7 continuous monitoring.

    The first test starts immediately, then repeats at the given interval.

    Args:
        target_urls: List of site signup URLs to test.
        enabled_persona_ids: Persona IDs to use.
        interval_minutes: Minutes between runs (1-1440).
        max_runs: Maximum number of scheduled runs (1-1000).
        network_profile: Network throttling profile.
        device_profile: Device emulation profile.
        locale: Browser locale.
        ai_instruction: Custom AI instruction.
        target_names: Optional list of display names aligned to target_urls.
        control_index: Optional index of the control target in target_urls.

    Returns:
        Schedule info with schedule_id.
    """
    if not services.orchestrator or not services.persona_repository:
        return {"error": "Backend not initialized"}

    try:
        targets: list[TestTarget] = []
        for idx, url in enumerate(target_urls):
            name = target_names[idx] if target_names and idx < len(target_names) else None
            targets.append(TestTarget(id=str(uuid.uuid4())[:8], url=url, name=name))

        control_target_id = None
        if control_index is not None and 0 <= control_index < len(targets):
            control_target_id = targets[control_index].id

        config = TestConfig(
            targets=targets,
            control_target_id=control_target_id,
            enabled_persona_ids=enabled_persona_ids,
            network_profile=network_profile,
            device_profile=device_profile,
            locale=locale,
            ai_instruction=ai_instruction,
        )
    except Exception as e:
        return {"error": f"Invalid config: {e}"}

    if not (1 <= interval_minutes <= 1440):
        return {"error": "interval_minutes must be between 1 and 1440"}
    if not (1 <= max_runs <= 1000):
        return {"error": "max_runs must be between 1 and 1000"}

    # Import the schedule machinery from the router
    from backend.routers.tests import _schedule_loop, _active_schedules

    schedule_id = str(uuid.uuid4())[:8]

    task = asyncio.create_task(
        _schedule_loop(
            schedule_id=schedule_id,
            config=config,
            interval_minutes=interval_minutes,
            max_runs=max_runs,
            orchestrator=services.orchestrator,
            persona_repo=services.persona_repository,
        )
    )

    _active_schedules[schedule_id] = {
        "schedule_id": schedule_id,
        "status": "active",
        "interval_minutes": interval_minutes,
        "max_runs": max_runs,
        "runs_completed": 0,
        "last_test_id": None,
        "last_run_at": None,
        "created_at": datetime.utcnow().isoformat() + "Z",
        "_task": task,
    }

    return {
        "schedule_id": schedule_id,
        "status": "active",
        "interval_minutes": interval_minutes,
        "max_runs": max_runs,
        "message": f"Schedule created — first test starts immediately, then every {interval_minutes} minutes",
    }


@mcp.tool()
async def list_test_schedules() -> dict:
    """List all active and completed test schedules.

    Returns:
        List of schedule records.
    """
    from backend.routers.tests import _active_schedules

    schedules = [
        {k: v for k, v in s.items() if k != "_task"}
        for s in _active_schedules.values()
    ]
    return {"schedules": schedules, "count": len(schedules)}
