import unittest

from backend.utils.flow.contracts import (
    PersonaStateDelta,
    PersonaStateSnapshot,
    TaskStateDelta,
    TaskStateSnapshot,
)
from backend.utils.flow.stores import (
    PlanStore,
    PersonaStateStore,
    TaskStateStore,
    VersionConflictError,
)


def _persona_snapshot(run_id: str) -> PersonaStateSnapshot:
    return PersonaStateSnapshot(
        run_id=run_id,
        version=0,
        metric_name="frustration",
        metric_value=1.0,
        emotional_state="calm",
        unresolved_issue_count=0,
        compressed_progress="start",
    )


def _task_snapshot(run_id: str) -> TaskStateSnapshot:
    return TaskStateSnapshot(
        run_id=run_id,
        version=0,
        current_goal="Complete signup",
        step_cursor="step-1",
        current_url="https://example.com",
        observation_hash="obs:0",
        completed_subgoals=(),
        blocked_reason=None,
    )


class FlowStoreTests(unittest.TestCase):
    def test_persona_store_rejects_stale_version(self):
        store = PersonaStateStore()
        run_id = "run-1"
        store.init_state(_persona_snapshot(run_id))

        store.apply_delta(
            run_id=run_id,
            delta=PersonaStateDelta(
                base_version=0,
                metric_after=3.0,
                emotional_state_after="uneasy",
                new_issues=[],
                repeated_actions={},
                should_quit=False,
                quit_reason=None,
            ),
            expected_version=0,
        )

        with self.assertRaises(VersionConflictError):
            store.apply_delta(
                run_id=run_id,
                delta=PersonaStateDelta(
                    base_version=0,
                    metric_after=4.0,
                    emotional_state_after="frustrated",
                    new_issues=[],
                    repeated_actions={},
                    should_quit=False,
                    quit_reason=None,
                ),
                expected_version=0,
            )

    def test_task_and_persona_versioning_are_independent(self):
        run_id = "run-2"
        persona_store = PersonaStateStore()
        task_store = TaskStateStore()
        persona_store.init_state(_persona_snapshot(run_id))
        task_store.init_state(_task_snapshot(run_id))

        persona_store.apply_delta(
            run_id=run_id,
            delta=PersonaStateDelta(
                base_version=0,
                metric_after=2.0,
                emotional_state_after="uneasy",
                new_issues=["tiny text"],
                repeated_actions={"click@/signup": 2},
                should_quit=False,
                quit_reason=None,
            ),
            expected_version=0,
        )

        self.assertEqual(1, persona_store.snapshot(run_id).version)
        self.assertEqual(0, task_store.snapshot(run_id).version)

        task_store.apply_delta(
            run_id=run_id,
            delta=TaskStateDelta(
                base_version=0,
                next_step_cursor="step-2",
                goal_progress_delta=0.4,
                completed_subgoals_add=["open signup page"],
                blocked_reason_after=None,
                requires_replan=False,
            ),
            expected_version=0,
        )

        self.assertEqual(1, task_store.snapshot(run_id).version)
        self.assertEqual(1, persona_store.snapshot(run_id).version)

    def test_plan_store_is_run_scoped_no_cross_run_bleed(self):
        store = PlanStore()
        store.init_plan("run-a", plan_id="plan-a", steps=["step 1", "step 2"])
        store.init_plan("run-b", plan_id="plan-b", steps=["alpha"])

        store.update_step_status("run-a", "step-0", "completed")

        run_a = store.get_plan("run-a")
        run_b = store.get_plan("run-b")

        self.assertEqual("completed", run_a.step_status["step-0"])
        self.assertEqual("not_started", run_b.step_status["step-0"])


if __name__ == "__main__":
    unittest.main()
