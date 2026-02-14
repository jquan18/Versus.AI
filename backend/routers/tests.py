"""
Test execution API endpoints.
"""
import uuid
from typing import Dict
from datetime import datetime
from fastapi import APIRouter, HTTPException, BackgroundTasks, status, Depends
from backend.models import TestConfig, TestResult, TestStatus
from backend.utils import TestOrchestrator, PersonaRepository, ConnectionManager

router = APIRouter(prefix="/api/tests", tags=["tests"])

# Global instances (initialized in main.py lifespan)
_orchestrator: TestOrchestrator = None
_persona_repository: PersonaRepository = None


def get_orchestrator() -> TestOrchestrator:
    """Dependency injection for TestOrchestrator."""
    return _orchestrator


def get_persona_repository() -> PersonaRepository:
    """Dependency injection for PersonaRepository."""
    return _persona_repository


def init_test_router(orchestrator: TestOrchestrator, persona_repo: PersonaRepository):
    """
    Initialize test router with orchestrator and persona repository.
    Called from main.py lifespan.
    """
    global _orchestrator, _persona_repository
    _orchestrator = orchestrator
    _persona_repository = persona_repo


@router.post("/start", response_model=dict, status_code=status.HTTP_202_ACCEPTED)
async def start_test(
    config: TestConfig,
    orchestrator: TestOrchestrator = Depends(get_orchestrator),
    persona_repo: PersonaRepository = Depends(get_persona_repository)
):
    """
    Start a competitive test run.

    Args:
        config: Test configuration
        orchestrator: Test orchestrator instance
        persona_repo: Persona repository instance

    Returns:
        dict: Test ID and status

    Raises:
        HTTPException: 400 if configuration invalid
    """
    # Validate configuration
    if len(config.enabled_persona_ids) < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least 1 persona must be enabled"
        )

    # Load enabled personas
    personas = []
    for persona_id in config.enabled_persona_ids:
        persona = persona_repo.get_persona(persona_id)
        if persona and persona.enabled:
            personas.append(persona)

    if not personas:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No valid enabled personas found"
        )

    # Start test execution
    test_id = await orchestrator.start_test(config, personas)

    return {
        "test_id": test_id,
        "status": "running",
        "message": "Test execution started"
    }


@router.get("/{test_id}/status", response_model=dict)
async def get_test_status(
    test_id: str,
    orchestrator: TestOrchestrator = Depends(get_orchestrator)
):
    """
    Get test execution status.

    Args:
        test_id: Test ID
        orchestrator: Test orchestrator instance

    Returns:
        dict: Test status

    Raises:
        HTTPException: 404 if test not found
    """
    test_record = orchestrator.get_test_status(test_id)
    if not test_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Test {test_id} not found"
        )

    return {
        "test_id": test_id,
        "status": test_record["status"],
        "started_at": test_record["started_at"],
        "completed_at": test_record.get("completed_at"),
        "deriv_completion_rate": test_record.get("deriv_completion_rate", 0.0),
        "competitor_completion_rate": test_record.get("competitor_completion_rate", 0.0)
    }


@router.get("/{test_id}/flow-runs", response_model=dict)
async def get_test_flow_runs(
    test_id: str,
    orchestrator: TestOrchestrator = Depends(get_orchestrator),
):
    """
    Get persisted PlanningFlow run/step state for battle view recovery and consistency checks.

    Args:
        test_id: Test ID
        orchestrator: Test orchestrator instance

    Returns:
        dict with test_id and persisted flow runs
    """
    try:
        runs = await orchestrator.get_flow_runs(test_id)
        return {"test_id": test_id, "runs": runs}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Flow persistence unavailable: {exc}",
        ) from exc


@router.get("/{test_id}/results", response_model=dict)
async def get_test_results(
    test_id: str,
    orchestrator: TestOrchestrator = Depends(get_orchestrator)
):
    """
    Get final test results.

    Args:
        test_id: Test ID
        orchestrator: Test orchestrator instance

    Returns:
        dict: Complete test results

    Raises:
        HTTPException: 404 if test not found, 400 if test not completed
    """
    test_record = orchestrator.get_test_status(test_id)
    if not test_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Test {test_id} not found"
        )

    if test_record["status"] not in [TestStatus.COMPLETED, TestStatus.FAILED, TestStatus.STOPPED]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Test {test_id} is still {test_record['status']}"
        )

    return test_record


@router.get("/{test_id}/agents/{agent_key:path}/history", response_model=dict)
async def get_agent_history(
    test_id: str,
    agent_key: str,
    orchestrator: TestOrchestrator = Depends(get_orchestrator)
):
    """
    Get the thought history for a specific agent.

    Args:
        test_id: Test ID
        agent_key: Agent key in format "PersonaName-SiteURL"

    Returns:
        dict: Agent thought history
    """
    test_record = orchestrator.get_test_status(test_id)
    if not test_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Test {test_id} not found"
        )

    # Search through agent_results for matching agent
    agent_results = test_record.get("agent_results", [])
    for result in agent_results:
        if isinstance(result, dict):
            key = f"{result.get('persona', '')}-{result.get('site', '')}"
            if key == agent_key:
                return {
                    "agent_key": agent_key,
                    "persona": result.get("persona", ""),
                    "site": result.get("site", ""),
                    "thought_history": result.get("thought_history", [])
                }

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Agent {agent_key} not found in test {test_id}"
    )


