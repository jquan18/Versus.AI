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
import tempfile
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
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
from backend.utils.test_run_repository import TestRunRepository
from backend.utils.flow.persistence import FlowPersistenceRepository
from backend.utils.captcha.extension_loader import get_extension_chrome_args, cleanup_extension
from backend.utils.chrome_launcher import (
    find_free_port, launch_chrome_and_wait, kill_chrome, cleanup_temp_profile,
    prepare_profile_with_cookies,
)


def _strip_trailing_slash(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    return url[:-1] if url.endswith("/") else url


def _get_site_urls_for_run(test_config: TestConfig) -> list[str]:
    """Return the site URLs that should be tested for this run.

    If competitor_url is missing/blank or equals deriv_url (self-compare), only
    return deriv_url to avoid launching duplicate agents.
    """
    deriv_url = str(test_config.deriv_url)
    competitor_url = str(getattr(test_config, "competitor_url", "") or "")

    urls = [deriv_url]
    if competitor_url and _strip_trailing_slash(competitor_url) != _strip_trailing_slash(deriv_url):
        urls.append(competitor_url)
    return urls


class TestOrchestrator:
    """
    Orchestrates parallel execution of persona agents across multiple sites.

    Architecture:
    - 1 Chromium browser process per agent (isolated)
    - Each persona × site combination gets its own browser
    - 1 WebSocket connection manager for streaming
    """

    def __init__(self, connection_manager: ConnectionManager, notifier=None):
        """
        Initialize test orchestrator.

        Args:
            connection_manager: WebSocket connection manager for streaming
            notifier: Optional TelegramNotifier for team-routed alerts
        """
        self.connection_manager = connection_manager
        self.notifier = notifier
        self.llm_factory = LLMFactory()
        self.root_cause_analyzer = RootCauseAnalyzer()
        self.evaluation_engine = EvaluationEngine()
        self.test_run_repository = TestRunRepository()
        self.flow_persistence = FlowPersistenceRepository()

        # LLM client for generating summaries (same as root_cause_analyzer)
        settings = get_settings()
        self._summary_llm = self.llm_factory.get_primary_async_client()
        self._summary_model = settings.ROOT_CAUSE_ANALYSIS_MODEL

        # Active test tracking
        self.active_tests: Dict[str, Dict[str, Any]] = {}

        # Synchronization lock to prevent race conditions
        self._test_lock = asyncio.Lock()

        # Logger
        self.logger = logging.getLogger(__name__)

        # CAPTCHA solver (set from main.py lifespan)
        self.captcha_solver = None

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
                "started_at": datetime.now(timezone.utc),
                "config": test_config,
                "personas": personas,
                "agent_results": [],
                "task_handle": None  # Will store asyncio.Task for cancellation
            }
            self.active_tests[test_id] = test_record

        # Persist test run to Supabase
        try:
            config_dict = test_config.model_dump()
            config_dict["deriv_url"] = str(test_config.deriv_url)
            config_dict["competitor_url"] = str(test_config.competitor_url)
            await self.test_run_repository.create_test_run(
                test_id, config_dict, user_id=test_config.user_id
            )
        except Exception as e:
            self.logger.warning(f"Failed to persist test run {test_id}: {e}")

        # Send "test started" notification (fire-and-forget)
        if self.notifier:
            asyncio.create_task(self.notifier.send_test_started(
                test_id=test_id,
                persona_names=[p.name for p in personas],
                urls=_get_site_urls_for_run(test_config),
                network_profile=test_config.network_profile,
                device_profile=getattr(test_config, 'device_profile', 'Mobile') or 'Mobile',
                source="dashboard",
            ))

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
        chrome_procs: List[Tuple[Any, str]] = []  # (Popen, temp_profile_dir)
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

            # Phase 3: Separate semaphores for reflection and vision
            # Reflection: limits concurrent LLM reflection calls across agents
            reflection_semaphore = asyncio.Semaphore(2)
            # Vision: allows up to 3 concurrent vision API calls (3 of 6 agents on even steps)
            vision_semaphore = asyncio.Semaphore(3)

            # Create tasks for parallel execution
            # Each agent gets its own real Chrome process to bypass Cloudflare fingerprinting
            tasks = []

            # Build extra Chrome args (e.g. CapSolver extension)
            extra_chrome_args = []
            if settings.CAPSOLVER_EXTENSION_ENABLED and settings.CAPSOLVER_API_KEY:
                self.logger.warning(
                    f"Test {test_id}: CAPSOLVER_EXTENSION_ENABLED=true but the extension "
                    f"is a non-functional stub with no solving logic. "
                    f"Set CAPSOLVER_EXTENSION_ENABLED=false in .env to avoid unnecessary Chrome args. "
                    f"CapSolver API (Layer 2) handles solving instead."
                )
                ext_args = get_extension_chrome_args(settings.CAPSOLVER_API_KEY)
                if ext_args:
                    extra_chrome_args.extend(ext_args)

            for persona in personas:
                # Create tasks per persona (Deriv + optional Competitor)
                for site_url_str in _get_site_urls_for_run(test_config):

                    # Extract locale for multi-language testing
                    locale = getattr(test_config, 'locale', 'en-US')

                    # Launch real Chrome subprocess with unique debug port and temp profile
                    # Real Chrome bypasses Cloudflare fingerprinting (unlike Playwright Chromium)
                    port = find_free_port()
                    temp_profile = tempfile.mkdtemp(prefix="versus_agent_")

                    # Copy real Chrome cookies into temp profile (Cloudflare bypass)
                    # When cookies are injected, skip custom user_agent so Chrome uses
                    # its native UA — cf_clearance is tied to the original UA string
                    cookies_injected = prepare_profile_with_cookies(temp_profile)
                    agent_ua = None if cookies_injected else device_profile.get("user_agent")

                    self.logger.info(
                        f"Test {test_id}: Launching real Chrome for {persona.name} on {site_url_str} "
                        f"(port={port}, headless={settings.HEADLESS}, cookies_injected={cookies_injected}). "
                        f"CAPTCHA defense: Extension={'ON' if settings.CAPSOLVER_EXTENSION_ENABLED else 'OFF'}, "
                        f"API=CapSolver+2Captcha fallback."
                    )

                    chrome_proc = await launch_chrome_and_wait(
                        port=port,
                        user_data_dir=temp_profile,
                        headless=settings.HEADLESS,
                        user_agent=agent_ua,
                        extra_args=extra_chrome_args if extra_chrome_args else None,
                    )
                    chrome_procs.append((chrome_proc, temp_profile))

                    # Connect browser-use to real Chrome via CDP
                    agent_browser = Browser(
                        cdp_url=f"http://127.0.0.1:{port}",
                        wait_between_actions=1.0,  # Increased from 0.5s to prevent interacting before page settles
                        minimum_wait_page_load_time=1.5,  # Increased from 0.5s to ensure minimum wait after navigation
                        wait_for_network_idle_page_load_time=7.0,  # Increased to 7.0s for 4G throttled connections + heavy sites
                        highlight_elements=False,
                        viewport=device_profile.get("viewport"),
                        device_scale_factor=device_profile.get("device_scale_factor"),
                    )

                    browsers.append(agent_browser)
                    task = self._run_agent(
                        test_id=test_id,
                        persona=persona,
                        site_url=site_url_str,
                        network_profile=network_profile,
                        browser_session=agent_browser,
                        ai_instruction=test_config.ai_instruction,
                        viewport=device_profile.get("viewport"),
                        reflection_semaphore=reflection_semaphore,
                        vision_semaphore=vision_semaphore,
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
                    self.active_tests[test_id]["stopped_at"] = datetime.now(timezone.utc)

            # Collect partial results from stored agent instances
            await self._generate_stop_summaries(test_id)
        except Exception as e:
            self.logger.error(f"Test {test_id} failed: {e}", exc_info=True)
            async with self._test_lock:
                if test_id in self.active_tests:
                    self.active_tests[test_id]["status"] = TestStatus.FAILED
                    self.active_tests[test_id]["error"] = str(e)
            # Send error alert
            if self.notifier:
                asyncio.create_task(self.notifier.send_error_alert(
                    context="Test Run",
                    error_message=str(e),
                    test_id=test_id,
                ))
        finally:
            # Clean up browser-use Browser wrappers
            for i, b in enumerate(browsers):
                try:
                    await b.kill()
                except Exception as e:
                    self.logger.error(f"Test {test_id}: Browser {i} cleanup error: {e}", exc_info=True)
            if browsers:
                self.logger.info(f"Test {test_id}: Closed {len(browsers)} browser-use sessions")

            # Kill Chrome subprocesses and remove temp profiles
            for i, (proc, temp_dir) in enumerate(chrome_procs):
                try:
                    kill_chrome(proc)
                except Exception as e:
                    self.logger.error(f"Test {test_id}: Chrome process {i} kill error: {e}")
                try:
                    cleanup_temp_profile(temp_dir)
                except Exception as e:
                    self.logger.warning(f"Test {test_id}: Temp profile cleanup error: {e}")
            if chrome_procs:
                self.logger.info(f"Test {test_id}: Killed {len(chrome_procs)} Chrome processes")

            # Clean up CapSolver extension temp files
            cleanup_extension()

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

    async def _pre_solve_captcha(self, test_id: str, site_url: str, persona_name: str) -> Optional[dict]:
        """
        Pre-solve CAPTCHA for a site before agent starts.

        Returns cookies dict if solved, None otherwise.
        """
        if not self.captcha_solver:
            return None

        settings = get_settings()
        if not settings.CAPTCHA_PRE_SOLVE:
            return None

        self.logger.info(f"Test {test_id}: Pre-solving CAPTCHA for {persona_name} on {site_url}")

        try:
            response = await self.captcha_solver.pre_solve(site_url)
            if response.success and response.solution:
                self.logger.info(
                    f"Test {test_id}: CAPTCHA pre-solved for {persona_name} "
                    f"by {response.solution.provider_used.value} "
                    f"in {response.solution.solve_time_seconds:.1f}s "
                    f"(cost: ${response.solution.cost_usd:.4f})"
                )
                return {
                    "cookies": response.solution.cookies or [],
                    "user_agent": response.solution.user_agent,
                    "token": response.solution.token,
                }
            else:
                if response.error and response.error.startswith("Skipped pre-solve:"):
                    self.logger.info(
                        f"Test {test_id}: {response.error} for {site_url}"
                    )
                else:
                    self.logger.warning(
                        f"Test {test_id}: CAPTCHA pre-solve failed for {site_url}: {response.error}"
                    )
        except Exception as e:
            self.logger.warning(f"Test {test_id}: CAPTCHA pre-solve error: {e}")

        return None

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
        vision_semaphore: asyncio.Semaphore = None,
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

        # Load Google Auth cookies for CAPTCHA bypass (if available)
        auth_cookies = None
        settings = get_settings()
        if settings.GOOGLE_AUTH_ENABLED:
            from backend.utils.google_auth import GoogleAuthManager
            auth_cookies = GoogleAuthManager.load_cookies()
            if auth_cookies:
                self.logger.info(f"Test {test_id}: Loaded {len(auth_cookies)} auth cookies for {persona.name}")

        # Fire-and-forget pre-solve: agent starts immediately, pre-solve runs in background
        # Skip CAPTCHA for localhost URLs (e.g. CI pipeline local builds)
        pre_solve_future = None
        is_localhost = "localhost" in site_url or "127.0.0.1" in site_url
        if self.captcha_solver and settings.CAPTCHA_PRE_SOLVE and not is_localhost:
            self.logger.info(f"Test {test_id}: Launching non-blocking pre-solve for {persona.name} on {site_url}")
            pre_solve_future = asyncio.ensure_future(self._pre_solve_captcha(test_id, site_url, persona.name))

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
            vision_semaphore=vision_semaphore,
            locale=locale,
            captcha_solver=self.captcha_solver,  # Pass solver for real-time solving
            pre_solve_future=pre_solve_future,   # Non-blocking: agent waits up to 5s
            auth_cookies=auth_cookies,           # Google Auth cookies for CAPTCHA bypass
            notifier=self.notifier,  # Real-time Telegram alerts
        )

        # Set CI project ID for visual regression (if CI mode)
        test_record = self.active_tests.get(test_id, {})
        config = test_record.get("config")
        if config and hasattr(config, 'ci_project_id') and config.ci_project_id:
            agent.ci_project_id = config.ci_project_id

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
            from backend.utils.openai_compat import token_limit_kwargs
            response = await self._summary_llm.chat.completions.create(
                model=self._summary_model,
                messages=[
                    {"role": "system", "content": "You are a UX test results summarizer. Write concise, actionable summaries."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                **token_limit_kwargs(self._summary_model, 256),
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
        urls = _get_site_urls_for_run(test_config)

        deriv_url_str = str(test_config.deriv_url)
        competitor_url_str = str(getattr(test_config, "competitor_url", "") or "")
        is_self_compare = (
            not competitor_url_str
            or _strip_trailing_slash(competitor_url_str) == _strip_trailing_slash(deriv_url_str)
        )

        # Group results by site URL
        results_by_site = {}
        for url in urls:
            results_by_site[url] = [r for r in valid_results if url in str(r.get("site", ""))]

        deriv_results = results_by_site.get(deriv_url_str, [])
        competitor_results = results_by_site.get(competitor_url_str, []) if competitor_url_str else []

        deriv_completion_rate = (
            sum(1 for r in deriv_results if r.get("completed", False)) / len(deriv_results)
            if deriv_results else 0.0
        )
        if is_self_compare:
            competitor_completion_rate = deriv_completion_rate
        else:
            competitor_completion_rate = (
                sum(1 for r in competitor_results if r.get("completed", False)) / len(competitor_results)
                if competitor_results else 0.0
            )

        # Compute composite UX scores (nuanced 0-100)
        personas = test_record.get("personas", [])
        deriv_composite_score = EvaluationEngine.compute_composite_score(deriv_results, personas)
        if is_self_compare:
            competitor_composite_score = deriv_composite_score
        else:
            competitor_composite_score = EvaluationEngine.compute_composite_score(competitor_results, personas)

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

        # Aggregate Sprint 1 monitoring data from all agent results
        all_network_errors = []
        merged_perf_summary = None
        merged_a11y_summary = None
        for result in valid_results:
            if result.get("network_summary") and result["network_summary"].get("has_issues"):
                all_network_errors.extend(result["network_summary"].get("errors", []))
            if result.get("performance_summary") and result["performance_summary"].get("has_data"):
                merged_perf_summary = result["performance_summary"]  # Use last non-empty
            if result.get("accessibility_summary") and result["accessibility_summary"].get("has_issues"):
                merged_a11y_summary = result["accessibility_summary"]  # Use last non-empty

        # Run root cause analysis with test_id for storage + monitoring context
        net_profile_str = test_config.network_profile if hasattr(test_config, 'network_profile') else None
        root_causes = await self.root_cause_analyzer.analyze_issues(
            all_issues, test_id=test_id, network_profile=net_profile_str,
            network_errors=all_network_errors if all_network_errors else None,
            performance_summary=merged_perf_summary,
            accessibility_summary=merged_a11y_summary,
        )

        # Auto-generate fix proposals for high-priority issues
        settings = get_settings()
        if settings.AUTO_FIX_GENERATION and root_causes:
            try:
                from backend.utils.fix_generator import FixGenerator
                fix_generator = FixGenerator()
                severity_threshold = {"P0": 0, "P1": 1, "P2": 2}
                min_sev = severity_threshold.get(settings.AUTO_FIX_MIN_SEVERITY, 1)
                high_priority = [
                    rc for rc in root_causes
                    if severity_threshold.get(rc.severity, 2) <= min_sev
                ]
                screenshots_map = self._collect_agent_screenshots(test_id)
                fix_proposals = await fix_generator.generate_fixes(
                    high_priority, test_id, screenshots_map
                )
                test_record["fix_proposals"] = [
                    fp.model_dump(mode="json") for fp in fix_proposals
                ]
                await self.connection_manager.broadcast({
                    "type": "fixes_generated",
                    "test_id": test_id,
                    "proposals_count": len(fix_proposals),
                })
                self.logger.info(
                    f"Auto-generated {len(fix_proposals)} fix proposals for test {test_id}"
                )
            except Exception as e:
                self.logger.error(f"Auto fix generation failed: {e}", exc_info=True)
                test_record["fix_proposals"] = []

        # Update test record — preserve STOPPED status if test was stopped early
        if not stopped:
            test_record["status"] = TestStatus.COMPLETED
        test_record["completed_at"] = datetime.now(timezone.utc)
        test_record["agent_results"] = valid_results
        test_record["deriv_completion_rate"] = deriv_completion_rate
        test_record["competitor_completion_rate"] = competitor_completion_rate
        test_record["deriv_composite_score"] = deriv_composite_score
        test_record["competitor_composite_score"] = competitor_composite_score
        test_record["root_causes"] = root_causes

        # SOTA 4.4: Run structured evaluation
        try:
            eval_metrics = await self.evaluation_engine.evaluate(
                test_id, valid_results, test_config,
                user_id=test_config.user_id if hasattr(test_config, 'user_id') else None,
            )
            test_record["evaluation"] = asdict(eval_metrics)
        except Exception as e:
            self.logger.error(f"Evaluation failed: {e}", exc_info=True)
            test_record["evaluation"] = None

        # Per-site evaluation metrics for radar chart
        try:
            deriv_eval = self.evaluation_engine.evaluate_for_site(deriv_results) if deriv_results else None
            competitor_eval = (
                self.evaluation_engine.evaluate_for_site(competitor_results)
                if competitor_results and not is_self_compare else None
            )
            test_record["deriv_evaluation"] = asdict(deriv_eval) if deriv_eval else None
            test_record["competitor_evaluation"] = asdict(competitor_eval) if competitor_eval else None
        except Exception as e:
            self.logger.error(f"Per-site evaluation failed: {e}", exc_info=True)
            test_record["deriv_evaluation"] = None
            test_record["competitor_evaluation"] = None

        # Persist final results to Supabase
        try:
            await self.test_run_repository.finalize_test_run(test_id, {
                "status": "stopped" if stopped else "completed",
                "deriv_completion_rate": deriv_completion_rate,
                "competitor_completion_rate": competitor_completion_rate,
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
                "root_causes": [rc.model_dump() for rc in root_causes],
                "evaluation": test_record.get("evaluation"),
                "deriv_composite_score": deriv_composite_score,
                "competitor_composite_score": competitor_composite_score,
                "deriv_evaluation": test_record.get("deriv_evaluation"),
                "competitor_evaluation": test_record.get("competitor_evaluation"),
                "stopped": stopped,
            })
        except Exception as e:
            self.logger.warning(f"Failed to finalize test run {test_id}: {e}")

        # Send Telegram alerts for root causes + test summary
        if self.notifier:
            # Collect screenshots from agent instances (saved before del screenshot_b64)
            screenshots_map = self._collect_agent_screenshots(test_id)
            for rc in root_causes:
                try:
                    rc_dict = rc.model_dump() if hasattr(rc, 'model_dump') else rc
                    screenshot = screenshots_map.get(rc_dict.get("root_cause", ""))
                    await self.notifier.send_issue_alert(
                        root_cause=rc_dict,
                        test_id=test_id,
                        screenshot_b64=screenshot,
                    )
                except Exception as e:
                    self.logger.warning(f"Issue alert failed: {e}")
            try:
                await self.notifier.send_test_summary(
                    test_id=test_id,
                    deriv_rate=deriv_completion_rate,
                    competitor_rate=competitor_completion_rate,
                    root_causes=[rc.model_dump() if hasattr(rc, 'model_dump') else rc for rc in root_causes],
                )
            except Exception as e:
                self.logger.warning(f"Test summary alert failed: {e}")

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
            "deriv_composite_score": deriv_composite_score,
            "competitor_composite_score": competitor_composite_score,
            "deriv_evaluation": test_record.get("deriv_evaluation"),
            "competitor_evaluation": test_record.get("competitor_evaluation"),
        })

    def _collect_agent_screenshots(self, test_id: str) -> Dict[str, str]:
        """Build a mapping of issue text -> base64 screenshot from agent instances."""
        screenshots: Dict[str, str] = {}
        agent_instances = self.active_tests.get(test_id, {}).get("agent_instances", [])
        for agent in agent_instances:
            screenshots.update(getattr(agent, '_issue_screenshots', {}))
        return screenshots

    @staticmethod
    def _collect_issue_screenshots(agent_results: List[Dict[str, Any]]) -> Dict[str, str]:
        """Build a mapping of issue text -> base64 screenshot from agent results (legacy fallback)."""
        screenshots: Dict[str, str] = {}
        for result in agent_results:
            if not isinstance(result, dict):
                continue
            for entry in result.get("thought_history", []):
                issue = entry.get("issue_detected")
                screenshot = entry.get("screenshot")
                if issue and screenshot:
                    screenshots[issue] = screenshot
        return screenshots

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
                test_record["stopped_at"] = datetime.now(timezone.utc)
                return True
            else:
                self.logger.warning(f"Test {test_id} task unavailable or already done")
                return False

    async def get_flow_runs(self, test_id: str) -> list[dict[str, Any]]:
        """
        Load persisted PlanningFlow runtime state for all runs under a test.

        Args:
            test_id: Test identifier

        Returns:
            List of persisted run snapshots with ordered step state.
        """
        states = await self.flow_persistence.list_test_recovery_states(test_id=test_id)
        return [
            {
                "run": state.run,
                "steps": state.steps,
                "resumable": state.resumable,
            }
            for state in states
        ]
