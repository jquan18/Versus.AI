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
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional
from browser_use import Browser
from openai import AsyncOpenAI

# Directory for temporary video recordings
TEMP_RECORDINGS_DIR = Path(__file__).parent.parent / "recordings" / "temp"
TEMP_RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)

from backend.config import get_settings
from backend.models import TestConfig, TestResult, TestStatus, Persona
from backend.utils.agent_runner import PersonaAgent
from backend.utils.llm_factory import LLMFactory
from backend.utils.network_profiles import get_network_profile, NetworkProfile
from backend.utils.device_profiles import get_device_profile
from backend.utils.root_cause_analyzer import RootCauseAnalyzer
from backend.utils.connection_manager import ConnectionManager
from backend.utils.evaluation import EvaluationEngine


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
        self.evaluation_engine = EvaluationEngine()

        # LLM client for generating summaries (same as root_cause_analyzer)
        settings = get_settings()
        api_key = settings.get_maynor_api_key()
        self._summary_llm = AsyncOpenAI(
            api_key=api_key,
            base_url=settings.MAYNOR_BASE_URL + "/v1"
        ) if api_key else None
        self._summary_model = settings.ROOT_CAUSE_ANALYSIS_MODEL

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

            # Initialize agent instances list for graceful stop
            async with self._test_lock:
                if test_id in self.active_tests:
                    self.active_tests[test_id]["agent_instances"] = []

            # Get device emulation profile (Mobile or Desktop)
            device_profile = get_device_profile(test_config.device_profile)

            # Phase 3: Shared reflection semaphore (limits concurrent LLM reflections)
            reflection_semaphore = asyncio.Semaphore(2)

            # Create tasks for parallel execution
            # Each agent gets its own Browser instance to avoid tab focus conflicts
            tasks = []
            for persona in personas:
                # Create 2 tasks per persona (Deriv + Competitor)
                for site_url in [test_config.deriv_url, test_config.competitor_url]:
                    # Extract locale for multi-language testing
                    locale = getattr(test_config, 'locale', 'en-US')
                    lang_code = locale.split('-')[0]  # e.g., 'en' from 'en-US'

                    # Stealth browser config for anti-bot evasion
                    agent_browser = Browser(
                        headless=settings.HEADLESS,
                        disable_security=False,       # Keep security on (disabling raises flags)
                        deterministic_rendering=False, # DO NOT enable (increases bot detection)
                        enable_default_extensions=True, # Loads uBlock Origin, ClearURLs, etc.
                        wait_between_actions=0.5,      # Slower = more human-like (default 0.1)
                        minimum_wait_page_load_time=1.0,   # Allow more time for throttled pages
                        wait_for_network_idle_page_load_time=3.0,  # 4G throttling needs longer idle wait
                        highlight_elements=False,      # Don't highlight (looks robotic)
                        args=[
                            '--disable-blink-features=AutomationControlled',
                            f'--accept-lang={locale},{lang_code}',
                        ],
                        **device_profile,  # viewport, user_agent, device_scale_factor
                    )
                    browsers.append(agent_browser)
                    task = self._run_agent(
                        test_id=test_id,
                        persona=persona,
                        site_url=str(site_url),  # Convert HttpUrl to str
                        network_profile=network_profile,
                        browser_session=agent_browser,
                        ai_instruction=test_config.ai_instruction,
                        viewport=device_profile.get("viewport"),
                        reflection_semaphore=reflection_semaphore,
                        locale=locale,
                    )
                    tasks.append(task)

            # Run agents — use batched mode if >6 agents, otherwise parallel
            self.logger.info(f"Test {test_id}: Starting {len(tasks)} agents")
            if len(tasks) > 6:
                agent_results = await self._run_batched(test_id, tasks, batch_size=6)
            else:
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
            # Test was cancelled via stop_test() — generate summaries from collected data
            self.logger.info(f"Test {test_id} cancelled — generating summaries from collected data")
            async with self._test_lock:
                if test_id in self.active_tests:
                    self.active_tests[test_id]["status"] = TestStatus.STOPPED
                    self.active_tests[test_id]["stopped_at"] = datetime.utcnow()

            # Collect partial results from stored agent instances
            await self._generate_stop_summaries(test_id)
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

    async def _run_batched(
        self,
        test_id: str,
        all_tasks: list,
        batch_size: int = 6,
    ) -> list:
        """Run agent tasks in batches to stay within memory limits.

        Args:
            test_id: Test identifier for progress broadcasting
            all_tasks: Full list of coroutines to run
            batch_size: Max concurrent agents (default 6 = ~4GB RAM)

        Returns:
            Aggregated results from all batches
        """
        all_results = []
        total_batches = (len(all_tasks) + batch_size - 1) // batch_size

        for i in range(0, len(all_tasks), batch_size):
            batch = all_tasks[i:i + batch_size]
            batch_num = i // batch_size + 1

            self.logger.info(
                f"Test {test_id}: Running batch {batch_num}/{total_batches} "
                f"({len(batch)} agents, {i+1}-{i+len(batch)} of {len(all_tasks)})"
            )

            # Broadcast batch progress
            await self.connection_manager.broadcast({
                "type": "batch_progress",
                "test_id": test_id,
                "current_batch": batch_num,
                "total_batches": total_batches,
                "agents_in_batch": len(batch),
            })

            batch_results = await asyncio.gather(
                *batch,
                return_exceptions=True,
            )
            all_results.extend(batch_results)

        return all_results

    async def _run_agent(
        self,
        test_id: str,
        persona: Persona,
        site_url: str,
        network_profile: NetworkProfile,
        browser_session: Browser,
        ai_instruction: str = None,
        viewport: dict = None,
        reflection_semaphore: asyncio.Semaphore = None,
        locale: str = "en-US",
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
            test_id=test_id,        # Pass test ID for organizing recordings
            viewport=viewport,
            reflection_semaphore=reflection_semaphore,
            locale=locale,
        )

        # Store agent instance for graceful stop summary generation
        async with self._test_lock:
            if test_id in self.active_tests:
                self.active_tests[test_id].setdefault("agent_instances", []).append(agent)

        result = await agent.run()
        self.logger.info(f"Test {test_id}: Agent {persona.name} finished on {site_url} (completed={result.get('completed')})")

        return result

    async def _generate_stop_summaries(self, test_id: str):
        """
        Generate summaries from partial data when a test is stopped early.
        Uses LLM to create meaningful summaries from thought/action history.
        Broadcasts per-agent summaries via WebSocket, then runs finalization.

        Args:
            test_id: Test identifier
        """
        agent_instances: List[PersonaAgent] = self.active_tests.get(test_id, {}).get("agent_instances", [])
        partial_results = []

        for agent_inst in agent_instances:
            try:
                # Check if this agent already has a summary (completed before stop)
                already_summarized = (
                    agent_inst.thought_history
                    and agent_inst.thought_history[-1].is_summary
                )

                if not already_summarized:
                    # Generate a proper LLM summary from collected observations
                    summary_text = await self._generate_llm_stop_summary(agent_inst)

                    # Broadcast summary for this agent via WebSocket
                    await agent_inst._broadcast_summary(
                        final_result=summary_text,
                        completed=False,
                        quit_reason="Test stopped by user",
                        error=None
                    )

                # Build partial result dict
                partial_results.append({
                    "persona": agent_inst.persona.name,
                    "site": agent_inst.site_url,
                    "completed": already_summarized and not agent_inst.should_quit,
                    "quit_reason": "Test stopped by user" if not already_summarized else (
                        "Exceeded quit threshold" if agent_inst.should_quit else None
                    ),
                    "steps_taken": agent_inst.step_count,
                    "final_metric_value": agent_inst.current_metric_value,
                    "issues_detected": agent_inst.issues_detected,
                    "final_result": agent_inst.thought_history[-1].thought if agent_inst.thought_history else "No data collected",
                    "thought_history": [e.model_dump() for e in agent_inst.thought_history],
                    "reproduction_steps": agent_inst._extract_reproduction_steps(),
                    "action_history": agent_inst.action_history,
                    "video_path": None
                })

            except Exception as e:
                self.logger.error(
                    f"Test {test_id}: Failed to generate stop summary for "
                    f"{agent_inst.persona.name} on {agent_inst.site_url}: {e}",
                    exc_info=True
                )

        # Run finalization with partial results (root cause analysis, completion rates)
        if partial_results:
            self.logger.info(f"Test {test_id}: Finalizing with {len(partial_results)} partial results")
            await self._finalize_test(test_id, partial_results, stopped=True)
        else:
            # No results at all — still broadcast test_complete so frontend knows
            self.logger.info(f"Test {test_id}: No agent data to summarize")
            await self.connection_manager.broadcast({
                "type": "test_complete",
                "test_id": test_id,
                "stopped": True,
                "deriv_completion_rate": 0.0,
                "competitor_completion_rate": 0.0,
                "root_causes": [],
                "agent_results": [],
            })

    async def _generate_llm_stop_summary(self, agent_inst: 'PersonaAgent') -> str:
        """
        Use LLM to generate a meaningful summary from an agent's partial observations.

        Falls back to a basic description if the LLM is unavailable or fails.

        Args:
            agent_inst: The PersonaAgent instance with partial data

        Returns:
            Summary text describing what was observed
        """
        steps = agent_inst.step_count
        issues = agent_inst.issues_detected

        # If agent never ran, no data to summarize
        if steps == 0:
            return "Test stopped before this agent could collect any data."

        # Build context from thought history
        observations = []
        for entry in agent_inst.thought_history:
            parts = []
            if entry.evaluation:
                parts.append(f"Eval: {entry.evaluation}")
            if entry.memory:
                parts.append(f"Memory: {entry.memory}")
            if entry.thought:
                parts.append(f"Thought: {entry.thought}")
            if entry.action:
                parts.append(f"Action: {entry.action}")
            if parts:
                observations.append(f"Step {entry.step_number} ({entry.current_url}): {' | '.join(parts)}")

        # Build context from action history
        actions_summary = []
        for action_entry in agent_inst.action_history:
            actions_summary.append(
                f"Step {action_entry.get('step', '?')}: {action_entry.get('action', 'unknown')} on {action_entry.get('url', '')}"
            )

        issues_text = "; ".join(issues) if issues else "None detected"

        # If no LLM client, fall back to a structured summary from raw data
        if not self._summary_llm:
            return self._build_fallback_stop_summary(agent_inst, observations)

        # Build LLM prompt
        prompt = f"""You are summarizing a UX testing session that was stopped early by the user.

AGENT: {agent_inst.persona.name} (age {agent_inst.persona.age})
SITE: {agent_inst.site_url}
STEPS COMPLETED: {steps}
ISSUES DETECTED: {len(issues)} — {issues_text}

AGENT OBSERVATIONS:
{chr(10).join(observations) if observations else "No observations recorded."}

ACTIONS TAKEN:
{chr(10).join(actions_summary) if actions_summary else "No actions recorded."}

Write a concise summary (2-4 sentences) of what this agent observed and accomplished before the test was stopped. Focus on:
1. What pages/elements were evaluated
2. Key findings or observations about the UX
3. Any issues or blockers encountered

Do NOT mention that the test was stopped early. Just summarize the findings as-is.
Respond with ONLY the summary text, no formatting or labels."""

        try:
            response = await self._summary_llm.chat.completions.create(
                model=self._summary_model,
                messages=[
                    {"role": "system", "content": "You are a UX test results summarizer. Write concise, actionable summaries."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                max_tokens=256
            )
            summary = response.choices[0].message.content.strip()
            if summary:
                return summary
        except Exception as e:
            self.logger.warning(f"LLM summary generation failed, using fallback: {e}")

        return self._build_fallback_stop_summary(agent_inst, observations)

    def _build_fallback_stop_summary(self, agent_inst: 'PersonaAgent', observations: List[str]) -> str:
        """
        Build a structured fallback summary when LLM is unavailable.

        Args:
            agent_inst: The PersonaAgent instance
            observations: Pre-formatted observation strings

        Returns:
            Descriptive summary text
        """
        parts = []

        # Last known evaluation or memory from thought history
        for entry in reversed(agent_inst.thought_history):
            if entry.evaluation and entry.evaluation != "Processing...":
                parts.append(entry.evaluation)
                break

        for entry in reversed(agent_inst.thought_history):
            if entry.memory:
                parts.append(entry.memory)
                break

        if agent_inst.issues_detected:
            parts.append(f"Issues found: {'; '.join(agent_inst.issues_detected)}")

        if parts:
            return f"Partial evaluation of {agent_inst.site_url} ({agent_inst.step_count} steps completed). {' '.join(parts)}"

        return f"Partial evaluation of {agent_inst.site_url} — completed {agent_inst.step_count} step(s) before test was stopped."

    async def _finalize_test(self, test_id: str, agent_results: List[Dict[str, Any]], stopped: bool = False):
        """
        Finalize test execution with aggregation and root cause analysis.

        Args:
            test_id: Test identifier
            agent_results: List of agent execution results
            stopped: Whether the test was stopped early by user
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

        # Update test record — preserve STOPPED status if test was stopped early
        if not stopped:
            test_record["status"] = TestStatus.COMPLETED
        test_record["completed_at"] = datetime.utcnow()
        test_record["agent_results"] = valid_results
        test_record["deriv_completion_rate"] = deriv_completion_rate
        test_record["competitor_completion_rate"] = competitor_completion_rate
        test_record["root_causes"] = root_causes

        # SOTA 4.4: Run structured evaluation
        try:
            eval_metrics = await self.evaluation_engine.evaluate(test_id, valid_results, test_config)
            test_record["evaluation"] = asdict(eval_metrics)
        except Exception as e:
            self.logger.error(f"Evaluation failed: {e}", exc_info=True)
            test_record["evaluation"] = None

        # Broadcast final results
        await self.connection_manager.broadcast({
            "type": "test_complete",
            "test_id": test_id,
            "stopped": stopped,
            "deriv_completion_rate": deriv_completion_rate,
            "competitor_completion_rate": competitor_completion_rate,
            "root_causes": [rc.model_dump() for rc in root_causes],
            "agent_results": [
                {
                    "persona": r.get("persona"),
                    "site": r.get("site"),
                    "completed": r.get("completed", False),
                    "quit_reason": r.get("quit_reason"),
                    "steps_taken": r.get("steps_taken", 0),
                    "final_metric_value": r.get("final_metric_value", 0),
                    "issues_detected": r.get("issues_detected", []),
                }
                for r in valid_results
            ],
            "evaluation": test_record.get("evaluation"),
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

        # Don't expose internal objects in API response
        status_dict = test_record.copy()
        status_dict.pop("task_handle", None)
        status_dict.pop("agent_instances", None)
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
