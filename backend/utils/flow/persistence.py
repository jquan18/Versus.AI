"""
Thin Supabase-backed persistence for authoritative flow runtime state.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

from backend.utils.supabase_client import get_thread_supabase_client


class PersistentStoreError(RuntimeError):
    """Base persistence failure."""


class PersistentVersionConflictError(PersistentStoreError):
    """Raised when persistent expected_version checks fail."""


@dataclass(frozen=True)
class FlowRunRecoveryState:
    """Minimal persisted run state for lightweight recovery and diagnostics."""

    run: dict[str, Any]
    steps: list[dict[str, Any]]
    resumable: bool


class FlowPersistenceRepository:
    """
    Thin persistence layer for flow run + step status + versioned commits.

    All methods are async wrappers around synchronous supabase-py calls.
    """

    def __init__(self, client_factory=get_thread_supabase_client, use_thread: bool = True):
        self._client_factory = client_factory
        self._use_thread = use_thread

    async def initialize_run(
        self,
        *,
        run_id: str,
        plan_id: str,
        goal: str,
        steps: list[dict[str, Any]],
        persona_version: int,
        task_version: int,
        test_id: str | None = None,
        persona: str | None = None,
        site: str | None = None,
    ) -> None:
        await self._run_sync(
            self._sync_initialize_run,
            run_id,
            plan_id,
            goal,
            steps,
            persona_version,
            task_version,
            test_id,
            persona,
            site,
        )

    async def update_step_status(
        self,
        *,
        run_id: str,
        step_id: str,
        status: str,
        summary: str | None = None,
        policy_id: str | None = None,
        safety_decision: str | None = None,
        policy_trace_id: str | None = None,
    ) -> None:
        await self._run_sync(
            self._sync_update_step_status,
            run_id,
            step_id,
            status,
            summary,
            policy_id,
            safety_decision,
            policy_trace_id,
        )

    async def commit_step(
        self,
        *,
        run_id: str,
        expected_persona_version: int,
        expected_task_version: int,
        step_id: str,
        step_status: str,
        step_summary: str,
        run_status: str,
        terminal_reason: str | None,
        policy_trace_id: str | None,
        plan_revision: int | None,
    ) -> dict[str, Any]:
        result = await self._run_sync(
            self._sync_commit_step,
            run_id,
            expected_persona_version,
            expected_task_version,
            step_id,
            step_status,
            step_summary,
            run_status,
            terminal_reason,
            policy_trace_id,
            plan_revision,
        )
        if not result.get("ok", False) and result.get("error") == "version_conflict":
            raise PersistentVersionConflictError("persistent version conflict")
        if not result.get("ok", False):
            raise PersistentStoreError(f"persistent commit failed: {result}")
        return result

    async def mark_terminal(
        self,
        *,
        run_id: str,
        run_status: str,
        terminal_reason: str | None,
        policy_trace_id: str | None = None,
    ) -> dict[str, Any]:
        result = await self._run_sync(
            self._sync_mark_terminal,
            run_id,
            run_status,
            terminal_reason,
            policy_trace_id,
        )
        if not result.get("ok", False):
            raise PersistentStoreError(f"mark terminal failed: {result}")
        return result

    async def load_run_recovery_state(self, *, run_id: str) -> FlowRunRecoveryState | None:
        result = await self._run_sync(self._sync_load_run_recovery_state, run_id)
        if result is None:
            return None
        return FlowRunRecoveryState(
            run=result["run"],
            steps=result["steps"],
            resumable=result["resumable"],
        )

    async def list_test_recovery_states(self, *, test_id: str) -> list[FlowRunRecoveryState]:
        result = await self._run_sync(self._sync_list_test_recovery_states, test_id)
        states: list[FlowRunRecoveryState] = []
        for item in result:
            states.append(
                FlowRunRecoveryState(
                    run=item["run"],
                    steps=item["steps"],
                    resumable=item["resumable"],
                )
            )
        return states

    async def _run_sync(self, fn, *args):
        if self._use_thread:
            return await asyncio.to_thread(fn, *args)
        return fn(*args)

    def _sync_initialize_run(
        self,
        run_id: str,
        plan_id: str,
        goal: str,
        steps: list[dict[str, Any]],
        persona_version: int,
        task_version: int,
        test_id: str | None,
        persona: str | None,
        site: str | None,
    ) -> None:
        client = self._client_factory()
        run_row = {
            "run_id": run_id,
            "test_id": test_id,
            "persona": persona,
            "site": site,
            "goal": goal,
            "plan_id": plan_id,
            "plan_revision": 0,
            "status": "running",
            "persona_version": persona_version,
            "task_version": task_version,
        }
        client.table("flow_runs").upsert(run_row).execute()

        step_rows = [
            {
                "run_id": run_id,
                "step_id": step["step_id"],
                "step_order": step["step_order"],
                "step_text": step["step_text"],
                "status": "not_started",
            }
            for step in steps
        ]
        if step_rows:
            client.table("flow_steps").upsert(step_rows, on_conflict="run_id,step_id").execute()

    def _sync_update_step_status(
        self,
        run_id: str,
        step_id: str,
        status: str,
        summary: str | None,
        policy_id: str | None,
        safety_decision: str | None,
        policy_trace_id: str | None,
    ) -> None:
        client = self._client_factory()
        payload = {
            "status": status,
            "summary": summary,
            "policy_id": policy_id,
            "safety_decision": safety_decision,
            "policy_trace_id": policy_trace_id,
        }
        client.table("flow_steps").update(payload).eq("run_id", run_id).eq("step_id", step_id).execute()

    def _sync_commit_step(
        self,
        run_id: str,
        expected_persona_version: int,
        expected_task_version: int,
        step_id: str,
        step_status: str,
        step_summary: str,
        run_status: str,
        terminal_reason: str | None,
        policy_trace_id: str | None,
        plan_revision: int | None,
    ) -> dict[str, Any]:
        client = self._client_factory()
        response = (
            client.rpc(
                "flow_commit_step",
                {
                    "p_run_id": run_id,
                    "p_expected_persona_version": expected_persona_version,
                    "p_expected_task_version": expected_task_version,
                    "p_step_id": step_id,
                    "p_step_status": step_status,
                    "p_step_summary": step_summary,
                    "p_run_status": run_status,
                    "p_terminal_reason": terminal_reason,
                    "p_policy_trace_id": policy_trace_id,
                    "p_plan_revision": plan_revision,
                },
            )
            .execute()
        )

        data = response.data
        if isinstance(data, list) and data:
            return data[0]
        if isinstance(data, dict):
            return data
        return {"ok": False, "error": "unexpected_rpc_response", "raw": data}

    def _sync_mark_terminal(
        self,
        run_id: str,
        run_status: str,
        terminal_reason: str | None,
        policy_trace_id: str | None,
    ) -> dict[str, Any]:
        client = self._client_factory()
        response = (
            client.rpc(
                "flow_mark_terminal",
                {
                    "p_run_id": run_id,
                    "p_run_status": run_status,
                    "p_terminal_reason": terminal_reason,
                    "p_policy_trace_id": policy_trace_id,
                },
            )
            .execute()
        )
        data = response.data
        if isinstance(data, list) and data:
            return data[0]
        if isinstance(data, dict):
            return data
        return {"ok": False, "error": "unexpected_rpc_response", "raw": data}

    def _sync_load_run_recovery_state(self, run_id: str) -> dict[str, Any] | None:
        client = self._client_factory()

        run_response = (
            client.table("flow_runs")
            .select(
                (
                    "run_id,test_id,persona,site,goal,plan_id,plan_revision,current_step_id,"
                    "status,persona_version,task_version,terminal_reason,policy_trace_id,"
                    "created_at,updated_at"
                )
            )
            .eq("run_id", run_id)
            .limit(1)
            .execute()
        )
        run_rows = run_response.data or []
        if not run_rows:
            return None

        steps_response = (
            client.table("flow_steps")
            .select(
                (
                    "run_id,step_id,step_order,step_text,status,summary,policy_id,"
                    "safety_decision,policy_trace_id,updated_at"
                )
            )
            .eq("run_id", run_id)
            .order("step_order")
            .execute()
        )
        step_rows = steps_response.data or []
        run_row = run_rows[0]
        return {
            "run": run_row,
            "steps": step_rows,
            "resumable": run_row.get("status") == "running",
        }

    def _sync_list_test_recovery_states(self, test_id: str) -> list[dict[str, Any]]:
        client = self._client_factory()
        runs_response = (
            client.table("flow_runs")
            .select(
                (
                    "run_id,test_id,persona,site,goal,plan_id,plan_revision,current_step_id,"
                    "status,persona_version,task_version,terminal_reason,policy_trace_id,"
                    "created_at,updated_at"
                )
            )
            .eq("test_id", test_id)
            .order("created_at")
            .execute()
        )
        runs = runs_response.data or []
        states: list[dict[str, Any]] = []
        for run_row in runs:
            run_id = run_row["run_id"]
            steps_response = (
                client.table("flow_steps")
                .select(
                    (
                        "run_id,step_id,step_order,step_text,status,summary,policy_id,"
                        "safety_decision,policy_trace_id,updated_at"
                    )
                )
                .eq("run_id", run_id)
                .order("step_order")
                .execute()
            )
            step_rows = steps_response.data or []
            states.append(
                {
                    "run": run_row,
                    "steps": step_rows,
                    "resumable": run_row.get("status") == "running",
                }
            )
        return states
