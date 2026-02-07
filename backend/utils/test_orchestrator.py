"""
Test Orchestrator - Manages parallel execution of 6 agents (3 personas × 2 sites).

Coordinates:
- Shared browser instance with isolated contexts
- Network profile configuration
- Real-time WebSocket streaming
- Result aggregation and root cause analysis
"""
import asyncio
import uuid
from datetime import datetime
from typing import List, Dict, Any, Optional

from backend.models import TestConfig, TestResult, TestStatus, Persona
from backend.utils.agent_runner import PersonaAgent
from backend.utils.llm_factory import LLMFactory
from backend.utils.network_profiles import get_network_profile, NetworkProfile
from backend.utils.root_cause_analyzer import RootCauseAnalyzer
from backend.utils.connection_manager import ConnectionManager


class TestOrchestrator:
    """
    Orchestrates parallel execution of persona agents across multiple sites.

    Architecture:
    - 1 Chromium browser process
    - 6 isolated browser contexts (3 personas × 2 sites)
    - 1 WebSocket connection manager for streaming
    """

    def __init__(self, connection_manager: ConnectionManager):
        """
        Initialize test orchestrator.

        Args:
            connection_manager: WebSocket connection manager for streaming
        """
        self.connection_manager = connection_manager
        self.llm_factory = LLMFactory()
        self.root_cause_analyzer = RootCauseAnalyzer()

        # Active test tracking
        self.active_tests: Dict[str, Dict[str, Any]] = {}

    async def start_test(
        self,
        test_config: TestConfig,
        personas: List[Persona]
    ) -> str:
        """
        Start a competitive test run with multiple personas.

        Args:
            test_config: Test configuration (URLs, network profile, persona IDs)
            personas: List of enabled persona objects

        Returns:
            test_id: Unique test identifier for tracking
        """
        test_id = str(uuid.uuid4())

        # Initialize test record
        test_record = {
            "test_id": test_id,
            "status": TestStatus.RUNNING,
            "started_at": datetime.utcnow(),
            "config": test_config,
            "personas": personas,
            "agent_results": []
        }
        self.active_tests[test_id] = test_record

        # Start test execution in background
        asyncio.create_task(self._run_test(test_id, test_config, personas))

        return test_id

    async def _run_test(
        self,
        test_id: str,
        test_config: TestConfig,
        personas: List[Persona]
    ):
        """
        Execute test run with parallel agents.

        Args:
            test_id: Test identifier
            test_config: Test configuration
            personas: List of personas to run
        """
        try:
            # Get network profile config (for potential future use)
            network_config = get_network_profile(
                NetworkProfile(test_config.network_profile)
            )

            # Create tasks for parallel execution
            tasks = []

            for persona in personas:
                # Create 2 tasks per persona (Deriv + Competitor)
                for site_url in [test_config.deriv_url, test_config.competitor_url]:
                    task = self._run_agent(
                        test_id=test_id,
                        persona=persona,
                        site_url=site_url,
                        network_config=network_config
                    )
                    tasks.append(task)

            # Run all 6 agents in parallel
            agent_results = await asyncio.gather(*tasks, return_exceptions=True)

            # Aggregate results
            await self._finalize_test(test_id, agent_results)

        except Exception as e:
            print(f"Test {test_id} failed: {e}")
            self.active_tests[test_id]["status"] = TestStatus.FAILED
            self.active_tests[test_id]["error"] = str(e)

    async def _run_agent(
        self,
        test_id: str,
        persona: Persona,
        site_url: str,
        network_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Run a single persona agent on a specific site.

        Args:
            test_id: Test identifier
            persona: Persona configuration
            site_url: Target site URL
            network_config: Network throttling configuration

        Returns:
            Agent execution result
        """
        # Create LLM instance for this agent
        llm = self.llm_factory.create_llm(
            persona.llm_config if persona.llm_config else None
        )

        # Create websocket callback
        async def ws_callback(update: Dict[str, Any]):
            await self.connection_manager.broadcast(update)

        # Create and run persona agent
        # browser-use will manage its own browser instance
        agent = PersonaAgent(
            persona=persona,
            site_url=site_url,
            llm=llm,
            websocket_callback=ws_callback
        )

        result = await agent.run()

        return result

    async def _finalize_test(self, test_id: str, agent_results: List[Dict[str, Any]]):
        """
        Finalize test execution with aggregation and root cause analysis.

        Args:
            test_id: Test identifier
            agent_results: List of agent execution results
        """
        test_record = self.active_tests[test_id]

        # Filter out exceptions
        valid_results = [r for r in agent_results if isinstance(r, dict)]

        # Calculate completion rates
        deriv_url = test_record["config"].deriv_url
        competitor_url = test_record["config"].competitor_url

        deriv_results = [r for r in valid_results if deriv_url in r["site"]]
        competitor_results = [r for r in valid_results if competitor_url in r["site"]]

        deriv_completion_rate = sum(1 for r in deriv_results if r.get("completed", False)) / len(deriv_results) if deriv_results else 0.0
        competitor_completion_rate = sum(1 for r in competitor_results if r.get("completed", False)) / len(competitor_results) if competitor_results else 0.0

        # Aggregate all issues
        all_issues = []
        for result in valid_results:
            for issue in result.get("issues_detected", []):
                all_issues.append({
                    "persona": result["persona"],
                    "site": result["site"],
                    "issue": issue
                })

        # Run root cause analysis
        root_causes = await self.root_cause_analyzer.analyze_issues(all_issues)

        # Update test record
        test_record["status"] = TestStatus.COMPLETED
        test_record["completed_at"] = datetime.utcnow()
        test_record["agent_results"] = valid_results
        test_record["deriv_completion_rate"] = deriv_completion_rate
        test_record["competitor_completion_rate"] = competitor_completion_rate
        test_record["root_causes"] = root_causes

        # Broadcast final results
        await self.connection_manager.broadcast({
            "type": "test_complete",
            "test_id": test_id,
            "deriv_completion_rate": deriv_completion_rate,
            "competitor_completion_rate": competitor_completion_rate,
            "root_causes": root_causes
        })

    def get_test_status(self, test_id: str) -> Optional[Dict[str, Any]]:
        """
        Get current test status.

        Args:
            test_id: Test identifier

        Returns:
            Test status dict or None if not found
        """
        return self.active_tests.get(test_id)

    def stop_test(self, test_id: str) -> bool:
        """
        Stop a running test.

        Args:
            test_id: Test identifier

        Returns:
            True if test was stopped, False if not found or already complete
        """
        if test_id in self.active_tests:
            test_record = self.active_tests[test_id]
            if test_record["status"] == TestStatus.RUNNING:
                test_record["status"] = TestStatus.STOPPED
                return True
        return False
