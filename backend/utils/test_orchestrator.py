"""
Test Orchestrator - Manages parallel execution of 6 agents (3 personas × 2 sites).

Coordinates:
- Shared browser instance with isolated contexts
- Network profile configuration
- Real-time WebSocket streaming
- Result aggregation and root cause analysis
- Screen recording for bug reproduction
"""
import asyncio
import logging
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional
from browser_use import Browser

# Directory for temporary video recordings
TEMP_RECORDINGS_DIR = Path(__file__).parent.parent / "recordings" / "temp"
TEMP_RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)

from backend.config import get_settings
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
    - 1 Chromium browser process per agent (isolated)
    - Each persona × site combination gets its own browser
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

        # Synchronization lock to prevent race conditions
        self._test_lock = asyncio.Lock()

        # Logger
        self.logger = logging.getLogger(__name__)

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

        # Initialize test record with lock to prevent race conditions
        async with self._test_lock:
            test_record = {
                "test_id": test_id,
                "status": TestStatus.RUNNING,
                "started_at": datetime.utcnow(),
                "config": test_config,
                "personas": personas,
                "agent_results": [],
                "task_handle": None  # Will store asyncio.Task for cancellation
            }
            self.active_tests[test_id] = test_record

        # Start test execution in background and store task handle
        task = asyncio.create_task(self._run_test(test_id, test_config, personas))

        # Store task handle for cancellation support
        async with self._test_lock:
            if test_id in self.active_tests:
                self.active_tests[test_id]["task_handle"] = task

        self.logger.info(f"Test {test_id} started")
        return test_id

    async def _run_test(
        self,
        test_id: str,
        test_config: TestConfig,
        personas: List[Persona]
    ):
        """
        Execute test run with parallel agents, each with its own browser.

        Args:
            test_id: Test identifier
            test_config: Test configuration
            personas: List of personas to run
        """
        browsers: List[Browser] = []
        try:
            self.logger.info(f"Test {test_id}: Creating browsers for agents")

            settings = get_settings()

            # Get network profile
            network_profile = NetworkProfile(test_config.network_profile)

            # Create tasks for parallel execution
            # Each agent gets its own Browser instance to avoid tab focus conflicts
            tasks = []
            for persona in personas:
                # Create 2 tasks per persona (Deriv + Competitor)
                for site_url in [test_config.deriv_url, test_config.competitor_url]:
                    # Stealth browser config for anti-bot evasion
                    agent_browser = Browser(
                        headless=settings.HEADLESS,
                        disable_security=False,       # Keep security on (disabling raises flags)
                        deterministic_rendering=False, # DO NOT enable (increases bot detection)
                        enable_default_extensions=True, # Loads uBlock Origin, ClearURLs, etc.
                        wait_between_actions=0.5,      # Slower = more human-like (default 0.1)
                        minimum_wait_page_load_time=0.5,
                        wait_for_network_idle_page_load_time=1.0,
                        highlight_elements=False,      # Don't highlight (looks robotic)
                        args=[
                            '--disable-blink-features=AutomationControlled',
                        ],
                    )
                    browsers.append(agent_browser)
                    task = self._run_agent(
                        test_id=test_id,
                        persona=persona,
                        site_url=str(site_url),  # Convert HttpUrl to str
                        network_profile=network_profile,
                        browser_session=agent_browser,
                        ai_instruction=test_config.ai_instruction
                    )
                    tasks.append(task)

            # Run all agents in parallel (each with its own browser)
            self.logger.info(f"Test {test_id}: Starting {len(tasks)} parallel agents")
            agent_results = await asyncio.gather(*tasks, return_exceptions=True)

            # Log any agent-level exceptions
            for i, result in enumerate(agent_results):
                if isinstance(result, Exception):
                    self.logger.error(
                        f"Test {test_id}: Agent {i} failed with {type(result).__name__}: {result}",
                        exc_info=result
                    )

            # Aggregate results
            await self._finalize_test(test_id, agent_results)

        except asyncio.CancelledError:
            # Test was cancelled via stop_test()
            self.logger.info(f"Test {test_id} cancelled")
            async with self._test_lock:
                if test_id in self.active_tests:
                    self.active_tests[test_id]["status"] = TestStatus.STOPPED
                    self.active_tests[test_id]["stopped_at"] = datetime.utcnow()
            raise  # Re-raise to properly cancel the task
        except Exception as e:
            self.logger.error(f"Test {test_id} failed: {e}", exc_info=True)
            async with self._test_lock:
                if test_id in self.active_tests:
                    self.active_tests[test_id]["status"] = TestStatus.FAILED
                    self.active_tests[test_id]["error"] = str(e)
        finally:
            # Clean up all agent browsers
            for i, b in enumerate(browsers):
                try:
                    await b.kill()
                except Exception as e:
                    self.logger.error(f"Test {test_id}: Browser {i} cleanup error: {e}", exc_info=True)
            if browsers:
                self.logger.info(f"Test {test_id}: Closed {len(browsers)} browsers")

    async def _run_agent(
        self,
        test_id: str,
        persona: Persona,
        site_url: str,
        network_profile: NetworkProfile,
        browser_session: Browser,
        ai_instruction: str = None
    ) -> Dict[str, Any]:
        """
        Run a single persona agent on a specific site with its own browser.

        Args:
            test_id: Test identifier
            persona: Persona configuration
            site_url: Target site URL
            network_profile: Network throttling profile
            browser_session: Dedicated Browser instance for this agent
            ai_instruction: Custom AI instruction override

        Returns:
            Agent execution result
        """
        # Create LLM instance for this agent
        try:
            llm = self.llm_factory.create_llm(
                persona.llm_config if persona.llm_config else None
            )
        except Exception as e:
            self.logger.error(f"Test {test_id}: LLM creation failed for {persona.name}: {e}", exc_info=True)
            raise

        self.logger.info(f"Test {test_id}: Agent {persona.name} starting on {site_url}")

        # Create websocket callback
        async def ws_callback(update: Dict[str, Any]):
            await self.connection_manager.broadcast(update)

        # Create and run persona agent with shared browser
        agent = PersonaAgent(
            persona=persona,
            site_url=site_url,
            llm=llm,
            websocket_callback=ws_callback,
            browser_session=browser_session,
            network_profile=network_profile,
            ai_instruction=ai_instruction,
            enable_recording=True,  # Enable screen recording for bug reproduction
            test_id=test_id         # Pass test ID for organizing recordings
        )

        result = await agent.run()
        self.logger.info(f"Test {test_id}: Agent {persona.name} finished on {site_url} (completed={result.get('completed')})")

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
        test_config = test_record["config"]
        urls = [str(test_config.deriv_url), str(test_config.competitor_url)]

        # Group results by site URL
        results_by_site = {}
        for url in urls:
            results_by_site[url] = [r for r in valid_results if url in str(r.get("site", ""))]

        deriv_results = results_by_site.get(str(test_config.deriv_url), [])
        competitor_results = results_by_site.get(str(test_config.competitor_url), [])

        deriv_completion_rate = sum(1 for r in deriv_results if r.get("completed", False)) / len(deriv_results) if deriv_results else 0.0
        competitor_completion_rate = sum(1 for r in competitor_results if r.get("completed", False)) / len(competitor_results) if competitor_results else 0.0

        # Aggregate all issues with reproduction steps and video paths
        all_issues = []
        for result in valid_results:
            for issue in result.get("issues_detected", []):
                all_issues.append({
                    "persona": result["persona"],
                    "site": result["site"],
                    "issue": issue,
                    # NEW: Include actual browser actions for reproduction
                    "reproduction_steps": result.get("reproduction_steps", []),
                    # NEW: Include video path for debugging
                    "video_path": result.get("video_path")
                })

        # Run root cause analysis with test_id for storage
        root_causes = await self.root_cause_analyzer.analyze_issues(all_issues, test_id=test_id)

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
        test_record = self.active_tests.get(test_id)
        if not test_record:
            return None

        # Don't expose task_handle in API response
        status_dict = test_record.copy()
        status_dict.pop("task_handle", None)
        return status_dict

    async def stop_test(self, test_id: str) -> bool:
        """
        Stop a running test by cancelling its task.

        Args:
            test_id: Test identifier

        Returns:
            True if test was stopped, False if not found or already complete
        """
        async with self._test_lock:
            if test_id not in self.active_tests:
                self.logger.warning(f"Test {test_id} not found")
                return False

            test_record = self.active_tests[test_id]

            if test_record["status"] != TestStatus.RUNNING:
                self.logger.info(f"Test {test_id} not running (status: {test_record['status']})")
                return False

            task_handle = test_record.get("task_handle")
            if task_handle and not task_handle.done():
                self.logger.info(f"Cancelling test {test_id}")
                task_handle.cancel()
                test_record["status"] = TestStatus.STOPPED
                test_record["stopped_at"] = datetime.utcnow()
                return True
            else:
                self.logger.warning(f"Test {test_id} task unavailable or already done")
                return False
