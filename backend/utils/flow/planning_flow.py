"""
PlanningFlow runtime loop with transactional commits.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Awaitable, Callable
from uuid import uuid4

from .contracts import (
    PersonaStateSnapshot,
    RunStatus,
    StepExecutionRequest,
    StepExecutionResult,
    TaskStateSnapshot,
    ToolResult,
)
from .safety import SafetyPolicyGate
from .persistence import (
    FlowPersistenceRepository,
    FlowRunRecoveryState,
    PersistentStoreError,
    PersistentVersionConflictError,
)
from .stores import (
    EvidenceStore,
    EventLog,
    PlanStore,
    PersonaStateStore,
    RunPlan,
    TaskStateStore,
    VersionConflictError,
)

StepExecutor = Callable[[StepExecutionRequest], Awaitable[StepExecutionResult]]


@dataclass(frozen=True)
class FlowRunRequest:
    run_id: str
    goal: str
    plan_steps: list[str]
    persona_state: PersonaStateSnapshot
    task_state: TaskStateSnapshot
    max_steps: int
    test_id: str | None = None
    persona: str | None = None
    site: str | None = None
    max_actions_per_step: int = 4
    step_timeout_sec: int = 120
    plan_id: str | None = None


@dataclass
class FlowRunResult:
    run_id: str
    run_status: RunStatus
    summary: str
    plan: RunPlan


class PlanningFlow:
    """Planner-owned runtime with strict snapshot/delta commits."""

    def __init__(
        self,
        *,
        persona_store: PersonaStateStore | None = None,
        task_store: TaskStateStore | None = None,
        plan_store: PlanStore | None = None,
        event_log: EventLog | None = None,
        evidence_store: EvidenceStore | None = None,
        policy_gate: SafetyPolicyGate | None = None,
        persistence: FlowPersistenceRepository | None = None,
    ) -> None:
        self.persona_store = persona_store or PersonaStateStore()
        self.task_store = task_store or TaskStateStore()
        self.plan_store = plan_store or PlanStore()
        self.event_log = event_log or EventLog()
        self.evidence_store = evidence_store or EvidenceStore()
        self.policy_gate = policy_gate or SafetyPolicyGate()
        self.persistence = persistence

    async def load_recovery_state(self, run_id: str) -> FlowRunRecoveryState | None:
        """Read persisted run + step state for lightweight recovery decisions."""
        if not self.persistence:
            return None
        return await self.persistence.load_run_recovery_state(run_id=run_id)

    async def run(self, request: FlowRunRequest, execute_step: StepExecutor) -> FlowRunResult:
        self.persona_store.init_state(request.persona_state)
        self.task_store.init_state(request.task_state)

        plan_id = request.plan_id or f"plan_{uuid4().hex[:8]}"
        steps = request.plan_steps or [request.goal]
        plan = self.plan_store.init_plan(request.run_id, plan_id, steps)

        if self.persistence:
            step_records = [
                {"step_id": step.step_id, "step_order": index, "step_text": step.text}
                for index, step in enumerate(plan.steps)
            ]
            await self.persistence.initialize_run(
                run_id=request.run_id,
                plan_id=plan.plan_id,
                goal=request.goal,
                steps=step_records,
                persona_version=request.persona_state.version,
                task_version=request.task_state.version,
                test_id=request.test_id,
                persona=request.persona,
                site=request.site,
            )

        steps_executed = 0
        while True:
            step = plan.next_executable_step()
            if step is None:
                if self.persistence:
                    await self.persistence.mark_terminal(
                        run_id=request.run_id,
                        run_status="completed",
                        terminal_reason="Plan completed",
                    )
                return FlowRunResult(
                    run_id=request.run_id,
                    run_status="completed",
                    summary="Plan completed",
                    plan=plan,
                )

            if steps_executed >= request.max_steps:
                self.plan_store.mark_remaining(request.run_id, step.step_id, "abandoned")
                if self.persistence:
                    await self.persistence.update_step_status(
                        run_id=request.run_id,
                        step_id=step.step_id,
                        status="abandoned",
                        summary="Exceeded step budget",
                    )
                    await self.persistence.mark_terminal(
                        run_id=request.run_id,
                        run_status="terminated_abandoned",
                        terminal_reason="Exceeded step budget",
                    )
                self.event_log.append(
                    request.run_id,
                    {
                        "type": "run_terminated",
                        "step_id": step.step_id,
                        "reason": "max_steps_exceeded",
                        "run_status": "terminated_abandoned",
                    },
                )
                return FlowRunResult(
                    run_id=request.run_id,
                    run_status="terminated_abandoned",
                    summary="Exceeded step budget",
                    plan=plan,
                )

            persona_snapshot = self.persona_store.snapshot(request.run_id)
            task_snapshot = self.task_store.snapshot(request.run_id)

            safety = self.policy_gate.evaluate(
                run_id=request.run_id,
                step_id=step.step_id,
                step_text=step.text,
            )
            if safety.decision == "policy_blocked":
                self.plan_store.update_step_status(request.run_id, step.step_id, "blocked")
                if self.persistence:
                    await self.persistence.update_step_status(
                        run_id=request.run_id,
                        step_id=step.step_id,
                        status="blocked",
                        summary=f"Policy blocked step: {safety.policy_id}",
                        policy_id=safety.policy_id,
                        safety_decision=safety.decision,
                        policy_trace_id=safety.trace_id,
                    )
                    await self.persistence.mark_terminal(
                        run_id=request.run_id,
                        run_status="terminated_policy_block",
                        terminal_reason=f"Policy blocked step: {safety.policy_id}",
                        policy_trace_id=safety.trace_id,
                    )
                self.event_log.append(
                    request.run_id,
                    {
                        "type": "policy_blocked",
                        "step_id": step.step_id,
                        "policy_id": safety.policy_id,
                        "trace_id": safety.trace_id,
                    },
                )
                return FlowRunResult(
                    run_id=request.run_id,
                    run_status="terminated_policy_block",
                    summary=f"Policy blocked step: {safety.policy_id}",
                    plan=plan,
                )

            if safety.decision == "requires_confirmation":
                self.plan_store.update_step_status(request.run_id, step.step_id, "blocked")
                if self.persistence:
                    await self.persistence.update_step_status(
                        run_id=request.run_id,
                        step_id=step.step_id,
                        status="blocked",
                        summary=f"Confirmation required: {safety.policy_id}",
                        policy_id=safety.policy_id,
                        safety_decision=safety.decision,
                        policy_trace_id=safety.trace_id,
                    )
                    await self.persistence.mark_terminal(
                        run_id=request.run_id,
                        run_status="terminated_confirmation_required",
                        terminal_reason=f"Confirmation required: {safety.policy_id}",
                        policy_trace_id=safety.trace_id,
                    )
                self.event_log.append(
                    request.run_id,
                    {
                        "type": "confirmation_required",
                        "step_id": step.step_id,
                        "policy_id": safety.policy_id,
                        "trace_id": safety.trace_id,
                    },
                )
                return FlowRunResult(
                    run_id=request.run_id,
                    run_status="terminated_confirmation_required",
                    summary=f"Confirmation required: {safety.policy_id}",
                    plan=plan,
                )

            self.plan_store.update_step_status(request.run_id, step.step_id, "in_progress")
            if self.persistence:
                await self.persistence.update_step_status(
                    run_id=request.run_id,
                    step_id=step.step_id,
                    status="in_progress",
                    summary=f"Executing step: {step.text}",
                    policy_id=safety.policy_id,
                    safety_decision=safety.decision,
                    policy_trace_id=safety.trace_id,
                )
            execution_request = StepExecutionRequest(
                run_id=request.run_id,
                plan_id=plan.plan_id,
                step_id=step.step_id,
                step_text=step.text,
                plan_revision=plan.revision,
                persona_state=persona_snapshot,
                task_state=task_snapshot,
                max_actions_per_step=request.max_actions_per_step,
                step_timeout_sec=request.step_timeout_sec,
                safety_decision=safety.decision,
                safety_policy_id=safety.policy_id,
                safety_trace_id=safety.trace_id,
                safety_rationale=safety.rationale,
            )

            try:
                step_result = await execute_step(execution_request)
                self._validate_issue_evidence(step_result.tool_results)

                if self.persistence:
                    policy_trace_id = self._extract_policy_trace(step_result.tool_results) or safety.trace_id
                    persisted_run_status = "running" if step_result.run_status == "continue" else step_result.run_status
                    await self.persistence.commit_step(
                        run_id=request.run_id,
                        expected_persona_version=persona_snapshot.version,
                        expected_task_version=task_snapshot.version,
                        step_id=step.step_id,
                        step_status=step_result.plan_step_status,
                        step_summary=step_result.summary,
                        run_status=persisted_run_status,
                        terminal_reason=step_result.summary if step_result.run_status != "continue" else None,
                        policy_trace_id=policy_trace_id,
                        plan_revision=plan.revision if step_result.replan_required else None,
                    )

                self.persona_store.apply_delta(
                    run_id=request.run_id,
                    delta=step_result.persona_delta,
                    expected_version=persona_snapshot.version,
                )
                self.task_store.apply_delta(
                    run_id=request.run_id,
                    delta=step_result.task_delta,
                    expected_version=task_snapshot.version,
                )
            except PersistentVersionConflictError:
                self.plan_store.update_step_status(request.run_id, step.step_id, "failed")
                if self.persistence:
                    await self.persistence.mark_terminal(
                        run_id=request.run_id,
                        run_status="terminated_error",
                        terminal_reason="persistent_version_conflict",
                    )
                return FlowRunResult(
                    run_id=request.run_id,
                    run_status="terminated_error",
                    summary="persistent_version_conflict",
                    plan=plan,
                )
            except PersistentStoreError as exc:
                self.plan_store.update_step_status(request.run_id, step.step_id, "failed")
                return FlowRunResult(
                    run_id=request.run_id,
                    run_status="terminated_error",
                    summary=f"persistent_store_error: {exc}",
                    plan=plan,
                )
            except VersionConflictError as exc:
                self.plan_store.update_step_status(request.run_id, step.step_id, "failed")
                if self.persistence:
                    await self.persistence.mark_terminal(
                        run_id=request.run_id,
                        run_status="terminated_error",
                        terminal_reason=f"state_version_conflict: {exc}",
                    )
                return FlowRunResult(
                    run_id=request.run_id,
                    run_status="terminated_error",
                    summary=f"state_version_conflict: {exc}",
                    plan=plan,
                )
            except ValueError as exc:
                self.plan_store.update_step_status(request.run_id, step.step_id, "failed")
                if self.persistence:
                    await self.persistence.mark_terminal(
                        run_id=request.run_id,
                        run_status="terminated_error",
                        terminal_reason=str(exc),
                    )
                return FlowRunResult(
                    run_id=request.run_id,
                    run_status="terminated_error",
                    summary=str(exc),
                    plan=plan,
                )
            except Exception as exc:  # pragma: no cover - defensive safety net
                self.plan_store.update_step_status(request.run_id, step.step_id, "failed")
                if self.persistence:
                    await self.persistence.mark_terminal(
                        run_id=request.run_id,
                        run_status="terminated_error",
                        terminal_reason=f"step_execution_error: {exc}",
                    )
                return FlowRunResult(
                    run_id=request.run_id,
                    run_status="terminated_error",
                    summary=f"step_execution_error: {exc}",
                    plan=plan,
                )

            self.plan_store.update_step_status(request.run_id, step.step_id, step_result.plan_step_status)
            self.event_log.append(
                request.run_id,
                {
                    "type": "step_committed",
                    "step_id": step.step_id,
                    "step_status": step_result.plan_step_status,
                    "run_status": step_result.run_status,
                    "summary": step_result.summary,
                    "tool_result_count": len(step_result.tool_results),
                },
            )
            steps_executed += 1

            if step_result.replan_required:
                self.plan_store.bump_revision(request.run_id)

            if step_result.run_status != "continue":
                if self.persistence:
                    await self.persistence.mark_terminal(
                        run_id=request.run_id,
                        run_status=step_result.run_status,
                        terminal_reason=step_result.summary,
                        policy_trace_id=self._extract_policy_trace(step_result.tool_results),
                    )
                return FlowRunResult(
                    run_id=request.run_id,
                    run_status=step_result.run_status,
                    summary=step_result.summary,
                    plan=plan,
                )

    def _validate_issue_evidence(self, tool_results: list[ToolResult]) -> None:
        for tool_result in tool_results:
            if tool_result.issue_tags and not tool_result.issue_evidence_bundle_id:
                raise ValueError("issue_evidence_bundle_required: issue_tags present without issue_evidence_bundle_id")
            if (
                tool_result.issue_tags
                and tool_result.issue_evidence_bundle_id
                and not self.evidence_store.exists(tool_result.issue_evidence_bundle_id)
            ):
                raise ValueError("issue_evidence_bundle_unknown: bundle id not registered in evidence store")

    @staticmethod
    def _extract_policy_trace(tool_results: list[ToolResult]) -> str | None:
        for tool_result in tool_results:
            safety_check = tool_result.safety_check
            if isinstance(safety_check, dict):
                trace_id = safety_check.get("trace_id")
                if trace_id:
                    return trace_id
            else:
                trace_id = getattr(safety_check, "trace_id", None)
                if trace_id:
                    return trace_id
        return None
