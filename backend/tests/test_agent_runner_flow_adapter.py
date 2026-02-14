import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from backend.models.persona import BrowserConfig, Persona
from backend.utils.agent_runner import PersonaAgent
from backend.utils.flow.contracts import (
    PersonaStateSnapshot,
    StepExecutionRequest,
    TaskStateSnapshot,
)


class _SettingsStub:
    MAYNOR_BASE_URL = "https://example.invalid"
    EMBEDDING_MODEL = "embed"
    MEMORY_SCORING_MODEL = "score"
    ENABLE_VISION_ANALYSIS = False
    ENABLE_PLANNING = False
    ENABLE_NAVIGATION_CONTROL = False
    FLOW_MANAGED_RUNTIME = True

    def get_maynor_api_key(self):
        return None

    def get_google_api_key(self):
        return None


def _persona() -> Persona:
    return Persona(
        id="margaret_67_retiree",
        name="Margaret",
        age=67,
        archetype="accessibility_focused",
        icon="👵",
        enabled=True,
        quit_threshold=8,
        metric_name="frustration",
        traits="Needs larger text",
        triggers=["tiny text"],
        browser_config=BrowserConfig(step_timeout=60, max_steps=3, max_failures=2),
        llm_config=None,
    )


class AgentRunnerFlowAdapterTests(unittest.TestCase):
    def test_flow_adapter_preserves_legacy_run_result_schema(self):
        import backend.utils.agent_runner as agent_runner_module

        with patch.object(agent_runner_module, "get_settings", lambda: _SettingsStub()):
            agent = PersonaAgent(
                persona=_persona(),
                site_url="https://example.com",
                llm=object(),
                websocket_callback=None,
                browser_session=None,
            )

            async def fake_run_with_flow():
                return {
                    "persona": agent.persona.name,
                    "site": agent.site_url,
                    "completed": True,
                    "quit_reason": None,
                    "steps_taken": 2,
                    "final_metric_value": 3,
                    "issues_detected": [],
                    "final_result": "ok",
                    "thought_history": [],
                    "reproduction_steps": [],
                    "action_history": [],
                    "video_path": None,
                }

            with patch.object(agent, "_is_flow_managed_enabled", lambda: True):
                with patch.object(agent, "_run_with_flow_runtime", fake_run_with_flow):
                    result = asyncio.run(agent.run())

        self.assertTrue(result["completed"])
        self.assertIn("quit_reason", result)
        self.assertIn("issues_detected", result)
        self.assertIn("steps_taken", result)
        self.assertIn("final_metric_value", result)
        self.assertIn("final_result", result)
        self.assertIn("thought_history", result)
        self.assertIn("reproduction_steps", result)
        self.assertIn("action_history", result)
        self.assertIn("video_path", result)

    def test_execute_flow_step_stays_in_progress_until_agent_done(self):
        import backend.utils.agent_runner as agent_runner_module

        with patch.object(agent_runner_module, "get_settings", lambda: _SettingsStub()):
            agent = PersonaAgent(
                persona=_persona(),
                site_url="https://example.com",
                llm=object(),
                websocket_callback=None,
                browser_session=None,
            )

            class _FakeFlowAgent:
                def __init__(self):
                    self.state = SimpleNamespace(is_done=False)
                    self.browser_session = None

                async def step(self):
                    return None

            async def _noop(_arg):
                return None

            async def _fake_browser_state(_arg, **_kwargs):
                return SimpleNamespace(url="https://example.com/signup", title="Signup")

            agent._flow_agent = _FakeFlowAgent()
            agent._on_step_start = _noop
            agent._on_step_end = _noop
            agent._safe_browser_state = _fake_browser_state

            request = StepExecutionRequest(
                run_id="run-1",
                plan_id="plan-1",
                step_id="step-0",
                step_text="Complete signup",
                plan_revision=0,
                persona_state=PersonaStateSnapshot(
                    run_id="run-1",
                    version=0,
                    metric_name="frustration",
                    metric_value=0.0,
                    emotional_state="calm",
                    unresolved_issue_count=0,
                    compressed_progress="start",
                ),
                task_state=TaskStateSnapshot(
                    run_id="run-1",
                    version=0,
                    current_goal="Complete signup",
                    step_cursor="step-0",
                    current_url="https://example.com",
                    observation_hash="obs:0",
                    completed_subgoals=(),
                    blocked_reason=None,
                ),
                max_actions_per_step=4,
                step_timeout_sec=5,
            )

            result = asyncio.run(agent._execute_flow_step(request))
            self.assertEqual("continue", result.run_status)
            self.assertEqual("in_progress", result.plan_step_status)
            self.assertEqual([], result.task_delta.completed_subgoals_add)

    def test_execute_flow_step_terminates_on_hard_fatal_browser_error(self):
        import backend.utils.agent_runner as agent_runner_module

        with patch.object(agent_runner_module, "get_settings", lambda: _SettingsStub()):
            agent = PersonaAgent(
                persona=_persona(),
                site_url="https://example.com",
                llm=object(),
                websocket_callback=None,
                browser_session=None,
            )

            class _FakeFlowAgent:
                def __init__(self):
                    self.state = SimpleNamespace(
                        is_done=False,
                        consecutive_failures=0,
                        last_result=None,
                    )
                    self.settings = SimpleNamespace(max_failures=2, final_response_after_failure=True)
                    self.browser_session = None

                async def step(self):
                    self.state.consecutive_failures += 1
                    self.state.last_result = [
                        SimpleNamespace(
                            error=(
                                "Root CDP client not initialized"
                            )
                        )
                    ]
                    return None

            async def _noop(_arg):
                return None

            async def _fake_browser_state(_arg, **_kwargs):
                return SimpleNamespace(url="https://example.com/signup", title="Signup")

            end_called = False

            async def _mark_end_called(_arg):
                nonlocal end_called
                end_called = True

            agent._flow_agent = _FakeFlowAgent()
            agent._on_step_start = _noop
            agent._on_step_end = _mark_end_called
            agent._safe_browser_state = _fake_browser_state

            request = StepExecutionRequest(
                run_id="run-2",
                plan_id="plan-2",
                step_id="step-0",
                step_text="Complete signup",
                plan_revision=0,
                persona_state=PersonaStateSnapshot(
                    run_id="run-2",
                    version=0,
                    metric_name="frustration",
                    metric_value=0.0,
                    emotional_state="calm",
                    unresolved_issue_count=0,
                    compressed_progress="start",
                ),
                task_state=TaskStateSnapshot(
                    run_id="run-2",
                    version=0,
                    current_goal="Complete signup",
                    step_cursor="step-0",
                    current_url="https://example.com",
                    observation_hash="obs:0",
                    completed_subgoals=(),
                    blocked_reason=None,
                ),
                max_actions_per_step=4,
                step_timeout_sec=5,
            )

            result = asyncio.run(agent._execute_flow_step(request))
            self.assertEqual("terminated_error", result.run_status)
            self.assertEqual("failed", result.plan_step_status)
            self.assertEqual("browser_session_unavailable", result.tool_results[0].error_code)
            self.assertFalse(end_called, "step-end callback should not run after fatal step error")

    def test_execute_flow_step_keeps_startup_browser_state_error_recoverable(self):
        import backend.utils.agent_runner as agent_runner_module

        with patch.object(agent_runner_module, "get_settings", lambda: _SettingsStub()):
            agent = PersonaAgent(
                persona=_persona(),
                site_url="https://example.com",
                llm=object(),
                websocket_callback=None,
                browser_session=None,
            )

            class _FakeFlowAgent:
                def __init__(self):
                    self.state = SimpleNamespace(
                        is_done=False,
                        consecutive_failures=0,
                        last_result=None,
                    )
                    self.settings = SimpleNamespace(max_failures=8, final_response_after_failure=True)
                    self.browser_session = None

                async def step(self):
                    self.state.consecutive_failures += 1
                    self.state.last_result = [
                        SimpleNamespace(
                            error=(
                                "Expected at least one handler to return a non-None result, "
                                "but none did! ?▶ BrowserStateRequestEvent#a55f ✅ -> {}"
                            )
                        )
                    ]
                    return None

            async def _noop(_arg):
                return None

            async def _fake_browser_state(_arg, **_kwargs):
                return SimpleNamespace(url="https://example.com/signup", title="Signup")

            agent._flow_agent = _FakeFlowAgent()
            agent._on_step_start = _noop
            agent._on_step_end = _noop
            agent._safe_browser_state = _fake_browser_state

            request = StepExecutionRequest(
                run_id="run-2a",
                plan_id="plan-2a",
                step_id="step-0",
                step_text="Complete signup",
                plan_revision=0,
                persona_state=PersonaStateSnapshot(
                    run_id="run-2a",
                    version=0,
                    metric_name="frustration",
                    metric_value=0.0,
                    emotional_state="calm",
                    unresolved_issue_count=0,
                    compressed_progress="start",
                ),
                task_state=TaskStateSnapshot(
                    run_id="run-2a",
                    version=0,
                    current_goal="Complete signup",
                    step_cursor="step-0",
                    current_url="https://example.com",
                    observation_hash="obs:0",
                    completed_subgoals=(),
                    blocked_reason=None,
                ),
                max_actions_per_step=4,
                step_timeout_sec=5,
            )

            result = asyncio.run(agent._execute_flow_step(request))
            self.assertEqual("continue", result.run_status)
            self.assertEqual("in_progress", result.plan_step_status)
            self.assertEqual("step_execution_error", result.tool_results[0].error_code)
            self.assertIn("recoverable", result.summary)

    def test_fatal_browser_error_classifier(self):
        self.assertTrue(
            PersonaAgent._is_fatal_browser_error(
                "Expected at least one handler to return a non-None result, BrowserStateRequestEvent"
            )
        )
        self.assertTrue(PersonaAgent._is_fatal_browser_error("Root CDP client not initialized"))
        self.assertFalse(PersonaAgent._is_fatal_browser_error("Could not parse response from model output"))

    def test_execute_flow_step_continues_when_pre_step_browser_state_unavailable(self):
        import backend.utils.agent_runner as agent_runner_module

        with patch.object(agent_runner_module, "get_settings", lambda: _SettingsStub()):
            agent = PersonaAgent(
                persona=_persona(),
                site_url="https://example.com",
                llm=object(),
                websocket_callback=None,
                browser_session=None,
            )

            class _FakeFlowAgent:
                def __init__(self):
                    self.state = SimpleNamespace(is_done=False, consecutive_failures=0, last_result=None)
                    self.settings = SimpleNamespace(max_failures=2, final_response_after_failure=True)
                    self.browser_session = None
                    self.step_calls = 0

                async def step(self):
                    self.step_calls += 1
                    return None

            async def _noop(_arg):
                return None

            async def _none_browser_state(_arg, **_kwargs):
                return None

            agent._flow_agent = _FakeFlowAgent()
            agent._on_step_start = _noop
            agent._on_step_end = _noop
            agent._safe_browser_state = _none_browser_state

            request = StepExecutionRequest(
                run_id="run-3",
                plan_id="plan-3",
                step_id="step-0",
                step_text="Complete signup",
                plan_revision=0,
                persona_state=PersonaStateSnapshot(
                    run_id="run-3",
                    version=0,
                    metric_name="frustration",
                    metric_value=0.0,
                    emotional_state="calm",
                    unresolved_issue_count=0,
                    compressed_progress="start",
                ),
                task_state=TaskStateSnapshot(
                    run_id="run-3",
                    version=0,
                    current_goal="Complete signup",
                    step_cursor="step-0",
                    current_url="https://example.com",
                    observation_hash="obs:0",
                    completed_subgoals=(),
                    blocked_reason=None,
                ),
                max_actions_per_step=4,
                step_timeout_sec=5,
            )

            result = asyncio.run(agent._execute_flow_step(request))
            self.assertEqual("continue", result.run_status)
            self.assertEqual("in_progress", result.plan_step_status)
            self.assertEqual("ok", result.tool_results[0].status)
            self.assertEqual(1, agent._flow_agent.step_calls)

    def test_on_step_error_records_step_number_at_least_one(self):
        import backend.utils.agent_runner as agent_runner_module

        with patch.object(agent_runner_module, "get_settings", lambda: _SettingsStub()):
            agent = PersonaAgent(
                persona=_persona(),
                site_url="https://example.com",
                llm=object(),
                websocket_callback=None,
                browser_session=None,
            )
            agent.step_count = 0

            fake_runtime_agent = SimpleNamespace(pause=lambda: None)
            asyncio.run(agent._on_step_error(fake_runtime_agent, RuntimeError("boom")))

            self.assertEqual(1, len(agent.thought_history))
            self.assertEqual(1, agent.thought_history[0].step_number)


if __name__ == "__main__":
    unittest.main()
