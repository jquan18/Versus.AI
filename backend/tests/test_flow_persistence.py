import asyncio
import unittest

from backend.utils.flow.persistence import (
    FlowPersistenceRepository,
    FlowRunRecoveryState,
    PersistentVersionConflictError,
)


class _FakeResponse:
    def __init__(self, data):
        self.data = data


class _FakeTable:
    def __init__(self, table_name: str, registry: list, read_data: dict[str, list[dict]]):
        self.table_name = table_name
        self.registry = registry
        self.read_data = read_data
        self.payload = None
        self.filters = []
        self.order_by = None
        self.limit_n = None

    def upsert(self, payload, on_conflict=None):
        self.payload = {"op": "upsert", "payload": payload, "on_conflict": on_conflict}
        return self

    def update(self, payload):
        self.payload = {"op": "update", "payload": payload}
        return self

    def eq(self, column, value):
        self.filters.append((column, value))
        return self

    def select(self, columns):
        self.payload = {"op": "select", "columns": columns}
        return self

    def order(self, column, desc=False):
        self.order_by = (column, desc)
        return self

    def limit(self, limit_n):
        self.limit_n = limit_n
        return self

    def execute(self):
        if self.payload and self.payload.get("op") == "select":
            rows = list(self.read_data.get(self.table_name, []))
            for column, value in self.filters:
                rows = [row for row in rows if row.get(column) == value]

            if self.order_by is not None:
                column, desc = self.order_by
                rows = sorted(rows, key=lambda row: row.get(column), reverse=desc)

            if self.limit_n is not None:
                rows = rows[: self.limit_n]

            return _FakeResponse(rows)

        self.registry.append(
            {
                "table": self.table_name,
                "payload": self.payload,
                "filters": list(self.filters),
            }
        )
        return _FakeResponse({"ok": True})


class _FakeRpc:
    def __init__(self, fn_name: str, params: dict, rpc_result, rpc_calls):
        self.fn_name = fn_name
        self.params = params
        self.rpc_result = rpc_result
        self.rpc_calls = rpc_calls

    def execute(self):
        self.rpc_calls.append({"function": self.fn_name, "params": self.params})
        return _FakeResponse(self.rpc_result)


class _FakeClient:
    def __init__(self, rpc_result=None, read_data=None):
        self.writes = []
        self.rpc_calls = []
        self.rpc_result = rpc_result if rpc_result is not None else {"ok": True}
        self.read_data = read_data or {}

    def table(self, table_name):
        return _FakeTable(table_name, self.writes, self.read_data)

    def rpc(self, fn_name, params):
        return _FakeRpc(fn_name, params, self.rpc_result, self.rpc_calls)


class FlowPersistenceTests(unittest.TestCase):
    def test_initialize_run_writes_flow_rows(self):
        fake_client = _FakeClient()
        repo = FlowPersistenceRepository(client_factory=lambda: fake_client, use_thread=False)

        asyncio.run(
            repo.initialize_run(
                run_id="run-1",
                plan_id="plan-1",
                goal="signup",
                steps=[{"step_id": "step-0", "step_order": 0, "step_text": "open page"}],
                persona_version=0,
                task_version=0,
                test_id="test-1",
                persona="Margaret",
                site="https://example.com",
            )
        )

        tables = [entry["table"] for entry in fake_client.writes]
        self.assertIn("flow_runs", tables)
        self.assertIn("flow_steps", tables)

    def test_commit_step_raises_on_persistent_version_conflict(self):
        fake_client = _FakeClient(rpc_result={"ok": False, "error": "version_conflict"})
        repo = FlowPersistenceRepository(client_factory=lambda: fake_client, use_thread=False)

        with self.assertRaises(PersistentVersionConflictError):
            asyncio.run(
                repo.commit_step(
                    run_id="run-1",
                    expected_persona_version=0,
                    expected_task_version=0,
                    step_id="step-0",
                    step_status="completed",
                    step_summary="ok",
                    run_status="running",
                    terminal_reason=None,
                    policy_trace_id=None,
                    plan_revision=None,
                )
            )

    def test_load_run_recovery_state_returns_none_when_run_missing(self):
        fake_client = _FakeClient(read_data={"flow_runs": []})
        repo = FlowPersistenceRepository(client_factory=lambda: fake_client, use_thread=False)

        state = asyncio.run(repo.load_run_recovery_state(run_id="missing-run"))
        self.assertIsNone(state)

    def test_load_run_recovery_state_returns_ordered_steps(self):
        fake_client = _FakeClient(
            read_data={
                "flow_runs": [
                    {
                        "run_id": "run-1",
                        "status": "running",
                        "goal": "signup",
                        "plan_id": "plan-1",
                        "plan_revision": 2,
                        "persona_version": 3,
                        "task_version": 3,
                    }
                ],
                "flow_steps": [
                    {"run_id": "run-1", "step_id": "step-2", "step_order": 2, "status": "not_started"},
                    {"run_id": "run-1", "step_id": "step-0", "step_order": 0, "status": "completed"},
                    {"run_id": "run-1", "step_id": "step-1", "step_order": 1, "status": "in_progress"},
                    {"run_id": "other-run", "step_id": "step-x", "step_order": 0, "status": "completed"},
                ],
            }
        )
        repo = FlowPersistenceRepository(client_factory=lambda: fake_client, use_thread=False)

        state = asyncio.run(repo.load_run_recovery_state(run_id="run-1"))
        self.assertIsInstance(state, FlowRunRecoveryState)
        self.assertTrue(state.resumable)
        self.assertEqual("run-1", state.run["run_id"])
        self.assertEqual(3, len(state.steps))
        self.assertEqual(["step-0", "step-1", "step-2"], [row["step_id"] for row in state.steps])

    def test_load_run_recovery_state_marks_terminal_runs_not_resumable(self):
        fake_client = _FakeClient(
            read_data={
                "flow_runs": [
                    {
                        "run_id": "run-2",
                        "status": "terminated_error",
                        "goal": "signup",
                        "plan_id": "plan-2",
                        "plan_revision": 1,
                        "persona_version": 2,
                        "task_version": 2,
                    }
                ],
                "flow_steps": [],
            }
        )
        repo = FlowPersistenceRepository(client_factory=lambda: fake_client, use_thread=False)

        state = asyncio.run(repo.load_run_recovery_state(run_id="run-2"))
        self.assertIsInstance(state, FlowRunRecoveryState)
        self.assertFalse(state.resumable)

    def test_list_test_recovery_states_filters_by_test_id(self):
        fake_client = _FakeClient(
            read_data={
                "flow_runs": [
                    {
                        "run_id": "run-1",
                        "test_id": "test-a",
                        "status": "running",
                        "goal": "signup",
                        "plan_id": "plan-1",
                    },
                    {
                        "run_id": "run-2",
                        "test_id": "test-b",
                        "status": "completed",
                        "goal": "signup",
                        "plan_id": "plan-2",
                    },
                ],
                "flow_steps": [
                    {"run_id": "run-1", "step_id": "step-0", "step_order": 0, "status": "in_progress"},
                    {"run_id": "run-2", "step_id": "step-0", "step_order": 0, "status": "completed"},
                ],
            }
        )
        repo = FlowPersistenceRepository(client_factory=lambda: fake_client, use_thread=False)

        states = asyncio.run(repo.list_test_recovery_states(test_id="test-a"))
        self.assertEqual(1, len(states))
        self.assertEqual("run-1", states[0].run["run_id"])
        self.assertTrue(states[0].resumable)


if __name__ == "__main__":
    unittest.main()