@router.post("/{test_id}/stop", response_model=dict)
async def stop_test(
    test_id: str,
    orchestrator: TestOrchestrator = Depends(get_orchestrator)
):
    """
    Stop a running test.

    Args:
        test_id: Test ID
        orchestrator: Test orchestrator instance

    Returns:
        dict: Stop confirmation

    Raises:
        HTTPException: 404 if test not found, 400 if test not running
    """
    success = await orchestrator.stop_test(test_id)
    if not success:
        test_record = orchestrator.get_test_status(test_id)
        if not test_record:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Test {test_id} not found"
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Test {test_id} is not running (status: {test_record['status']})"
            )

    return {
        "test_id": test_id,
        "status": "stopped",
        "message": "Test stopped successfully"
    }


@router.get("/{test_id}/evaluation", response_model=dict)
async def get_test_evaluation(
    test_id: str,
    orchestrator: TestOrchestrator = Depends(get_orchestrator)
):
    """
    Get structured evaluation metrics for a completed test.

    Returns 5 quantitative metrics measuring test quality.
    """
    from backend.utils.evaluation import EvaluationEngine

    engine = EvaluationEngine()
    result = await engine.get_evaluation(test_id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No evaluation found for test {test_id}"
        )
    return result


# ── Scheduler for 24/7 continuous monitoring ──

import asyncio
from pydantic import BaseModel, Field

# In-memory schedule storage (resets on server restart — fine for demo)
_active_schedules: Dict[str, dict] = {}


class ScheduleRequest(BaseModel):
    """Request body for creating a scheduled test."""
    test_config: TestConfig
    interval_minutes: int = Field(60, ge=1, le=1440, description="Interval between runs in minutes")
    max_runs: int = Field(24, ge=1, le=1000, description="Maximum number of scheduled runs")


async def _schedule_loop(
    schedule_id: str,
    config: TestConfig,
    interval_minutes: int,
    max_runs: int,
    orchestrator: TestOrchestrator,
    persona_repo: PersonaRepository,
):
    """Background loop that periodically triggers test runs."""
    import logging
    logger = logging.getLogger(__name__)

    run_count = 0
    while run_count < max_runs:
        if schedule_id not in _active_schedules:
            break  # Schedule was cancelled

        # Load personas
        personas = []
        for pid in config.enabled_persona_ids:
            persona = persona_repo.get_persona(pid)
            if persona and persona.enabled:
                personas.append(persona)

        if not personas:
            logger.error(f"Schedule {schedule_id}: No valid personas found, stopping")
            break

        try:
            test_id = await orchestrator.start_test(config, personas)
            run_count += 1
            logger.info(f"Schedule {schedule_id}: Run {run_count}/{max_runs} started (test_id={test_id})")

            # Update schedule record
            if schedule_id in _active_schedules:
                _active_schedules[schedule_id]["runs_completed"] = run_count
                _active_schedules[schedule_id]["last_test_id"] = test_id
                _active_schedules[schedule_id]["last_run_at"] = datetime.utcnow().isoformat() + "Z"

        except Exception as e:
            logger.error(f"Schedule {schedule_id}: Failed to start run: {e}")

        # Wait for next interval
        try:
            await asyncio.sleep(interval_minutes * 60)
        except asyncio.CancelledError:
            break

    # Mark schedule as completed
    if schedule_id in _active_schedules:
        _active_schedules[schedule_id]["status"] = "completed"


@router.post("/schedule", response_model=dict, status_code=status.HTTP_202_ACCEPTED)
async def create_schedule(
    request: ScheduleRequest,
    orchestrator: TestOrchestrator = Depends(get_orchestrator),
    persona_repo: PersonaRepository = Depends(get_persona_repository),
):
    """
    Schedule periodic test runs for 24/7 continuous monitoring.

    Creates a background task that runs tests at the specified interval.
    Schedule is in-memory and resets on server restart.
    """
    schedule_id = str(uuid.uuid4())[:8]

    task = asyncio.create_task(
        _schedule_loop(
            schedule_id=schedule_id,
            config=request.test_config,
            interval_minutes=request.interval_minutes,
            max_runs=request.max_runs,
            orchestrator=orchestrator,
            persona_repo=persona_repo,
        )
    )

    _active_schedules[schedule_id] = {
        "schedule_id": schedule_id,
        "status": "active",
        "interval_minutes": request.interval_minutes,
        "max_runs": request.max_runs,
        "runs_completed": 0,
        "last_test_id": None,
        "last_run_at": None,
        "created_at": datetime.utcnow().isoformat() + "Z",
        "_task": task,
    }

    return {
        "schedule_id": schedule_id,
        "status": "active",
        "interval_minutes": request.interval_minutes,
        "max_runs": request.max_runs,
        "message": f"Schedule created — first test will start immediately, then every {request.interval_minutes} minutes",
    }


@router.get("/schedules/list", response_model=list)
async def list_schedules():
    """List all active and completed schedules."""
    return [
        {k: v for k, v in s.items() if k != "_task"}
        for s in _active_schedules.values()
    ]


@router.delete("/schedules/{schedule_id}", response_model=dict)
async def cancel_schedule(schedule_id: str):
    """Cancel an active schedule."""
    if schedule_id not in _active_schedules:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Schedule {schedule_id} not found",
        )

    schedule = _active_schedules[schedule_id]
    task = schedule.get("_task")
    if task and not task.done():
        task.cancel()

    schedule["status"] = "cancelled"

    return {
        "schedule_id": schedule_id,
        "status": "cancelled",
        "runs_completed": schedule["runs_completed"],
        "message": "Schedule cancelled",
    }
