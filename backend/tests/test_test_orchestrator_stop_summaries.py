import asyncio
import logging
from types import SimpleNamespace
import unittest

from backend.utils.test_orchestrator import TestOrchestrator


class _ThoughtEntry:
    def __init__(self, thought: str, is_summary: bool = False):
        self.thought = thought
        self.is_summary = is_summary
        self.evaluation = "ok"
        self.memory = ""
        self.action = ""
        self.step_number = 1
        self.current_url = "http://localhost:5000/signin"

    def model_dump(self):
        return {
            "thought": self.thought,
            "is_summary": self.is_summary,
            "step_number": self.step_number,
            "current_url": self.current_url,
        }


class _FakeAgentInstance:
    def __init__(self):
        self.persona = SimpleNamespace(name="Margaret")
        self.site_url = "http://localhost:5000/signin"
        self.target_id = "signin"
        self.target_name = "Signin"
        self.should_quit = False
        self.step_count = 3
        self.current_metric_value = 5
        self.issues_detected = ["Small text"]
        self.thought_history = [_ThoughtEntry("Reached sign up page", is_summary=False)]
        self.action_history = [{"step": 1, "action": "click Sign Up"}]

    async def _broadcast_summary(self, **_kwargs):
        self.thought_history.append(_ThoughtEntry("Summary", is_summary=True))

    def _extract_reproduction_steps(self):
        return ["Click Sign Up"]


class StopSummaryTests(unittest.TestCase):
    def test_generate_stop_summaries_preserves_target_identity(self):
        orchestrator = object.__new__(TestOrchestrator)
        orchestrator.logger = logging.getLogger(__name__)
        orchestrator.active_tests = {"test-1": {"agent_instances": [_FakeAgentInstance()]}}

        captured: dict = {}

        async def fake_generate_llm_stop_summary(_agent):
            return "Partial summary"

        async def fake_finalize(test_id, partial_results, stopped=False):
            captured["test_id"] = test_id
            captured["partial_results"] = partial_results
            captured["stopped"] = stopped

        async def fake_broadcast(_payload):
            captured["broadcast_called"] = True

        orchestrator._generate_llm_stop_summary = fake_generate_llm_stop_summary
        orchestrator._finalize_test = fake_finalize
        orchestrator.connection_manager = SimpleNamespace(broadcast=fake_broadcast)

        asyncio.run(orchestrator._generate_stop_summaries("test-1"))

        self.assertEqual("test-1", captured["test_id"])
        self.assertTrue(captured["stopped"])
        self.assertEqual(1, len(captured["partial_results"]))
        self.assertEqual("signin", captured["partial_results"][0]["target_id"])
        self.assertEqual("Signin", captured["partial_results"][0]["target_name"])
