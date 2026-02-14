"""WebSocket endpoint for streaming investigation pipeline progress."""
import asyncio
import json
import logging
from typing import Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter(tags=["investigation"])
logger = logging.getLogger(__name__)

# In-memory store of active investigation statuses (test_id -> status dict)
# In production, this should be backed by Redis or LangGraph checkpointer
_investigation_status: dict[str, dict] = {}


class InvestigationBroadcaster:
    """Manages WebSocket connections and broadcasts investigation updates."""

    def __init__(self):
        self._connections: dict[str, list[WebSocket]] = {}  # test_id -> websockets

    async def connect(self, websocket: WebSocket, test_id: str):
        await websocket.accept()
        if test_id not in self._connections:
            self._connections[test_id] = []
        self._connections[test_id].append(websocket)
        logger.info(f"WebSocket connected for test {test_id}")

        # Send current status on connect
        if test_id in _investigation_status:
            await websocket.send_json(_investigation_status[test_id])

    def disconnect(self, websocket: WebSocket, test_id: str):
        if test_id in self._connections:
            self._connections[test_id] = [
                ws for ws in self._connections[test_id] if ws != websocket
            ]
            if not self._connections[test_id]:
                del self._connections[test_id]
        logger.info(f"WebSocket disconnected for test {test_id}")

    async def broadcast(self, test_id: str, data: dict):
        """Broadcast an update to all connections watching a test."""
        _investigation_status[test_id] = data
        if test_id not in self._connections:
            return
        dead = []
        for ws in self._connections[test_id]:
            try:
                await ws.send_json(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._connections[test_id].remove(ws)


# Singleton broadcaster
broadcaster = InvestigationBroadcaster()


def update_investigation_status(
    test_id: str,
    issue_id: str,
    stage: str,
    detail: Optional[str] = None,
    tracer_name: Optional[str] = None,
    tracer_result: Optional[dict] = None,
    progress: Optional[float] = None,
):
    """Helper to update investigation status (called from pipeline nodes).

    This is a sync helper that schedules the async broadcast.
    """
    status = _investigation_status.get(test_id, {
        "test_id": test_id,
        "issues": {},
    })

    issue_status = status.get("issues", {}).get(issue_id, {
        "issue_id": issue_id,
        "stage": stage,
        "tracers_running": [],
        "tracers_completed": [],
        "tracer_results": [],
    })

    issue_status["stage"] = stage
    if detail:
        issue_status["detail"] = detail
    if progress is not None:
        issue_status["progress"] = progress

    if tracer_name and stage == "tracing":
        if tracer_name not in issue_status["tracers_running"]:
            issue_status["tracers_running"].append(tracer_name)

    if tracer_name and tracer_result:
        issue_status["tracers_running"] = [
            t for t in issue_status["tracers_running"] if t != tracer_name
        ]
        if tracer_name not in issue_status["tracers_completed"]:
            issue_status["tracers_completed"].append(tracer_name)
        issue_status["tracer_results"].append({
            "tracer_name": tracer_name,
            **tracer_result,
        })

    status["issues"][issue_id] = issue_status
    _investigation_status[test_id] = status

    # Schedule async broadcast
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(broadcaster.broadcast(test_id, status))
    except RuntimeError:
        pass  # No running loop (e.g., during testing)


@router.websocket("/ws/investigation/{test_id}")
async def investigation_websocket(websocket: WebSocket, test_id: str):
    """WebSocket endpoint for streaming investigation progress."""
    await broadcaster.connect(websocket, test_id)
    try:
        while True:
            # Keep connection alive, handle client messages if needed
            data = await websocket.receive_text()
            # Client can request status refresh
            if data == "refresh" and test_id in _investigation_status:
                await websocket.send_json(_investigation_status[test_id])
    except WebSocketDisconnect:
        broadcaster.disconnect(websocket, test_id)
    except Exception as e:
        logger.error(f"WebSocket error for test {test_id}: {e}")
        broadcaster.disconnect(websocket, test_id)
