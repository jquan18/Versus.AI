"""
Run-scoped in-memory stores for flow runtime.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from .contracts import (
    PersonaStateDelta,
    PersonaStateSnapshot,
    PlanStepStatus,
    TaskStateDelta,
    TaskStateSnapshot,
)


class VersionConflictError(RuntimeError):
    """Raised when optimistic-version checks fail."""


class PersonaStateStore:
    """Run-scoped persona state snapshots."""

    def __init__(self) -> None:
        self._states: dict[str, PersonaStateSnapshot] = {}

    def init_state(self, snapshot: PersonaStateSnapshot) -> None:
        self._states[snapshot.run_id] = snapshot

    def snapshot(self, run_id: str) -> PersonaStateSnapshot:
        return self._states[run_id]

    def apply_delta(self, run_id: str, delta: PersonaStateDelta, expected_version: int) -> PersonaStateSnapshot:
        current = self._states[run_id]
        if current.version != expected_version or delta.base_version != expected_version:
            raise VersionConflictError(
                f"persona version conflict: current={current.version}, expected={expected_version}, delta_base={delta.base_version}"
            )

        next_snapshot = PersonaStateSnapshot(
            run_id=run_id,
            version=current.version + 1,
            metric_name=current.metric_name,
            metric_value=delta.metric_after,
            emotional_state=delta.emotional_state_after,
            unresolved_issue_count=current.unresolved_issue_count + len(delta.new_issues),
            compressed_progress=current.compressed_progress,
        )
        self._states[run_id] = next_snapshot
        return next_snapshot


class TaskStateStore:
    """Run-scoped task state snapshots."""

    def __init__(self) -> None:
        self._states: dict[str, TaskStateSnapshot] = {}

    def init_state(self, snapshot: TaskStateSnapshot) -> None:
        self._states[snapshot.run_id] = snapshot

    def snapshot(self, run_id: str) -> TaskStateSnapshot:
        return self._states[run_id]

    def apply_delta(self, run_id: str, delta: TaskStateDelta, expected_version: int) -> TaskStateSnapshot:
        current = self._states[run_id]
        if current.version != expected_version or delta.base_version != expected_version:
            raise VersionConflictError(
                f"task version conflict: current={current.version}, expected={expected_version}, delta_base={delta.base_version}"
            )

        next_subgoals = tuple([*current.completed_subgoals, *delta.completed_subgoals_add])
        next_snapshot = TaskStateSnapshot(
            run_id=run_id,
            version=current.version + 1,
            current_goal=current.current_goal,
            step_cursor=delta.next_step_cursor or current.step_cursor,
            current_url=current.current_url,
            observation_hash=current.observation_hash,
            completed_subgoals=next_subgoals,
            blocked_reason=delta.blocked_reason_after,
        )
        self._states[run_id] = next_snapshot
        return next_snapshot


@dataclass
class PlanStepRecord:
    step_id: str
    text: str


@dataclass
class RunPlan:
    run_id: str
    plan_id: str
    revision: int = 0
    steps: list[PlanStepRecord] = field(default_factory=list)
    step_status: dict[str, PlanStepStatus] = field(default_factory=dict)

    def next_executable_step(self) -> PlanStepRecord | None:
        for step in self.steps:
            if self.step_status.get(step.step_id, "not_started") in {"not_started", "in_progress"}:
                return step
        return None


class PlanStore:
    """Run-scoped plan and step status state."""

    def __init__(self) -> None:
        self._plans: dict[str, RunPlan] = {}

    def init_plan(self, run_id: str, plan_id: str, steps: list[str]) -> RunPlan:
        records = [PlanStepRecord(step_id=f"step-{idx}", text=text) for idx, text in enumerate(steps)]
        statuses: dict[str, PlanStepStatus] = {record.step_id: "not_started" for record in records}
        plan = RunPlan(run_id=run_id, plan_id=plan_id, steps=records, step_status=statuses)
        self._plans[run_id] = plan
        return plan

    def get_plan(self, run_id: str) -> RunPlan:
        return self._plans[run_id]

    def update_step_status(self, run_id: str, step_id: str, status: PlanStepStatus) -> None:
        plan = self._plans[run_id]
        plan.step_status[step_id] = status

    def mark_remaining(self, run_id: str, from_step_id: str, status: PlanStepStatus) -> None:
        plan = self._plans[run_id]
        start_marking = False
        for step in plan.steps:
            if step.step_id == from_step_id:
                start_marking = True
            if start_marking and plan.step_status.get(step.step_id, "not_started") in {"not_started", "in_progress"}:
                plan.step_status[step.step_id] = status

    def bump_revision(self, run_id: str) -> None:
        self._plans[run_id].revision += 1


class EventLog:
    """Append-only per-run event log."""

    def __init__(self) -> None:
        self._events: dict[str, list[dict[str, Any]]] = {}

    def append(self, run_id: str, event: dict[str, Any]) -> None:
        self._events.setdefault(run_id, []).append(event)

    def events(self, run_id: str) -> list[dict[str, Any]]:
        return list(self._events.get(run_id, []))


class EvidenceStore:
    """Run-scoped issue evidence bundle registry."""

    def __init__(self) -> None:
        self._bundles: dict[str, dict[str, Any]] = {}

    def create_bundle(
        self,
        *,
        run_id: str,
        step_id: str,
        issue_tags: list[str],
        artifact_refs: list[str] | None = None,
        policy_trace_id: str | None = None,
    ) -> str:
        bundle_id = f"evi_{uuid4().hex[:12]}"
        self._bundles[bundle_id] = {
            "bundle_id": bundle_id,
            "run_id": run_id,
            "step_id": step_id,
            "issue_tags": list(issue_tags),
            "artifact_refs": artifact_refs or [],
            "policy_trace_id": policy_trace_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        return bundle_id

    def exists(self, bundle_id: str) -> bool:
        return bundle_id in self._bundles

    def get(self, bundle_id: str) -> dict[str, Any] | None:
        return self._bundles.get(bundle_id)
