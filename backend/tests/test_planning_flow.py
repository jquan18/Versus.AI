import asyncio
import unittest

from backend.utils.flow.contracts import (
    PersonaStateDelta,
    PersonaStateSnapshot,
    StepExecutionResult,
    TaskStateDelta,
    TaskStateSnapshot,
    ToolResult,
)
from backend.utils.flow.planning_flow import FlowRunRequest, PlanningFlow
from backend.utils.flow.persistence import FlowRunRecoveryState, PersistentVersionConflictError
from backend.utils.flow.stores import (
    EvidenceStore,
    EventLog,
    PlanStore,
    PersonaStateStore,
    TaskStateStore,
)


def _make_flow() -> PlanningFlow:
    return PlanningFlow(
        persona_store=PersonaStateStore(),
        task_store=TaskStateStore(),
        plan_store=PlanStore(),
        event_log=EventLog(),
        evidence_store=EvidenceStore(),
    )


def _persona_snapshot(run_id: str) -> PersonaStateSnapshot:
    return PersonaStateSnapshot(
        run_id=run_id,
        version=0,
        metric_name="frustration",
        metric_value=0.0,
        emotional_state="calm",
        unresolved_issue_count=0,
        compressed_progress="start",
    )


def _task_snapshot(run_id: str) -> TaskStateSnapshot:
    return TaskStateSnapshot(
        run_id=run_id,
        version=0,
        current_goal="Goal",
        step_cursor="step-0",
        current_url="https://example.com",
        observation_hash="obs:0",
        completed_subgoals=(),
        blocked_reason=None,
    )


def _ok_result(request) -> StepExecutionResult:
    return StepExecutionResult(
        run_id=request.run_id,
        step_id=request.step_id,
        plan_step_status="completed",
        run_status="continue",
        summary="ok",
        tool_results=[
            ToolResult(
                run_id=request.run_id,
                plan_id=request.plan_id,
                step_id=request.step_id,
                action_index=0,
                tool_call_id="tc-1",
                tool_name="browser.click",
                status="ok",
                output=None,
                error_code=None,
                error_message=None,
                refusal=None,
                safety_check=None,
                page_before_url="https://example.com",
                page_after_url="https://example.com/next",
                page_changed=True,
                observation_before_hash="obs:0",
                observation_after_hash="obs:1",
                latency_ms=25,
                timestamp_utc="2026-02-13T00:00:00Z",
                metric_delta=0.5,
                issue_tags=[],
                issue_evidence_bundle_id=None,
                requires_replan=False,
            )
        ],
        persona_delta=PersonaStateDelta(
            base_version=request.persona_state.version,
            metric_after=request.persona_state.metric_value + 0.5,
            emotional_state_after=request.persona_state.emotional_state,
            new_issues=[],
            repeated_actions={},
            should_quit=False,
            quit_reason=None,
        ),
        task_delta=TaskStateDelta(
            base_version=request.task_state.version,
            next_step_cursor=request.step_id,
            goal_progress_delta=0.2,
            completed_subgoals_add=[],
            blocked_reason_after=None,
            requires_replan=False,
        ),
        replan_required=False,
        replan_hint=None,
    )


