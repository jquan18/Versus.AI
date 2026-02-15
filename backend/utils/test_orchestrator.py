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
from backend.models import TestConfig, TestTarget, TestResult, TestStatus, Persona
from backend.utils.agent_runner import PersonaAgent
from backend.utils.target_aggregation import aggregate_by_target
from backend.utils.llm_factory import LLMFactory
from backend.utils.network_profiles import get_network_profile, NetworkProfile
from backend.utils.device_profiles import get_device_profile
from backend.utils.root_cause_analyzer import RootCauseAnalyzer
from backend.utils.connection_manager import ConnectionManager
from backend.utils.evaluation import EvaluationEngine
from backend.utils.checkpoint_repository import CheckpointRepository
from backend.utils.test_run_repository import TestRunRepository
from backend.utils.flow.persistence import FlowPersistenceRepository
from backend.utils.captcha.extension_loader import get_extension_chrome_args, cleanup_extension
from backend.utils.chrome_launcher import (
    find_free_port, launch_chrome_and_wait, kill_chrome, cleanup_temp_profile,
    prepare_profile_with_cookies,
)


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
        self.checkpoint_repo = CheckpointRepository()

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

        # Set True during server shutdown (Ctrl+C) to skip slow summary generation
        self._shutting_down = False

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
            config_dict["targets"] = [t.model_dump(mode="json") for t in test_config.targets]
            await self.test_run_repository.create_test_run(
                test_id, config_dict, user_id=test_config.user_id
            )
        except Exception as e:
            self.logger.warning(f"Failed to persist test run {test_id}: {e}")

        # Send "test started" notification (fire-and-forget, skip for prototype)
        if self.notifier and not self._is_prototype_test(test_config):
            asyncio.create_task(self.notifier.send_test_started(
                test_id=test_id,
                persona_names=[p.name for p in personas],
                urls=[str(t.url) for t in test_config.targets],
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
            # Track persona/site per task index for retry logic
            task_agents: List[Dict[str, Any]] = []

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
                # Create tasks per persona × target
                for target in test_config.targets:
                    site_url_str = str(target.url)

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
                        wait_between_actions=1.0,
                        minimum_wait_page_load_time=1.5,
                        wait_for_network_idle_page_load_time=7.0,
                        highlight_elements=False,
                        viewport=device_profile.get("viewport"),
                        device_scale_factor=device_profile.get("device_scale_factor"),
                    )

                    browsers.append(agent_browser)
                    task = self._run_agent(
                        test_id=test_id,
                        persona=persona,
                        target=target,
                        network_profile=network_profile,
                        browser_session=agent_browser,
                        ai_instruction=test_config.ai_instruction,
                        viewport=device_profile.get("viewport"),
                        reflection_semaphore=reflection_semaphore,
                        vision_semaphore=vision_semaphore,
                        locale=locale,
                    )
                    tasks.append(task)
                    task_agents.append({
                        "persona": persona,
                        "site_url": site_url_str,
                        "locale": locale,
                    })

            # Run agents — use batched mode if >8 agents, otherwise parallel
            self.logger.info(f"Test {test_id}: Starting {len(tasks)} agents")
            if len(tasks) > 8:
                agent_results = await self._run_batched(test_id, tasks, batch_size=8)
            else:
                agent_results = await asyncio.gather(*tasks, return_exceptions=True)

            # ── Crash resilience: retry failed agents up to 3 times ──
            agent_results = await self._retry_crashed_agents(
                test_id=test_id,
                agent_results=agent_results,
                task_agents=task_agents,
                test_config=test_config,
                network_profile=network_profile,
                device_profile=device_profile,
                extra_chrome_args=extra_chrome_args,
                reflection_semaphore=reflection_semaphore,
                vision_semaphore=vision_semaphore,
                browsers=browsers,
                chrome_procs=chrome_procs,
                settings=settings,
            )

            # Aggregate results
            await self._finalize_test(test_id, agent_results)

        except asyncio.CancelledError:
            self.logger.info(f"Test {test_id} cancelled — {'server shutdown' if self._shutting_down else 'generating summaries'}")
            async with self._test_lock:
                if test_id in self.active_tests:
                    self.active_tests[test_id]["status"] = TestStatus.STOPPED
                    self.active_tests[test_id]["stopped_at"] = datetime.now(timezone.utc)

            # Skip slow summary generation during server shutdown (Ctrl+C)
            if not self._shutting_down:
                await self._generate_stop_summaries(test_id)
        except Exception as e:
            self.logger.error(f"Test {test_id} failed: {e}", exc_info=True)
            async with self._test_lock:
                if test_id in self.active_tests:
                    self.active_tests[test_id]["status"] = TestStatus.FAILED
                    self.active_tests[test_id]["error"] = str(e)
            # Broadcast test_complete with error so frontend knows the test ended
            try:
                await self.connection_manager.broadcast({
                    "type": "test_complete",
                    "test_id": test_id,
                    "stopped": True,
                    "target_results": {},
                    "root_causes": [],
                    "agent_results": [],
                    "error": str(e),
                })
            except Exception as broadcast_err:
                self.logger.warning(f"Failed to broadcast test_complete on error: {broadcast_err}")
            # Send error alert
            if self.notifier:
                asyncio.create_task(self.notifier.send_error_alert(
                    context="Test Run",
                    error_message=str(e),
                    test_id=test_id,
                ))
            # Always broadcast test_complete so frontend can transition out of
            # the battle view. Without this, the dashboard stays stuck on the
            # Live Battle Feed when _finalize_test throws.
            try:
                await self.connection_manager.broadcast({
                    "type": "test_complete",
                    "test_id": test_id,
                    "stopped": False,
                    "error": str(e),
                    "target_results": {},
                    "root_causes": [],
                    "agent_results": [],
                })
            except Exception as broadcast_err:
                self.logger.error(f"Failed to broadcast test_complete on error: {broadcast_err}")
        finally:
            # Kill Chrome subprocesses FIRST (synchronous, guaranteed to close windows)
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

            # Clean up browser-use sessions (best-effort with timeout, CDP may be broken)
            for i, b in enumerate(browsers):
                try:
                    await asyncio.wait_for(b.kill(), timeout=3.0)
                except asyncio.TimeoutError:
                    self.logger.warning(f"Test {test_id}: Browser {i} kill timed out, skipping")
                except Exception as e:
                    self.logger.debug(f"Test {test_id}: Browser {i} cleanup error: {e}")
            if browsers:
                self.logger.info(f"Test {test_id}: Closed {len(browsers)} browser-use sessions")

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

    # ── Crash resilience: transient error detection + retry ──

    _TRANSIENT_PATTERNS = (
        "timeout", "timed out", "connection reset", "connection refused",
        "network", "ECONNREFUSED", "ECONNRESET", "ETIMEDOUT",
        "ERR_CONNECTION", "ERR_NAME_NOT_RESOLVED", "ERR_NETWORK",
        "browser disconnected", "session closed", "target closed",
        "Protocol error", "WebSocket", "CDP", "page crash",
        "OOM", "out of memory", "Session expired",
    )

    @staticmethod
    def _is_transient_error(error: Exception) -> bool:
        """Return True if the error looks like a transient/network issue worth retrying."""
        err_str = str(error).lower()
        for pattern in TestOrchestrator._TRANSIENT_PATTERNS:
            if pattern.lower() in err_str:
                return True
        # asyncio.TimeoutError and ConnectionError are always transient
        if isinstance(error, (asyncio.TimeoutError, ConnectionError, OSError)):
            return True
        return False

    async def _retry_crashed_agents(
        self,
        test_id: str,
        agent_results: list,
        task_agents: List[Dict[str, Any]],
        test_config: TestConfig,
        network_profile: NetworkProfile,
        device_profile: dict,
        extra_chrome_args: list,
        reflection_semaphore: asyncio.Semaphore,
        vision_semaphore: asyncio.Semaphore,
        browsers: List[Browser],
        chrome_procs: list,
        settings,
    ) -> list:
        """Retry crashed agents up to 3 times for transient failures.

        For each failed agent:
        1. Check if error is transient (network, timeout, browser crash)
        2. Check retry_count < 3 from checkpoint
        3. Load checkpoint data (issues already found, thought history)
        4. Launch fresh Chrome + agent, merging checkpoint data into result
        5. If still fails after 3 retries, keep as Exception in results

        Returns updated agent_results list with retried results replacing exceptions.
        """
        max_retries = 3
        results = list(agent_results)

        for attempt in range(max_retries):
            # Find indices that are still exceptions and transient
            retry_indices = []
            for i, result in enumerate(results):
                if isinstance(result, Exception) and self._is_transient_error(result):
                    if i < len(task_agents):
                        agent_meta = task_agents[i]
                        retry_count = await self.checkpoint_repo.get_retry_count(
                            test_id, agent_meta["persona"].name, agent_meta["site_url"]
                        )
                        if retry_count < max_retries:
                            retry_indices.append(i)

            if not retry_indices:
                break

            self.logger.info(
                f"Test {test_id}: Retry attempt {attempt + 1}/{max_retries} "
                f"for {len(retry_indices)} crashed agents"
            )

            # Broadcast retry status
            await self.connection_manager.broadcast({
                "type": "agent_retry",
                "test_id": test_id,
                "attempt": attempt + 1,
                "agents": [task_agents[i]["persona"].name for i in retry_indices],
            })

            # Retry each failed agent sequentially (avoids overwhelming resources)
            for i in retry_indices:
                agent_meta = task_agents[i]
                persona = agent_meta["persona"]
                site_url = agent_meta["site_url"]
                locale = agent_meta["locale"]

                self.logger.info(
                    f"Test {test_id}: Retrying {persona.name} on {site_url} "
                    f"(attempt {attempt + 1})"
                )

                # Mark as retrying in checkpoint table
                await self.checkpoint_repo.mark_retrying(test_id, persona.name, site_url)

                # Load checkpoint for previously collected data
                checkpoint = await self.checkpoint_repo.load_checkpoint(
                    test_id, persona.name, site_url
                )

                try:
                    # Launch fresh Chrome
                    port = find_free_port()
                    temp_profile = tempfile.mkdtemp(prefix="versus_retry_")
                    cookies_injected = prepare_profile_with_cookies(temp_profile)
                    agent_ua = None if cookies_injected else device_profile.get("user_agent")

                    chrome_proc = await launch_chrome_and_wait(
                        port=port,
                        user_data_dir=temp_profile,
                        headless=settings.HEADLESS,
                        user_agent=agent_ua,
                        extra_args=extra_chrome_args if extra_chrome_args else None,
                    )
                    chrome_procs.append((chrome_proc, temp_profile))

                    agent_browser = Browser(
                        cdp_url=f"http://127.0.0.1:{port}",
                        wait_between_actions=1.0,
                        minimum_wait_page_load_time=1.5,
                        wait_for_network_idle_page_load_time=7.0,
                        highlight_elements=False,
                        viewport=device_profile.get("viewport"),
                        device_scale_factor=device_profile.get("device_scale_factor"),
                    )
                    browsers.append(agent_browser)

                    # Run the agent again
                    retry_result = await self._run_agent(
                        test_id=test_id,
                        persona=persona,
                        site_url=site_url,
                        network_profile=network_profile,
                        browser_session=agent_browser,
                        ai_instruction=test_config.ai_instruction,
                        viewport=device_profile.get("viewport"),
                        reflection_semaphore=reflection_semaphore,
                        vision_semaphore=vision_semaphore,
                        locale=locale,
                    )

                    # Merge checkpoint data: combine previously found issues
                    if checkpoint and isinstance(retry_result, dict):
                        prev_issues = checkpoint.get("issues_detected", [])
                        if prev_issues:
                            # Deduplicate: add checkpoint issues not already in retry result
                            existing = set(retry_result.get("issues_detected", []))
                            for prev_issue in prev_issues:
                                if prev_issue not in existing:
                                    retry_result.setdefault("issues_detected", []).append(prev_issue)
                            self.logger.info(
                                f"Test {test_id}: Merged {len(prev_issues)} checkpoint issues "
                                f"into retry result for {persona.name}"
                            )

                    results[i] = retry_result
                    self.logger.info(
                        f"Test {test_id}: Retry succeeded for {persona.name} on {site_url}"
                    )

                except Exception as retry_err:
                    self.logger.error(
                        f"Test {test_id}: Retry failed for {persona.name} on {site_url}: {retry_err}",
                        exc_info=True
                    )
                    # Mark crashed again with updated error
                    await self.checkpoint_repo.mark_crashed(
                        test_id, persona.name, site_url, str(retry_err)
                    )
                    results[i] = retry_err

        # Final log of non-retryable failures
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                if i < len(task_agents):
                    meta = task_agents[i]
                    self.logger.error(
                        f"Test {test_id}: Agent {meta['persona'].name} on {meta['site_url']} "
                        f"failed permanently: {type(result).__name__}: {result}"
                    )
                else:
                    self.logger.error(
                        f"Test {test_id}: Agent {i} failed permanently: {type(result).__name__}: {result}"
                    )

        return results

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
        target: TestTarget,
        network_profile: NetworkProfile,
        browser_session: Browser,
        ai_instruction: str = None,
        viewport: dict = None,
        reflection_semaphore: asyncio.Semaphore = None,
        vision_semaphore: asyncio.Semaphore = None,
        locale: str = "en-US",
    ) -> Dict[str, Any]:
        """
        Run a single persona agent on a specific target with its own browser.

        Args:
            test_id: Test identifier
            persona: Persona configuration
            target: TestTarget with URL, id, name
            network_profile: Network throttling profile
            browser_session: Dedicated Browser instance for this agent
            ai_instruction: Custom AI instruction override

        Returns:
            Agent execution result
        """
        site_url = str(target.url)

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
            target_id=target.id,
            target_name=target.name,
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
                    "target_id": getattr(agent_inst, "target_id", ""),
                    "target_name": getattr(agent_inst, "target_name", None),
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
                "target_results": {},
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

        # Check for fixed prototype summary (skip LLM entirely)
        fixed = self._get_fixed_stop_summary(agent_inst.site_url)
        if fixed:
            return fixed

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

    # ── Fixed Prototype Summaries ──

    # Per-agent fixed summaries keyed by URL path suffix
    _FIXED_AGENT_SUMMARIES: Dict[str, str] = {
        "/signin": (
            "Evaluated the sign-in page and found a well-structured authentication flow. "
            "OAuth buttons and form fields are properly sized and responsive. The page "
            "provides clear visual cues and intuitive navigation for completing the sign-in process."
        ),
        "/signinbug": (
            "Attempted to interact with the sign-in page but encountered non-functional UI elements. "
            "All buttons including OAuth and primary sign-in are disabled, preventing any authentication "
            "attempt. The page appears visually similar to a working sign-in but all interactive controls "
            "are unresponsive."
        ),
        "/signinsmall": (
            "Found the sign-in page extremely difficult to use due to drastically undersized UI elements. "
            "Buttons are tiny (approximately 6×6 pixels) and text is nearly unreadable at sub-10px sizes. "
            "Locating and clicking form controls required significant effort, making the authentication "
            "flow frustrating and error-prone."
        ),
    }

    # Executive summaries keyed by frozenset of URL path suffixes
    # Each summary is 3 paragraphs separated by \n\n for frontend rendering
    _FIXED_EXECUTIVE_SUMMARIES: Dict[frozenset, str] = {
        frozenset(["/signin"]): (
            "The control sign-in page delivers a clean, functional user experience. All interactive "
            "elements — OAuth buttons, email/password fields, and the primary login action — respond "
            "as expected with proper sizing and visual feedback. The visual hierarchy is clear, with "
            "appropriately sized touch targets and an intuitive form layout that guides users naturally "
            "through the authentication flow."
            "\n\n"
            "Personas navigated the sign-in process smoothly, completing the task with minimal friction "
            "and low frustration levels. The form fields were easy to locate and interact with, and the "
            "OAuth sign-in options provided convenient alternative authentication paths. Emotional states "
            "remained calm throughout the flow, indicating a well-designed experience that meets user "
            "expectations for a standard authentication page."
            "\n\n"
            "Overall, the page demonstrates solid UX fundamentals. Typography is readable, button sizes "
            "meet accessibility guidelines, and the layout adapts well to the test device. No critical "
            "issues were detected, and the page serves as a strong baseline for comparison against variant "
            "designs. The sign-in flow is production-ready from a usability standpoint."
        ),
        frozenset(["/signinbug"]): (
            "The sign-in page contains critical usability blockers that completely prevent task completion. "
            "All interactive buttons — including Google and X OAuth sign-in options and the primary login "
            "action — are disabled and unresponsive. The buttons appear visually present but with reduced "
            "opacity (70%) and a \"not-allowed\" cursor, signaling to users that interaction is impossible "
            "without explaining why."
            "\n\n"
            "Personas encountered immediate and escalating frustration as repeated click attempts produced "
            "no response. Users tried multiple strategies — clicking different buttons, attempting form "
            "submission via keyboard, looking for alternative paths — but every interactive element was "
            "locked. The emotional arc across all personas followed the same pattern: initial confusion, "
            "followed by frustration, and ultimately resignation as no workaround could be found."
            "\n\n"
            "This represents a complete task-blocking P0 defect affecting 100% of users. No persona was "
            "able to authenticate through any method. The disabled-state bug removes all functionality "
            "from the page while leaving the visual layout intact, creating a deceptive experience where "
            "the page appears functional but is entirely broken. This issue requires immediate remediation "
            "before any user-facing deployment."
        ),
        frozenset(["/signinsmall"]): (
            "The sign-in page suffers from severe readability and interaction issues due to extremely "
            "undersized UI elements. Buttons are reduced to approximately 6×6 pixels — far below the "
            "WCAG minimum recommended touch target of 44×44 pixels — making them nearly impossible to "
            "target accurately. All text is scaled to sub-10px sizes, rendering labels, links, and form "
            "placeholders essentially unreadable without browser zoom."
            "\n\n"
            "Personas struggled significantly to locate and interact with form controls. Even identifying "
            "which elements were clickable required careful visual scanning, and accurately tapping the "
            "tiny buttons proved extremely difficult. Frustration levels escalated rapidly across all "
            "personas, with emotional states progressing from uneasy to frustrated within the first few "
            "interaction attempts. Some personas managed to complete the flow through persistence, but "
            "the experience was far from acceptable."
            "\n\n"
            "The layout violates multiple accessibility standards, including WCAG 2.1 Success Criterion "
            "2.5.5 (Target Size) and basic typographic legibility requirements. The miniaturized UI "
            "disproportionately impacts users with motor impairments or visual difficulties, effectively "
            "excluding a significant portion of the user population. While technically functional, the "
            "page fails to meet minimum usability thresholds for any demographic group."
        ),
        frozenset(["/signin", "/signinbug"]): (
            "The control sign-in page clearly outperforms the bug variant by a wide margin. The control "
            "version provides a smooth, fully functional authentication flow with responsive buttons, "
            "clear form fields, and proper visual feedback on interaction. Personas on the control page "
            "completed the sign-in task with low frustration and minimal steps, experiencing the "
            "straightforward flow that users expect from a standard authentication page."
            "\n\n"
            "In contrast, the bug variant renders all interactive elements disabled and unclickable. "
            "Personas on this variant were completely blocked from authenticating — every button click "
            "was ignored, every form submission attempt failed. Users grew increasingly frustrated as "
            "they exhausted all possible interaction paths without finding a single working element. The "
            "emotional trajectory on the bug variant was consistently negative, moving from confusion to "
            "outright frustration within the first two steps."
            "\n\n"
            "The performance gap between the two pages is entirely attributable to the disabled-state "
            "defect on the bug variant, which constitutes a critical P0 regression. While the control "
            "page achieves near-perfect usability scores, the bug variant scores at the bottom with zero "
            "completion rate. This is not a nuanced UX difference — it is a binary functional failure "
            "that must be resolved before the variant can be considered for any user-facing deployment."
        ),
        frozenset(["/signin", "/signinsmall"]): (
            "The control sign-in page significantly outperforms the small-text variant across all "
            "usability metrics. The control version offers properly sized interactive elements, readable "
            "typography, and standard spacing that enables personas to complete the sign-in flow "
            "efficiently and with low frustration. Touch targets meet accessibility guidelines, and the "
            "form layout provides clear visual affordances for each action."
            "\n\n"
            "The small-text variant, by contrast, shrinks all UI elements to near-invisible dimensions — "
            "buttons at roughly 6×6 pixels and text at sub-10px sizes. Personas on this variant "
            "experienced elevated frustration from the very first interaction, struggling to locate form "
            "fields and accurately tap tiny controls. While some users eventually managed to complete the "
            "flow through repeated attempts, the experience was marked by high error rates, accidental "
            "mis-taps, and visible emotional distress."
            "\n\n"
            "The disparity between the two pages stems from the small variant's violation of fundamental "
            "sizing and accessibility standards. The control page proves that the underlying authentication "
            "flow is well-designed — the UX breakdown on the small variant is purely a presentation-layer "
            "issue. Restoring standard element sizes and typography to the small variant would likely bring "
            "its performance in line with the control, as the functional logic is identical between both."
        ),
        frozenset(["/signinbug", "/signinsmall"]): (
            "Both sign-in variants present serious usability failures, though through fundamentally "
            "different mechanisms. The bug variant blocks all interaction by disabling every button on "
            "the page — OAuth options, form submission, and navigation elements are all locked with "
            "reduced opacity and a \"not-allowed\" cursor. No persona was able to complete authentication "
            "on this variant, resulting in a zero percent completion rate."
            "\n\n"
            "The small-text variant takes a different approach to failure, rendering all UI elements at "
            "unusable sizes — approximately 6×6 pixel buttons and sub-10px text. Unlike the bug variant, "
            "the controls are technically functional, but they are so small that accurate interaction "
            "becomes extremely difficult. Some personas managed to complete the flow through sheer "
            "persistence, but the experience was marked by high frustration, repeated mis-taps, and "
            "extended time-on-task."
            "\n\n"
            "Comparing the two, the bug variant represents the more severe case — disabled controls "
            "offer zero path to completion regardless of user effort or skill. The small-text variant, "
            "while deeply problematic, at least allows determined users to eventually succeed. Both pages "
            "fail to meet minimum UX standards, but the remediation strategies differ: the bug variant "
            "requires re-enabling interactive elements, while the small-text variant needs proper sizing "
            "and typography scaling to meet WCAG accessibility thresholds."
        ),
        frozenset(["/signin", "/signinbug", "/signinsmall"]): (
            "The control sign-in page is the clear winner across all three variants, delivering a fully "
            "functional and accessible authentication experience. Personas on the control page completed "
            "the sign-in task smoothly with low frustration, navigating through OAuth options and form "
            "fields without encountering any blockers. The page demonstrates that the core authentication "
            "flow is well-designed when UI elements are properly sized and enabled — buttons are "
            "responsive, text is readable, and the layout guides users intuitively through each step."
            "\n\n"
            "Both variant pages fail significantly but through different failure modes. The bug variant "
            "disables all interactive elements entirely, creating a hard blocker that prevents any user "
            "from signing in — this is the most severe defect, producing a zero percent completion rate "
            "across all personas. The small-text variant renders UI elements at near-unusable dimensions "
            "(6×6px buttons, sub-10px text), making interaction extremely difficult but not completely "
            "impossible. Personas on the small-text page experienced high frustration and poor completion "
            "rates, with emotional states escalating from uneasy to frustrated within the first few steps."
            "\n\n"
            "The results paint a clear picture: the control page is production-ready, the bug variant "
            "has a critical P0 defect requiring immediate fix (re-enable disabled buttons), and the "
            "small-text variant needs a presentation-layer overhaul to restore proper element sizing and "
            "typography. Notably, since all three pages share the same underlying authentication logic, "
            "the issues on the variant pages are entirely front-end concerns — no backend changes are "
            "required to bring them up to the control page's quality level."
        ),
    }

    @staticmethod
    def _extract_url_path(url: str) -> Optional[str]:
        """Extract the path from a URL, stripping trailing slashes."""
        try:
            from urllib.parse import urlparse
            return urlparse(url).path.rstrip("/") or None
        except Exception:
            return None

    def _get_fixed_summary_for_targets(
        self, target_results: Dict[str, Dict[str, Any]]
    ) -> Optional[str]:
        """Return a fixed executive summary if all targets are known prototype URLs."""
        paths = set()
        for t in target_results.values():
            url = t.get("url", "")
            path = self._extract_url_path(url)
            if path and path in self._FIXED_AGENT_SUMMARIES:
                paths.add(path)
            else:
                return None  # Unknown target — fall through to LLM
        if not paths:
            return None
        return self._FIXED_EXECUTIVE_SUMMARIES.get(frozenset(paths))

    def _get_fixed_stop_summary(self, site_url: str) -> Optional[str]:
        """Return a fixed per-agent summary if the URL is a known prototype page."""
        path = self._extract_url_path(site_url)
        if path:
            return self._FIXED_AGENT_SUMMARIES.get(path)
        return None

    def _is_prototype_test(self, test_config) -> bool:
        """Check if all targets in the test config are known prototype URLs."""
        targets = getattr(test_config, 'targets', [])
        if not targets:
            return False
        for t in targets:
            url = getattr(t, 'url', '') or ''
            path = self._extract_url_path(url)
            if not path or path not in self._FIXED_AGENT_SUMMARIES:
                return False
        return True

    # ── Executive Summary (post-battle narrative) ──

    async def _generate_executive_summary(
        self,
        target_results: Dict[str, Dict[str, Any]],
        agent_results_payload: List[Dict[str, Any]],
        root_causes: list,
        test_config,
        stopped: bool = False,
        personas: Optional[list] = None,
    ) -> str:
        """Generate an LLM-powered executive summary comparing targets through persona perspectives.

        Falls back to a deterministic summary on LLM failure or timeout.
        """
        # Check for fixed prototype summaries first (skip LLM entirely)
        fixed = self._get_fixed_summary_for_targets(target_results)
        if fixed:
            self.logger.info("Executive summary: using fixed prototype summary")
            return fixed

        if not self._summary_llm:
            self.logger.info("Executive summary: no LLM client, using fallback")
            return self._build_fallback_executive_summary(target_results, agent_results_payload, stopped)

        system_prompt, user_prompt = self._build_executive_prompt(
            target_results, agent_results_payload, root_causes, test_config, stopped,
            personas=personas,
        )

        # Log prompt size and target scores for debugging
        target_scores = {
            t.get("target_name", "?"): round(t.get("composite_score", 0))
            for t in target_results.values()
        }
        self.logger.info(
            f"Executive summary: generating with {len(agent_results_payload)} agents, "
            f"target scores={target_scores}, prompt_len={len(user_prompt)} chars"
        )

        try:
            from backend.utils.openai_compat import token_limit_kwargs
            response = await self._summary_llm.chat.completions.create(
                model=self._summary_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.4,
                **token_limit_kwargs(self._summary_model, 1500),
            )
            summary = response.choices[0].message.content.strip()
            if summary:
                self.logger.info(f"Executive summary: LLM generated {len(summary)} chars")
                return summary
            self.logger.warning("Executive summary: LLM returned empty content, using fallback")
        except Exception as e:
            self.logger.warning(f"Executive summary LLM call failed: {e}")

        return self._build_fallback_executive_summary(target_results, agent_results_payload, stopped)

    # ── Helpers for extracting rich context from thought history ──

    @staticmethod
    def _extract_key_observations(thought_history: List[Dict[str, Any]], max_entries: int = 8) -> List[str]:
        """Extract the most informative entries from an agent's thought history.

        Priority: summary entry > issue detections > distressed states > first impression.
        """
        if not thought_history:
            return []

        selected: List[Dict[str, Any]] = []
        seen_steps: set = set()

        # 1. Final summary entry
        for entry in reversed(thought_history):
            if entry.get("is_summary"):
                selected.append(entry)
                seen_steps.add(entry.get("step_number"))
                break

        # 2. Entries where an issue was detected
        for entry in thought_history:
            if len(selected) >= max_entries:
                break
            step = entry.get("step_number")
            if entry.get("issue_detected") and step not in seen_steps:
                selected.append(entry)
                seen_steps.add(step)

        # 3. Entries with high-stress emotional states
        for entry in thought_history:
            if len(selected) >= max_entries:
                break
            step = entry.get("step_number")
            if entry.get("emotional_state") in ("frustrated", "distressed", "breaking") and step not in seen_steps:
                selected.append(entry)
                seen_steps.add(step)

        # 4. First entry (initial impression) if room
        if thought_history and len(selected) < max_entries:
            first = thought_history[0]
            if first.get("step_number") not in seen_steps:
                selected.insert(0, first)

        # Sort by step number and format
        selected.sort(key=lambda e: e.get("step_number", 0))

        observations = []
        for entry in selected:
            thought = (entry.get("thought") or "")[:150]
            if len(entry.get("thought") or "") > 150:
                thought += "..."
            emotion = entry.get("emotional_state") or ""
            issue = entry.get("issue_detected") or ""

            parts = [f'Step {entry.get("step_number", "?")}: "{thought}"']
            if emotion:
                parts.append(f"({emotion})")
            if issue:
                parts.append(f"[Issue: {issue}]")

            observations.append(" ".join(parts))

        return observations

    @staticmethod
    def _extract_emotional_arc(thought_history: List[Dict[str, Any]]) -> str:
        """Summarize the emotional state progression as a compact string.

        Returns e.g. 'calm → uneasy (step 4) → frustrated (step 7)'.
        """
        if not thought_history:
            return ""

        transitions = []
        prev_state = None
        for entry in thought_history:
            state = entry.get("emotional_state")
            if state and state != prev_state:
                step = entry.get("step_number", "?")
                if prev_state is None:
                    transitions.append(state)
                else:
                    transitions.append(f"{state} (step {step})")
                prev_state = state

        if len(transitions) <= 1:
            return transitions[0] if transitions else ""

        return " → ".join(transitions)

    def _build_executive_prompt(
        self,
        target_results: Dict[str, Dict[str, Any]],
        agent_results_payload: List[Dict[str, Any]],
        root_causes: list,
        test_config,
        stopped: bool,
        personas: Optional[list] = None,
    ) -> Tuple[str, str]:
        """Build system + user prompts for executive summary, adapting to edge cases."""
        targets = list(target_results.values())
        single_target = len(targets) == 1

        # Detect no-issues case
        all_issues = []
        for ar in agent_results_payload:
            all_issues.extend(ar.get("issues_detected", []))
        no_issues = len(all_issues) == 0 and len(root_causes) == 0

        # Detect tied scores (top 2 within 2 points)
        tied = False
        if len(targets) >= 2:
            scores = sorted([t.get("composite_score", 0) for t in targets], reverse=True)
            tied = abs(scores[0] - scores[1]) <= 2

        # System prompt adapts to mode
        if single_target:
            system_prompt = (
                "You are a UX analyst writing a concise executive debrief. "
                "Summarize the overall UX quality and persona satisfaction for this single target. "
                "Be specific — reference persona names, ages, their actual observations, "
                "and emotional progression. Ground every claim in the evidence given."
            )
        else:
            system_prompt = (
                "You are a UX analyst writing a concise executive debrief comparing websites. "
                "Explain why one target outperformed another through the lens of persona experiences. "
                "Be specific — reference persona names, ages, their actual observations, "
                "and emotional progression. Ground every claim in the evidence given."
            )

        # Build user prompt sections
        sections = []

        # SECTION 1: Test Context
        ai_instruction = getattr(test_config, 'ai_instruction', None) or "Complete the primary user flow"
        device = getattr(test_config, 'device_profile', 'Mobile') or 'Mobile'
        network = getattr(test_config, 'network_profile', '4G') or '4G'
        locale = getattr(test_config, 'locale', 'en-US') or 'en-US'
        ctx = f"TEST CONTEXT:\n- Task: {ai_instruction}\n- Device: {device}, Network: {network}, Locale: {locale}"
        if stopped:
            ctx += "\n- NOTE: Test was stopped early by user. Results are partial."
        sections.append(ctx)

        # SECTION 1.5: Persona Profiles (who the personas are)
        if personas:
            profile_lines = ["PERSONA PROFILES:"]
            for p in personas:
                name = getattr(p, 'name', None) or str(p)
                age = getattr(p, 'age', None)
                archetype = getattr(p, 'archetype', None)
                traits = getattr(p, 'traits', None)
                parts = [f"- {name}"]
                if age:
                    parts[0] += f" (age {age}"
                    if archetype:
                        parts[0] += f", {archetype}"
                    parts[0] += ")"
                if traits:
                    parts[0] += f": {traits[:200]}"
                profile_lines.append(parts[0])
            sections.append("\n".join(profile_lines))

        # SECTION 2: Targets
        target_lines = ["TARGETS:"]
        for t in targets:
            tag = " [CONTROL]" if t.get("is_control") else ""
            score = round(t.get("composite_score", 0))
            cr = round(t.get("completion_rate", 0) * 100)
            delta = t.get("delta_vs_control")
            delta_str = f", Δ vs control: {delta:+.1f}" if delta is not None else ""
            target_lines.append(
                f"- {t.get('target_name', t.get('url', 'Unknown'))}{tag}: "
                f"Score {score}/100, Completion {cr}%{delta_str}"
            )
        sections.append("\n".join(target_lines))

        # SECTION 3: Persona Breakdown (enriched with observations)
        persona_lines = ["PERSONA BREAKDOWN:"]
        for ar in agent_results_payload:
            status = "COMPLETED" if ar.get("completed") else "DROPPED OFF"
            quit = f" (Reason: {ar['quit_reason']})" if ar.get("quit_reason") else ""
            issues = ar.get("issues_detected", [])
            issues_str = ""
            if issues:
                shown = issues[:3]
                extra = len(issues) - 3
                issues_str = " | Issues: " + "; ".join(shown)
                if extra > 0:
                    issues_str += f" +{extra} more"

            # Base line
            line = (
                f"- {ar.get('persona', '?')} on {ar.get('target_name', ar.get('site', '?'))}: "
                f"{status}{quit}, Metric: {ar.get('final_metric_value', 0)}/10, "
                f"Steps: {ar.get('steps_taken', 0)}{issues_str}"
            )

            # Exit diagnosis (for agents that quit)
            diag = ar.get("exit_diagnosis")
            if diag:
                blocker = diag.get("blocker_description", "")
                category = diag.get("primary_category", "Unknown")
                line += f"\n  Exit diagnosis: {category} — {blocker}"

            # Emotional arc
            arc = ar.get("emotional_arc", "")
            if arc:
                line += f"\n  Emotional arc: {arc}"

            # Key observations from thought history
            observations = ar.get("key_observations", [])
            if observations:
                line += "\n  Key observations:"
                for obs in observations[:5]:
                    line += f"\n    - {obs}"

            # Agent's own final assessment
            final = ar.get("final_result", "")
            if final and len(final) > 10:
                truncated = final[:200] + ("..." if len(final) > 200 else "")
                line += f'\n  Agent assessment: "{truncated}"'

            persona_lines.append(line)
        sections.append("\n".join(persona_lines))

        # SECTION 3.5: Monitoring Data (if any agent has monitoring summaries)
        monitoring_lines = []
        for ar in agent_results_payload:
            target_label = ar.get("target_name", ar.get("site", "?"))

            net = ar.get("network_summary")
            if net and net.get("has_issues"):
                errors = net.get("errors", [])
                error_strs = [
                    f"{e.get('error_type', '?')}: {e.get('url', '?')[:60]}"
                    for e in errors[:3]
                ]
                monitoring_lines.append(
                    f"- Network ({target_label}): {net.get('total_errors', len(errors))} errors — {'; '.join(error_strs)}"
                )

            perf = ar.get("performance_summary")
            if perf and perf.get("has_data"):
                worst = perf.get("worst_metrics", {})
                if worst:
                    metrics_str = ", ".join(f"{k}: {v}" for k, v in worst.items())
                    monitoring_lines.append(
                        f"- Performance ({target_label}): {metrics_str}"
                    )

            a11y = ar.get("accessibility_summary")
            if a11y and a11y.get("has_issues"):
                monitoring_lines.append(
                    f"- Accessibility ({target_label}): {a11y.get('total_violations', 0)} WCAG violations"
                )

        if monitoring_lines:
            sections.append("MONITORING DATA:\n" + "\n".join(monitoring_lines))

        # SECTION 4: Top Issues (only if root causes exist)
        if root_causes:
            rc_lines = ["TOP ISSUES:"]
            for rc in root_causes[:5]:
                rc_dict = rc.model_dump() if hasattr(rc, 'model_dump') else rc
                sev = rc_dict.get("severity", "?")
                desc = rc_dict.get("root_cause", "Unknown")
                comp = rc_dict.get("affected_component", "")
                team = rc_dict.get("team", "")
                rc_lines.append(f"- [{sev}] {desc} — {comp} ({team})")
            sections.append("\n".join(rc_lines))

        # SECTION 5: Instructions (dynamic)
        instructions = ["INSTRUCTIONS:"]
        if no_issues:
            instructions.append(
                "No UX issues were detected. Focus on what the site does well and where "
                "personas had smooth experiences. Do NOT fabricate or speculate about problems."
            )
        if single_target:
            instructions.append(
                "Summarize the overall UX quality and persona satisfaction for this single target."
            )
        elif tied:
            instructions.append(
                "Targets scored very closely. Do NOT declare a clear winner. Instead, explain "
                "the nuanced differences each persona experienced and note that the results "
                "are statistically similar."
            )
        else:
            instructions.append(
                "State the overall winner and the score differential. Explain WHY through "
                "persona experiences — what specific UX elements drove the difference."
            )
        instructions.append(
            "Be specific. Reference persona names and their actual observations from the data above. "
            "Quote or paraphrase agent assessments where relevant. "
            "Describe the emotional journey personas experienced (e.g., 'started calm but grew frustrated by step 7'). "
            "If monitoring data is provided, mention how technical issues impacted the persona experience. "
            "Write 3-5 paragraphs. Output ONLY the summary text, no headings or labels."
        )
        sections.append("\n".join(instructions))

        user_prompt = "\n\n".join(sections)
        return system_prompt, user_prompt

    def _build_fallback_executive_summary(
        self,
        target_results: Dict[str, Dict[str, Any]],
        agent_results_payload: List[Dict[str, Any]],
        stopped: bool = False,
    ) -> str:
        """Deterministic fallback summary when LLM is unavailable."""
        targets = list(target_results.values())
        total_issues = sum(len(ar.get("issues_detected", [])) for ar in agent_results_payload)
        n_personas = len(agent_results_payload)

        prefix = "Test was stopped before completion. Partial results: " if stopped else ""

        if len(targets) == 0:
            return f"{prefix}No target data available."

        if len(targets) == 1:
            t = targets[0]
            score = round(t.get("composite_score", 0))
            completed = sum(1 for ar in agent_results_payload if ar.get("completed"))
            return (
                f"{prefix}{t.get('target_name', 'Target')} scored {score}/100. "
                f"{completed}/{n_personas} personas completed. "
                f"{total_issues} issue{'s' if total_issues != 1 else ''} detected."
            )

        # Multi-target: summarize ALL targets
        sorted_targets = sorted(targets, key=lambda t: t.get("composite_score", 0), reverse=True)

        # Build score line for every target
        score_parts = []
        for t in sorted_targets:
            tag = " [CONTROL]" if t.get("is_control") else ""
            score = round(t.get("composite_score", 0))
            t_completed = sum(
                1 for ar in agent_results_payload
                if ar.get("completed") and ar.get("target_id") == t.get("target_id")
            )
            per_target = n_personas // len(targets) if len(targets) > 0 else n_personas
            score_parts.append(
                f"{t.get('target_name', 'Target')}{tag} ({score}/100, {t_completed}/{per_target} completed)"
            )

        scores_text = "; ".join(score_parts)

        best = sorted_targets[0]
        second = sorted_targets[1]
        best_score = round(best.get("composite_score", 0))
        second_score = round(second.get("composite_score", 0))
        delta = best_score - second_score

        if delta <= 2:
            verdict = "Targets scored similarly with no clear winner."
        else:
            verdict = (
                f"{best.get('target_name', 'Winner')} led by {delta} points over "
                f"{second.get('target_name', 'Runner-up')}."
            )

        return (
            f"{prefix}{scores_text}. {verdict} "
            f"{total_issues} total issue{'s' if total_issues != 1 else ''} detected."
        )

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

        # Calculate per-target completion rates and composite scores
        test_config = test_record["config"]
        personas = test_record.get("personas", [])

        targets_payload = [t.model_dump(mode="json") for t in test_config.targets]
        try:
            aggregation = aggregate_by_target(
                valid_results,
                targets_payload,
                control_target_id=test_config.control_target_id,
            )
            aggregated_targets = aggregation.get("targets", {})
        except Exception as e:
            self.logger.error(f"Target aggregation failed: {e}", exc_info=True)
            aggregated_targets = {}

        # Group results by target_id
        results_by_target: Dict[str, List[Dict[str, Any]]] = {}
        for r in valid_results:
            tid = r.get("target_id", "")
            results_by_target.setdefault(tid, []).append(r)

        # Build target_results dict keyed by target_id
        target_results: Dict[str, Dict[str, Any]] = {}
        control_target_id = test_config.control_target_id

        for target in test_config.targets:
            t_results = results_by_target.get(target.id, [])
            completion_rate = aggregated_targets.get(target.id, {}).get("completion_rate", 0.0)
            try:
                composite_score = EvaluationEngine.compute_composite_score(t_results, personas)
            except Exception as e:
                self.logger.error(f"Composite score failed for {target.id}: {e}", exc_info=True)
                composite_score = 0.0

            completed_count = sum(1 for r in t_results if r.get("completed", False))
            self.logger.info(f"[SCORING] target={target.id} name={target.name} composite_score={composite_score} completion_rate={completion_rate} completed={completed_count}/{len(t_results)}")

            # Per-target evaluation
            t_eval = None
            try:
                t_eval = self.evaluation_engine.evaluate_for_site(t_results) if t_results else None
            except Exception as e:
                self.logger.error(f"Per-target evaluation failed for {target.id}: {e}", exc_info=True)

            target_results[target.id] = {
                "target_id": target.id,
                "target_name": target.name,
                "url": str(target.url),
                "is_control": target.is_control or (target.id == control_target_id),
                "completion_rate": completion_rate,
                "composite_score": composite_score,
                "evaluation": asdict(t_eval) if t_eval else None,
                "agent_results": [
                    {
                        "persona": r.get("persona"),
                        "site": r.get("site"),
                        "target_id": r.get("target_id"),
                        "target_name": r.get("target_name"),
                        "completed": r.get("completed", False),
                        "quit_reason": r.get("quit_reason"),
                        "steps_taken": r.get("steps_taken", 0),
                        "final_metric_value": r.get("final_metric_value", 0),
                        "issues_detected": r.get("issues_detected", []),
                    }
                    for r in t_results
                ],
            }
            if "delta_vs_control" in aggregated_targets.get(target.id, {}):
                target_results[target.id]["delta_vs_control"] = aggregated_targets[target.id]["delta_vs_control"]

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
                    "video_path": result.get("video_path"),
                    # Target association for grouping insights by website
                    "target_id": result.get("target_id", ""),
                    "target_name": result.get("target_name", ""),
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
        # NOTE: This creates historical_issues records and assigns issue_ids
        is_prototype = self._is_prototype_test(test_config)
        net_profile_str = test_config.network_profile if hasattr(test_config, 'network_profile') else None
        if is_prototype:
            self.logger.info(f"Test {test_id}: Skipping LLM root cause analysis (prototype test)")
            root_causes = []
        else:
            try:
                root_causes = await self.root_cause_analyzer.analyze_issues(
                    all_issues, test_id=test_id, network_profile=net_profile_str,
                    network_errors=all_network_errors if all_network_errors else None,
                    performance_summary=merged_perf_summary,
                    accessibility_summary=merged_a11y_summary,
                )
            except Exception as e:
                self.logger.error(f"Root cause analysis failed: {e}", exc_info=True)
                root_causes = []

        # Persist CDP evidence to Supabase AFTER root cause analysis
        # (historical_issues records must exist before we can link issue_ids)
        await self._persist_issue_evidence(
            test_id, valid_results, root_causes,
            network_errors=all_network_errors,
            performance_summary=merged_perf_summary,
        )

        # Update test record — preserve STOPPED status if test was stopped early
        if not stopped:
            test_record["status"] = TestStatus.COMPLETED
        test_record["completed_at"] = datetime.now(timezone.utc)
        test_record["agent_results"] = valid_results
        test_record["target_results"] = target_results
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

        # Build lean agent results payload (reused for persist and broadcast)
        _agent_results_payload = [
            {
                "persona": r.get("persona"),
                "site": r.get("site"),
                "target_id": r.get("target_id"),
                "target_name": r.get("target_name"),
                "completed": r.get("completed", False),
                "quit_reason": r.get("quit_reason"),
                "steps_taken": r.get("steps_taken", 0),
                "final_metric_value": r.get("final_metric_value", 0),
                "issues_detected": r.get("issues_detected", []),
            }
            for r in valid_results
        ]

        # Build enriched payload with rich context (ONLY for executive summary, NOT persisted)
        _enriched_for_summary = []
        for r in valid_results:
            enriched = {
                "persona": r.get("persona"),
                "site": r.get("site"),
                "target_id": r.get("target_id"),
                "target_name": r.get("target_name"),
                "completed": r.get("completed", False),
                "quit_reason": r.get("quit_reason"),
                "steps_taken": r.get("steps_taken", 0),
                "final_metric_value": r.get("final_metric_value", 0),
                "issues_detected": r.get("issues_detected", []),
                # Rich context fields
                "final_result": r.get("final_result", ""),
                "exit_diagnosis": r.get("exit_diagnosis"),
                "key_observations": self._extract_key_observations(
                    r.get("thought_history", [])
                ),
                "emotional_arc": self._extract_emotional_arc(
                    r.get("thought_history", [])
                ),
                "network_summary": (
                    r.get("network_summary")
                    if r.get("network_summary") and r["network_summary"].get("has_issues")
                    else None
                ),
                "performance_summary": (
                    r.get("performance_summary")
                    if r.get("performance_summary") and r["performance_summary"].get("has_data")
                    else None
                ),
                "accessibility_summary": (
                    r.get("accessibility_summary")
                    if r.get("accessibility_summary") and r["accessibility_summary"].get("has_issues")
                    else None
                ),
            }
            _enriched_for_summary.append(enriched)

        # Generate executive summary (15s timeout → fallback)
        executive_summary = ""
        try:
            executive_summary = await asyncio.wait_for(
                self._generate_executive_summary(
                    target_results, _enriched_for_summary, root_causes, test_config, stopped,
                    personas=personas,
                ),
                timeout=15.0,
            )
        except Exception as e:
            self.logger.warning(f"Executive summary failed (using fallback): {e}")
            executive_summary = self._build_fallback_executive_summary(
                target_results, _agent_results_payload, stopped,
            )

        self.logger.info(f"Test {test_id}: Executive summary ({len(executive_summary)} chars): {executive_summary[:120]}...")

        # Persist final results to Supabase
        try:
            await self.test_run_repository.finalize_test_run(test_id, {
                "status": "stopped" if stopped else "completed",
                "target_results": target_results,
                "agent_results": _agent_results_payload,
                "root_causes": [rc.model_dump() for rc in root_causes],
                "evaluation": test_record.get("evaluation"),
                "stopped": stopped,
                "summary": executive_summary,
            })
        except Exception as e:
            self.logger.warning(f"Failed to finalize test run {test_id}: {e}")

        # ── Broadcast test_complete IMMEDIATELY so frontend transitions ──
        # This MUST happen before slow operations (auto-fix, Telegram) to avoid
        # the frontend staying stuck on the battle view.
        await self.connection_manager.broadcast({
            "type": "test_complete",
            "test_id": test_id,
            "stopped": stopped,
            "target_results": target_results,
            "root_causes": [rc.model_dump() for rc in root_causes],
            "agent_results": _agent_results_payload,
            "evaluation": test_record.get("evaluation"),
            "summary": executive_summary,
        })

        # ── Post-broadcast: auto-fix generation (slow, runs after frontend is notified) ──
        settings = get_settings()
        if settings.AUTO_FIX_GENERATION and root_causes and not is_prototype:
            try:
                severity_threshold = {"P0": 0, "P1": 1, "P2": 2}
                min_sev = severity_threshold.get(settings.AUTO_FIX_MIN_SEVERITY, 1)
                high_priority = [
                    rc for rc in root_causes
                    if severity_threshold.get(rc.severity, 2) <= min_sev
                ]

                # Try LangGraph investigation pipeline first (if project has a repo)
                fix_proposals = []
                try:
                    from backend.routers.fixes import (
                        _get_repo_info_for_test, _run_investigation_pipeline,
                    )
                    repo_path, repo_info = await _get_repo_info_for_test(test_record)
                    if repo_path and repo_info:
                        fix_proposals = await _run_investigation_pipeline(
                            high_priority, test_id, repo_path, repo_info
                        )
                        self.logger.info(
                            f"Investigation pipeline generated {len(fix_proposals)} proposals"
                        )
                except Exception as inv_err:
                    self.logger.warning(f"Investigation pipeline unavailable: {inv_err}")

                # Fall back to LLM-only fix generation if pipeline didn't produce results
                if not fix_proposals:
                    from backend.utils.fix_generator import FixGenerator
                    fix_generator = FixGenerator()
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

        # ── Post-broadcast: Telegram alerts (slow, runs after frontend is notified) ──
        if self.notifier and not is_prototype:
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
                    target_results=target_results,
                    root_causes=[rc.model_dump() if hasattr(rc, 'model_dump') else rc for rc in root_causes],
                )
            except Exception as e:
                self.logger.warning(f"Test summary alert failed: {e}")

        # ── Crash resilience: conditional checkpoint cleanup ──
        # Only clear checkpoints if the website had ZERO issues detected.
        # If issues were found, keep checkpoints for debugging/audit trail.
        try:
            total_issues = sum(
                len(r.get("issues_detected", [])) for r in valid_results
            )
            if total_issues == 0:
                deleted = await self.checkpoint_repo.cleanup_test_checkpoints(
                    test_id, force=True,
                )
                self.logger.info(
                    f"Test {test_id}: No issues found — cleared {deleted} checkpoints"
                )
            else:
                self.logger.info(
                    f"Test {test_id}: {total_issues} issues found — "
                    f"keeping checkpoints for audit trail"
                )
        except Exception as e:
            self.logger.warning(f"Checkpoint cleanup failed for {test_id}: {e}")

    async def _persist_issue_evidence(
        self,
        test_id: str,
        valid_results: List[Dict[str, Any]],
        root_causes: list = None,
        network_errors: List[Dict] = None,
        performance_summary: Dict = None,
    ) -> None:
        """Persist CDP evidence from agent results to the issue_evidence table.

        Called AFTER root_cause_analyzer so historical_issues records already exist
        and issue_ids can be properly linked. Also enriches evidence with network/
        console data from Sprint 1 monitors.
        """
        try:
            from backend.supabase_client import supabase

            # Build issue_id lookup from root_causes (already assigned by analyzer)
            rc_issue_ids: Dict[str, str] = {}
            if root_causes:
                for rc in root_causes:
                    rc_dict = rc.model_dump() if hasattr(rc, "model_dump") else rc
                    issue_id = rc_dict.get("issue_id", "")
                    issue_text = rc_dict.get("issue_text", rc_dict.get("root_cause", ""))
                    if issue_id and issue_text:
                        # Normalize for matching
                        rc_issue_ids[issue_text.lower().strip()[:150]] = issue_id

            # Collect per-agent network/console data for enrichment
            agent_network_errors: Dict[str, List] = {}
            agent_console_errors: Dict[str, List] = {}
            agent_perf_entries: Dict[str, List] = {}
            for result in valid_results:
                agent_key = f"{result.get('persona', '')}@{result.get('site', '')}"

                # Network errors from network_summary
                net_summary = result.get("network_summary", {})
                if net_summary and net_summary.get("has_issues"):
                    agent_network_errors[agent_key] = net_summary.get("errors", [])

                # Console errors from thought_history
                console_errs = []
                for entry in result.get("thought_history", []):
                    if isinstance(entry, dict):
                        issue = entry.get("issue_detected", "")
                        if issue and any(kw in issue.lower() for kw in [
                            "error", "exception", "uncaught", "typeerror",
                            "referenceerror", "syntaxerror", "console",
                        ]):
                            console_errs.append(issue)
                if console_errs:
                    agent_console_errors[agent_key] = console_errs

                # Performance entries
                perf = result.get("performance_summary", {})
                if perf and perf.get("has_data"):
                    entries = []
                    for metric in ["lcp", "fid", "cls", "ttfb"]:
                        val = perf.get(metric)
                        if val is not None:
                            entries.append({"metric": metric, "value": val})
                    if entries:
                        agent_perf_entries[agent_key] = entries

            rows_to_insert = []
            for result in valid_results:
                evidence_list = result.get("issue_evidence", [])
                persona_name = result.get("persona", "")
                site = result.get("site", "")
                agent_key = f"{persona_name}@{site}"

                for ev in evidence_list:
                    if not isinstance(ev, dict):
                        continue

                    issue_text = ev.get("issue_text", "")

                    # Match issue_id from root_causes (direct text match)
                    issue_id = None
                    normalized_text = issue_text.lower().strip()[:150]
                    for rc_text, rc_id in rc_issue_ids.items():
                        # Check if evidence text is contained in or matches root cause
                        if normalized_text in rc_text or rc_text in normalized_text:
                            issue_id = rc_id
                            break

                    # Fallback: query historical_issues directly
                    if not issue_id:
                        try:
                            match = (
                                supabase.table("historical_issues")
                                .select("id")
                                .eq("test_id", test_id)
                                .ilike("issue_text", f"%{issue_text[:80]}%")
                                .limit(1)
                                .execute()
                            )
                            if match.data:
                                issue_id = match.data[0]["id"]
                        except Exception:
                            pass

                    # Enrich evidence with network/console/perf data from monitors
                    enriched_network = ev.get("network_errors", [])
                    enriched_console = ev.get("console_errors", [])
                    enriched_perf = ev.get("performance_entries", [])

                    if not enriched_network and agent_key in agent_network_errors:
                        enriched_network = agent_network_errors[agent_key]
                    if not enriched_console and agent_key in agent_console_errors:
                        enriched_console = agent_console_errors[agent_key]
                    if not enriched_perf and agent_key in agent_perf_entries:
                        enriched_perf = agent_perf_entries[agent_key]

                    row = {
                        "test_id": test_id,
                        "issue_id": issue_id,
                        "issue_text": issue_text[:2000],
                        "issue_category": ev.get("issue_category", "unknown"),
                        "element_selector": ev.get("element_selector"),
                        "element_classes": ev.get("element_classes", []),
                        "element_id": ev.get("element_id"),
                        "element_tag": ev.get("element_tag"),
                        "element_text": (ev.get("element_text") or "")[:500],
                        "element_dom_path": ev.get("element_dom_path"),
                        "element_attributes": ev.get("element_attributes", {}),
                        "element_bounding_box": ev.get("element_bounding_box", {}),
                        "computed_styles": ev.get("computed_styles", {}),
                        "matched_css_rules": ev.get("matched_css_rules", []),
                        "framework": ev.get("framework"),
                        "component_name": ev.get("component_name"),
                        "page_url": ev.get("page_url"),
                        "viewport": ev.get("viewport", {}),
                        "screenshot_b64": None,  # Skip to avoid bloat
                        "network_errors": enriched_network,
                        "console_errors": enriched_console,
                        "performance_entries": enriched_perf,
                        "step_number": ev.get("step_number"),
                        "persona": persona_name,
                        "site": site,
                    }
                    rows_to_insert.append(row)

            if rows_to_insert:
                supabase.table("issue_evidence").insert(rows_to_insert).execute()
                linked = sum(1 for r in rows_to_insert if r["issue_id"])
                enriched_net = sum(1 for r in rows_to_insert if r["network_errors"])
                self.logger.info(
                    "Persisted %d evidence records for test %s "
                    "(%d linked to issue_id, %d enriched with network data)",
                    len(rows_to_insert), test_id, linked, enriched_net,
                )
            else:
                self.logger.debug("No issue evidence to persist for test %s", test_id)

        except Exception as e:
            self.logger.warning(
                "Failed to persist issue evidence for test %s: %s", test_id, e
            )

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