class PlanningFlowTests(unittest.TestCase):
    def test_flow_emits_state_machine_events(self):
        emitted = []

        async def on_event(event):
            emitted.append(event)

        flow = PlanningFlow(
            persona_store=PersonaStateStore(),
            task_store=TaskStateStore(),
            plan_store=PlanStore(),
            event_log=EventLog(),
            evidence_store=EvidenceStore(),
            event_callback=on_event,
        )

        async def execute_step(request):
            step_result = _ok_result(request)
            step_result.plan_step_status = "completed"
            step_result.run_status = "completed"
            step_result.summary = "done"
            return step_result

        async def run_test():
            return await flow.run(
                FlowRunRequest(
                    run_id="run-events",
                    test_id="test-events",
                    persona="Margaret",
                    site="https://example.com",
                    goal="signup",
                    plan_steps=["step-a"],
                    persona_state=_persona_snapshot("run-events"),
                    task_state=_task_snapshot("run-events"),
                    max_steps=2,
                ),
                execute_step=execute_step,
            )

        result = asyncio.run(run_test())
        self.assertEqual("completed", result.run_status)
        phases = {(e.get("phase"), e.get("phase_status")) for e in emitted}
        self.assertIn(("plan", "start"), phases)
        self.assertIn(("plan", "end"), phases)
        self.assertIn(("gate", "start"), phases)
        self.assertIn(("gate", "end"), phases)
        self.assertIn(("execute", "start"), phases)
        self.assertIn(("execute", "end"), phases)
        self.assertIn(("commit", "end"), phases)
        self.assertIn(("refine", "end"), phases)

    def test_load_recovery_state_delegates_to_persistence(self):
        expected_state = FlowRunRecoveryState(run={"run_id": "run-recover"}, steps=[], resumable=True)

        class FakePersistence:
            async def load_run_recovery_state(self, *, run_id: str):
                if run_id == "run-recover":
                    return expected_state
                return None

        flow = PlanningFlow(
            persona_store=PersonaStateStore(),
            task_store=TaskStateStore(),
            plan_store=PlanStore(),
            event_log=EventLog(),
            evidence_store=EvidenceStore(),
            persistence=FakePersistence(),
        )

        result = asyncio.run(flow.load_recovery_state("run-recover"))
        self.assertEqual(expected_state, result)

    def test_policy_gate_blocks_side_effect_step(self):
        flow = _make_flow()
        called = {"value": False}

        async def execute_step(_request):
            called["value"] = True
            return _ok_result(_request)

        async def run_test():
            return await flow.run(
                FlowRunRequest(
                    run_id="run-policy",
                    goal="delete data",
                    plan_steps=["DELETE ALL user data now"],
                    persona_state=_persona_snapshot("run-policy"),
                    task_state=_task_snapshot("run-policy"),
                    max_steps=3,
                ),
                execute_step=execute_step,
            )

        result = asyncio.run(run_test())

        self.assertFalse(called["value"])
        self.assertEqual("terminated_policy_block", result.run_status)
        self.assertEqual("blocked", result.plan.step_status["step-0"])

    def test_refusal_propagates_to_terminal_state(self):
        flow = _make_flow()

        async def execute_step(request):
            step_result = _ok_result(request)
            step_result.plan_step_status = "refused"
            step_result.run_status = "terminated_refusal"
            step_result.tool_results[0].status = "refusal"
            step_result.tool_results[0].refusal = {
                "refusal_type": "rage_quit",
                "reason": "too frustrated",
                "metric_name": "frustration",
                "metric_value": 9.0,
                "threshold": 8.0,
                "terminal": True,
            }
            return step_result

        async def run_test():
            return await flow.run(
                FlowRunRequest(
                    run_id="run-refusal",
                    goal="signup",
                    plan_steps=["fill form"],
                    persona_state=_persona_snapshot("run-refusal"),
                    task_state=_task_snapshot("run-refusal"),
                    max_steps=3,
                ),
                execute_step=execute_step,
            )

        result = asyncio.run(run_test())
        self.assertEqual("terminated_refusal", result.run_status)
        self.assertEqual("refused", result.plan.step_status["step-0"])

    def test_max_step_overflow_returns_terminated_abandoned(self):
        flow = _make_flow()

        async def execute_step(request):
            return _ok_result(request)

        async def run_test():
            return await flow.run(
                FlowRunRequest(
                    run_id="run-abandon",
                    goal="signup",
                    plan_steps=["a", "b", "c"],
                    persona_state=_persona_snapshot("run-abandon"),
                    task_state=_task_snapshot("run-abandon"),
                    max_steps=1,
                ),
                execute_step=execute_step,
            )

        result = asyncio.run(run_test())
        self.assertEqual("terminated_abandoned", result.run_status)
        self.assertEqual("completed", result.plan.step_status["step-0"])
        self.assertEqual("abandoned", result.plan.step_status["step-1"])

    def test_in_progress_step_does_not_complete_run_early(self):
        flow = _make_flow()
        calls = {"count": 0}

        async def execute_step(request):
            calls["count"] += 1
            step_result = _ok_result(request)
            if calls["count"] == 1:
                step_result.plan_step_status = "in_progress"
                step_result.run_status = "continue"
                step_result.summary = "continuing"
            else:
                step_result.plan_step_status = "completed"
                step_result.run_status = "completed"
                step_result.summary = "done"
            return step_result

        async def run_test():
            return await flow.run(
                FlowRunRequest(
                    run_id="run-in-progress",
                    goal="signup",
                    plan_steps=["a"],
                    persona_state=_persona_snapshot("run-in-progress"),
                    task_state=_task_snapshot("run-in-progress"),
                    max_steps=3,
                ),
                execute_step=execute_step,
            )

        result = asyncio.run(run_test())
        self.assertEqual(2, calls["count"])
        self.assertEqual("completed", result.run_status)
        self.assertEqual("completed", result.plan.step_status["step-0"])

    def test_completed_run_marks_terminal_when_no_steps_remain(self):
        class FakePersistence:
            def __init__(self):
                self.mark_calls = []

            async def initialize_run(self, **_kwargs):
                return None

            async def update_step_status(self, **_kwargs):
                return None

            async def commit_step(self, **_kwargs):
                return {"ok": True}

            async def mark_terminal(self, **kwargs):
                self.mark_calls.append(kwargs)
                return {"ok": True}

        persistence = FakePersistence()
        flow = PlanningFlow(
            persona_store=PersonaStateStore(),
            task_store=TaskStateStore(),
            plan_store=PlanStore(),
            event_log=EventLog(),
            evidence_store=EvidenceStore(),
            persistence=persistence,
        )

        async def execute_step(request):
            step_result = _ok_result(request)
            step_result.plan_step_status = "completed"
            step_result.run_status = "continue"
            step_result.summary = "step done but run still continuing"
            return step_result

        async def run_test():
            return await flow.run(
                FlowRunRequest(
                    run_id="run-mark-complete",
                    goal="signup",
                    plan_steps=["single-step"],
                    persona_state=_persona_snapshot("run-mark-complete"),
                    task_state=_task_snapshot("run-mark-complete"),
                    max_steps=3,
                ),
                execute_step=execute_step,
            )

        result = asyncio.run(run_test())
        self.assertEqual("completed", result.run_status)
        self.assertGreaterEqual(len(persistence.mark_calls), 1)
        self.assertEqual("completed", persistence.mark_calls[-1]["run_status"])

    def test_issue_without_evidence_bundle_is_not_committed(self):
        flow = _make_flow()

        async def execute_step(request):
            step_result = _ok_result(request)
            step_result.tool_results[0].issue_tags = ["broken button"]
            step_result.tool_results[0].issue_evidence_bundle_id = None
            return step_result

        async def run_test():
            return await flow.run(
                FlowRunRequest(
                    run_id="run-evidence",
                    goal="signup",
                    plan_steps=["validate issue gate"],
                    persona_state=_persona_snapshot("run-evidence"),
                    task_state=_task_snapshot("run-evidence"),
                    max_steps=2,
                ),
                execute_step=execute_step,
            )

        result = asyncio.run(run_test())
        self.assertEqual("terminated_error", result.run_status)
        self.assertIn("evidence_bundle", result.summary)

    def test_persistence_version_conflict_terminates_error(self):
        class FakePersistence:
            def __init__(self):
                self.init_called = False
                self.in_progress_updates = 0

            async def initialize_run(self, **_kwargs):
                self.init_called = True

            async def update_step_status(self, **kwargs):
                if kwargs.get("status") == "in_progress":
                    self.in_progress_updates += 1

            async def commit_step(self, **_kwargs):
                raise PersistentVersionConflictError("persistent version conflict")

            async def mark_terminal(self, **_kwargs):
                return {"ok": True}

        persistence = FakePersistence()
        flow = PlanningFlow(
            persona_store=PersonaStateStore(),
            task_store=TaskStateStore(),
            plan_store=PlanStore(),
            event_log=EventLog(),
            evidence_store=EvidenceStore(),
            persistence=persistence,
        )

        async def execute_step(request):
            return _ok_result(request)

        async def run_test():
            return await flow.run(
                FlowRunRequest(
                    run_id="run-persist-conflict",
                    goal="signup",
                    plan_steps=["a"],
                    persona_state=_persona_snapshot("run-persist-conflict"),
                    task_state=_task_snapshot("run-persist-conflict"),
                    max_steps=2,
                ),
                execute_step=execute_step,
            )

        result = asyncio.run(run_test())
        self.assertTrue(persistence.init_called)
        self.assertEqual(1, persistence.in_progress_updates)
        self.assertEqual("terminated_error", result.run_status)
        self.assertIn("persistent_version_conflict", result.summary)


if __name__ == "__main__":
    unittest.main()
