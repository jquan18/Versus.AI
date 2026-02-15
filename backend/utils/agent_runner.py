"""
PersonaAgent - Wrapper around browser-use Agent with persona-specific behavior.

Handles:
- Persona system prompt injection
- Real-time streaming via WebSocket
- Metric tracking (frustration, impatience, alarm_level)
- Screenshot capture and thought extraction
- Quit threshold enforcement
- Human-like interaction delays for anti-bot stealth
- Screen recording for bug reproduction
- Actual browser action tracking for reproduction steps
"""
import asyncio
import base64
import io
import logging
import os
import random
import re
import shutil
import time
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Optional, Callable, Dict, Any, List
from browser_use import Agent, Browser

from backend.config import get_settings
from backend.models import Persona, AgentUpdate, AgentThoughtEntry
from backend.utils.persona_prompt_builder import PersonaPromptBuilder
from backend.utils.network_profiles import NetworkProfile
from backend.utils.hybrid_page_context import HybridPageContextExtractor
from backend.utils.persona_state_manager import EmotionalState, PersonaStateManager
from backend.utils.metric_strategies import get_strategy
from backend.utils.mental_faculties import get_faculties_for_archetype
from backend.utils.reflection_loop import ReflectionLoop, ReflectionVerdict
from backend.utils.embedding_memory import EmbeddingMemory
from backend.utils.vision_faculty import VisionFaculty
from backend.utils.knowledge_base import KnowledgeBase
from backend.utils.planning_agent import PlanningAgent
from backend.utils.navigation_controller import NavigationController
from backend.utils.exit_diagnosis import ExitDiagnoser
from backend.utils.mobile_behaviors import MobileBehaviorSimulator
from backend.utils.network_monitor import NetworkMonitor
from backend.utils.performance_monitor import PerformanceMonitor
from backend.utils.accessibility_auditor import AccessibilityAuditor
from backend.utils.completion_verifier import CompletionVerifier
from backend.utils.flow import (
    FlowPersistenceRepository,
    FlowRunRequest,
    PlanningFlow,
    PersonaStateDelta,
    PersonaStateSnapshot,
    StepExecutionRequest,
    StepExecutionResult,
    TaskStateDelta,
    TaskStateSnapshot,
    ToolResult,
)
from backend.utils.flow.stores import EvidenceStore
from backend.utils.cdp_evidence_collector import CDPEvidenceCollector
from backend.utils.checkpoint_repository import CheckpointRepository
from backend.models.issue_evidence import IssueEvidence

class ObservableAgent(Agent):
    """
    Subclass of browser_use.Agent that exposes a callback for step errors.
    This allows us to broadcast LLM parsing failures and other exceptions to the frontend
    instead of failing silently or leaving the UI stuck.
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.register_error_callback: Optional[Callable[[Exception], None]] = None

    async def _handle_step_error(self, error: Exception) -> None:
        # Call original handler (logging + retry logic)
        await super()._handle_step_error(error)

        # Invoke our custom callback to notify frontend
        if self.register_error_callback:
            try:
                if asyncio.iscoroutinefunction(self.register_error_callback):
                    await self.register_error_callback(self, error)
                else:
                    self.register_error_callback(self, error)
            except Exception as e:
                # Don't let callback failure crash the agent
                print(f"Error in register_error_callback: {e}")


# Directory for storing recordings
RECORDINGS_DIR = Path(__file__).parent.parent / "recordings"
RECORDINGS_DIR.mkdir(exist_ok=True)


class PersonaAgent:
    """
    Wrapper around browser-use Agent with persona-specific behavior.

    Manages a single persona testing a single site with real-time streaming.
    """

    def __init__(
        self,
        persona: Persona,
        site_url: str,
        llm,  # LangChain LLM instance
        websocket_callback: Optional[Callable] = None,
        browser_session: Optional[Browser] = None,
        network_profile: Optional[NetworkProfile] = None,
        ai_instruction: Optional[str] = None,
        enable_recording: bool = True,
        test_id: Optional[str] = None,
        viewport: Optional[Dict[str, Any]] = None,
        reflection_semaphore: Optional[asyncio.Semaphore] = None,
        vision_semaphore: Optional[asyncio.Semaphore] = None,
        locale: str = "en-US",
        captcha_solver=None,  # CaptchaSolver instance for real-time solving
        pre_solve_data: Optional[Dict[str, Any]] = None,  # pre-solved cookies/tokens (legacy)
        pre_solve_future: Optional[asyncio.Future] = None,  # non-blocking pre-solve future
        auth_cookies: Optional[List[Dict]] = None,  # Google Auth cookies for CAPTCHA bypass
        notifier=None,  # TelegramNotifier for real-time alerts
        target_id: str = "",  # Multi-target: target ID
        target_name: Optional[str] = None,  # Multi-target: target display name
    ):
        """
        Initialize PersonaAgent.

        Args:
            persona: Persona configuration
            site_url: Target site URL to test
            llm: LangChain LLM instance (ChatGoogle, ChatOpenAI, etc)
            websocket_callback: Async function to broadcast updates
            browser_session: Shared Browser instance (if None, agent creates its own)
            network_profile: Network throttling profile to apply
            ai_instruction: Custom AI instruction override (defaults to signup flow)
            enable_recording: Whether to enable screen recording for bug reproduction
            test_id: Test run identifier for organizing recordings
            captcha_solver: CaptchaSolver instance for real-time CAPTCHA solving
            pre_solve_data: Pre-solved CAPTCHA cookies/tokens (legacy, direct)
            pre_solve_future: Async future from non-blocking pre-solve (waited up to 5s)
            auth_cookies: Pre-extracted Google Auth cookies for CAPTCHA bypass
        """
        self.persona = persona
        # Logger
        self.logger = logging.getLogger(f"{__name__}.{persona.name}")
        self.site_url = site_url
        self.llm = llm
        self.websocket_callback = websocket_callback
        self.browser_session = browser_session
        self.network_profile = network_profile
        self.ai_instruction = ai_instruction
        self.enable_recording = enable_recording
        self.test_id = test_id or datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        self.viewport = viewport or {"width": 393, "height": 852}
        self.locale = locale

        # CAPTCHA handling
        self.captcha_solver = captcha_solver
        self.pre_solve_data = pre_solve_data
        self.pre_solve_future = pre_solve_future
        self.auth_cookies = auth_cookies
        self._captcha_applied = False
        self.notifier = notifier
        self.target_id = target_id
        self.target_name = target_name
        self.ci_project_id: Optional[str] = None  # Set by CI pipeline for visual regression
        self._issue_screenshots: Dict[str, str] = {}  # issue text → base64 screenshot

        # Crash resilience: checkpoint every N steps to Supabase
        self._checkpoint_repo = CheckpointRepository()
        self._checkpoint_interval = 5  # Persist state every 5 steps

        # Mobile behavior simulator (only for mobile viewports)
        self.mobile_simulator: Optional[MobileBehaviorSimulator] = None
        if viewport and viewport.get("width", 1024) < 500:
            self.mobile_simulator = MobileBehaviorSimulator(
                persona_age=persona.age,
                device_width=viewport.get("width", 393),
                device_height=viewport.get("height", 852),
            )

        # Sprint 1: Network/Performance/Accessibility monitors
        self.network_monitor: Optional[NetworkMonitor] = None
        self.performance_monitor: Optional[PerformanceMonitor] = None
        self.accessibility_auditor: Optional[AccessibilityAuditor] = None
        self._monitors_attached = False

        # Tracking state
        self.current_metric_value = 0  # Starts at 0, increases with frustration
        self.step_count = 0
        self.issues_detected = []
        self.issue_evidence: list[IssueEvidence] = []
        self._evidence_collector: CDPEvidenceCollector | None = None
        self._last_issue_index = 0  # Tracks last read position in deduplicated_issues
        self.should_quit = False
        self._throttling_applied = False
        self._flow_managed = False
        self._flow_step_text: Optional[str] = None
        self._flow_agent: Optional[ObservableAgent] = None
        self._captcha_solver_unavailable_logged = False

        # Time requirement enforcement (for instructions like "browse for 2 minutes")
        self._start_time = None  # Set when run() starts
        self._required_duration_seconds = self._extract_time_requirement(ai_instruction) if ai_instruction else None
        # Store thought history WITHOUT screenshots to prevent OOM.
        # Only the current step's screenshot is sent via WebSocket;
        # the frontend accumulates per-step screenshots locally.
        self.thought_history: list[AgentThoughtEntry] = []

        # NEW: Track actual browser actions for reproduction steps
        self.action_history: List[Dict[str, Any]] = []
        self.video_path: Optional[str] = None
        self._recording_dir: Optional[Path] = None

        # Screenshot-based recording: save every Nth screenshot to disk for GIF
        self._screenshot_dir: Optional[Path] = None
        self._screenshot_count: int = 0
        self._screenshot_save_interval: int = 2  # Save every 2nd screenshot

        # Bounded fire-and-forget: max 4 concurrent background tasks per agent
        self._ff_semaphore = asyncio.Semaphore(4)

        # Phase 1: Page context extractor for objective DOM signals
        self.page_context_extractor = HybridPageContextExtractor()
        self._last_page_context = None  # Most recent PageContext (per-step, not accumulated)

        # Phase 2: Persona state manager with injected metric strategy + faculties
        strategy = get_strategy(persona.archetype)
        faculties = get_faculties_for_archetype(persona.archetype, strategy, locale=locale)
        self.state_manager = PersonaStateManager(
            persona_name=persona.name,
            persona_age=persona.age,
            archetype=persona.archetype,
            metric_name=persona.metric_name,
            quit_threshold=persona.quit_threshold,
            traits=persona.traits,
            triggers=persona.triggers,
            strategy=strategy,
            alpha=0.4,
            faculties=faculties,
        )

        # Phase 3: Reflection loop for self-correction
        self.reflection_loop = ReflectionLoop(
            llm=llm,
            reflection_interval=3,
            llm_reflection_interval=6,
            semaphore=reflection_semaphore or asyncio.Semaphore(2),
        )
        self._previous_url: Optional[str] = None

        # Build persona-specific system prompt
        prompt_builder = PersonaPromptBuilder()
        self.system_prompt = prompt_builder.build_prompt(persona)

        # Inject locale-awareness if non-English locale is set
        if locale and locale != "en-US":
            self.system_prompt += (
                f"\n\n[LOCALE TESTING: {locale}]\n"
                f"You are browsing in locale '{locale}'. As you navigate the website:\n"
                f"- Note if the site content is properly localised for this locale.\n"
                f"- Flag any untranslated text, broken layouts from long translations, "
                f"or culturally inappropriate content.\n"
                f"- Report any locale-specific UX issues (e.g., RTL layout issues for Arabic, "
                f"date/currency format mismatches).\n"
            )

        # Add strict JSON output formatting rule (reinforces browser-use's internal instructions)
        self.system_prompt += (
            "\n\n[CRITICAL OUTPUT FORMAT RULE]\n"
            "When responding with structured data, output ONLY valid JSON. "
            "Do NOT include any conversational text, explanations, or commentary before or after the JSON block. "
            "Your thinking and observations should be included within the JSON structure itself, not outside it.\n"
        )

        # Task description for the agent (base task, extended per-step with persona context)
        self._base_task = self._build_task_description()
        self.task = self._base_task



        # SOTA: Shared AsyncOpenAI client for embedding memory, KB, and planning
        _openai_client: Optional[Any] = None
        try:
             from backend.utils.llm_factory import LLMFactory
             _factory = LLMFactory()
             _openai_client = _factory.get_primary_async_client()
             _sota_settings = get_settings()
        except Exception as e:
            self.logger.warning(f"AsyncOpenAI client init failed (non-fatal): {e}")

        # Check if this is a known prototype URL (skip heavy operations)
        from urllib.parse import urlparse as _urlparse
        _PROTOTYPE_PATHS = {"/signin", "/signinbug", "/signinsmall"}
        _parsed_path = _urlparse(site_url).path.rstrip("/")
        self._is_prototype = _parsed_path in _PROTOTYPE_PATHS

        # SOTA 4.1: Embedding-based memory (additive layer)
        self.embedding_memory: Optional[EmbeddingMemory] = None
        if _openai_client and not self._is_prototype:
            try:
                self.embedding_memory = EmbeddingMemory(
                    persona_name=persona.name,
                    test_id=self.test_id,
                    site=site_url,
                    embedding_client=_openai_client,
                    embedding_model=_sota_settings.EMBEDDING_MODEL,
                    scoring_model=_sota_settings.MEMORY_SCORING_MODEL,
                )
                self.logger.info(f"Embedding memory initialized for {persona.name}")
            except Exception as e:
                self.logger.warning(f"Embedding memory init failed (non-fatal): {e}")

        # SOTA 4.3: Vision-based UX analysis (uses shared MaynorAPI client)
        self.vision_faculty: Optional[VisionFaculty] = None
        if _openai_client:
            try:
                _vis_settings = get_settings()
                if _vis_settings.ENABLE_VISION_ANALYSIS:
                    self.vision_faculty = VisionFaculty(
                        openai_client=_openai_client,
                        model=_vis_settings.VISION_MODEL,
                        semaphore=vision_semaphore,
                    )
                    self.logger.info(f"Vision faculty initialized for {persona.name}")
            except Exception as e:
                self.logger.warning(f"Vision faculty init failed (non-fatal): {e}")

        # SOTA 4.6: Per-site knowledge base
        self.knowledge_base: Optional[KnowledgeBase] = None
        if _openai_client and not self._is_prototype:
            try:
                self.knowledge_base = KnowledgeBase(
                    embedding_client=_openai_client,
                    embedding_model=_sota_settings.EMBEDDING_MODEL,
                )
                self.logger.info(f"Knowledge base initialized for {persona.name}")
            except Exception as e:
                self.logger.warning(f"Knowledge base init failed (non-fatal): {e}")

        # SOTA 4.5: Planning agent
        self.planning_agent: Optional[PlanningAgent] = None
        if _openai_client:
            try:
                _plan_settings = get_settings()
                if _plan_settings.ENABLE_PLANNING:
                    self.planning_agent = PlanningAgent(
                        persona_name=persona.name,
                        archetype=persona.archetype,
                        goal=self.ai_instruction or "Complete the signup process",
                        llm_client=_openai_client,
                        model=_plan_settings.PLANNING_MODEL,
                    )
                    self.logger.info(f"Planning agent initialized for {persona.name}")
            except Exception as e:
                self.logger.warning(f"Planning agent init failed (non-fatal): {e}")

        # SOTA 4.7: Navigation controller (experimental, default OFF)
        self.navigation_controller: Optional[NavigationController] = None
        try:
            settings_for_nav = get_settings()
            if settings_for_nav.ENABLE_NAVIGATION_CONTROL:
                self.navigation_controller = NavigationController()
                self.logger.info(f"Navigation controller initialized for {persona.name}")
        except Exception as e:
            self.logger.warning(f"Navigation controller init failed (non-fatal): {e}")

        # Create Gemini fallback LLM for when primary LLM is rate-limited
        self.fallback_llm = self._create_fallback_llm()

    def _extract_time_requirement(self, instruction: str) -> Optional[int]:
        """
        Extract time requirement from instruction (e.g., "browse for 2 minutes").

        Returns:
            Number of seconds required, or None if no time requirement found
        """
        if not instruction:
            return None

        import re
        instruction_lower = instruction.lower()

        # Match patterns like "2 minutes", "5 mins", "30 seconds", "1 minute"
        minute_match = re.search(r'(\d+)\s*(minute|minutes|mins?)', instruction_lower)
        second_match = re.search(r'(\d+)\s*(second|seconds|secs?)', instruction_lower)

        if minute_match:
            minutes = int(minute_match.group(1))
            self.logger.info(f"Detected time requirement: {minutes} minutes ({minutes * 60} seconds)")
            return minutes * 60
        elif second_match:
            seconds = int(second_match.group(1))
            self.logger.info(f"Detected time requirement: {seconds} seconds")
            return seconds

        return None

    def _create_fallback_llm(self):
        """Create fallback LLM for when primary LLM fails.

        Fallback chain: Official OpenAI <-> MaynorAPI (whichever is not primary).
        """
        try:
            from browser_use import ChatOpenAI
            settings = get_settings()

            # If primary is using Maynor, fallback to official OpenAI
            primary_base = getattr(self.llm, 'openai_api_base', '') or ''
            if 'maynor' in primary_base.lower():
                openai_key = settings.get_openai_api_key()
                if openai_key:
                    self.logger.info("Official OpenAI fallback LLM configured")
                    return ChatOpenAI(
                        model="gpt-4.1-mini",
                        api_key=openai_key,
                        base_url="https://api.openai.com/v1",
                        temperature=0.7
                    )
            else:
                # Primary is official OpenAI — fallback to Maynor
                maynor_key = settings.get_maynor_api_key()
                if maynor_key:
                    self.logger.info("MaynorAPI fallback LLM configured")
                    return ChatOpenAI(
                        model=settings.DEFAULT_LLM_MODEL,
                        api_key=maynor_key,
                        base_url=settings.MAYNOR_BASE_URL + "/v1",
                        temperature=0.7
                    )
        except Exception as e:
            self.logger.warning(f"Failed to create fallback LLM: {e}")

        return None

    def _build_task_description(self) -> str:
        """
        Build task description for browser-use Agent.

        Returns:
            Task string with persona context and goal
        """
        # Use custom instruction if provided, otherwise default to signup flow
        if self.ai_instruction:
            goal_text = self.ai_instruction
        else:
            goal_text = "Complete the signup process"

        # Cap traits and triggers to control prompt size
        traits = self.persona.traits[:500] if self.persona.traits else ""
        triggers_text = ", ".join(self.persona.triggers)[:300]

        return f"""
You are {self.persona.name}, a {self.persona.age}-year-old user at {self.site_url}.

=== YOUR MISSION (MUST FOLLOW EXACTLY) ===
{goal_text}

You MUST follow every part of the above mission precisely. If the mission says to spend
a certain amount of time, you MUST do so. If it says to visit specific pages, do so.
If it asks you to click specific links or browse specific sections, you MUST complete
those exact requirements. Do NOT skip or rush any part of the instructions.

=== PERSONA CONTEXT ===
Your traits: {traits}
Your triggers (things that frustrate you): {triggers_text}

=== BEHAVIOR RULES ===
1. THINK OUT LOUD at every step. Describe what you see, what you feel, what frustrates you.
2. Provide CONCRETE OBSERVATIONS: mention specific page load times, text sizes, click counts,
   and any measurable UX details. For example:
   - "The page took approximately 3 seconds to load"
   - "The text appears to be about 12px, which is too small for me"
   - "I had to click 4 times to reach this page"
   - "This button is hard to see because of poor contrast"
3. Stay in character. React emotionally to UX issues based on your persona.
4. If the mission includes a time requirement (e.g., "browse for 2 minutes"), you MUST
   spend that time observing, scrolling, clicking around, and commenting on what you see
   before moving on to the next part of the mission.
5. Do NOT just describe your actions — describe your EXPERIENCE and FEELINGS about the page.
6. If you notice any dead ends, broken links, confusing navigation, or UX issues, report them
   specifically and explain why they frustrated you.

Start by navigating to {self.site_url}.

CRITICAL BROWSER INTERACTION RULES:
1. NEVER use the 'dropdown_options' action. Most modern websites use custom dropdown components
   (divs, buttons, spans) that are NOT standard HTML <select> elements. Instead:
   - Click the dropdown element to open it
   - Wait briefly for options to appear
   - Then click the desired option directly
   - If you can't find dropdown options, try using 'find_elements' to locate them
2. Cloudflare challenges and CAPTCHAs are handled automatically in the background by
   a multi-provider solving system. If you see a Cloudflare challenge page or CAPTCHA,
   WAIT PATIENTLY for up to 60 seconds — the system is solving it for you. Do NOT call 'done'
   or report it as a blocker unless you have waited at least 60 seconds and the page still
   has not changed. After 60 seconds of no progress, try refreshing the page once and wait
   another 30 seconds. Only if still blocked after ~90 seconds total should you report it.
3. Do NOT search on external search engines for alternative links.
4. Do NOT attempt to manually solve CAPTCHAs yourself. The system handles them automatically.
   Do NOT click on CAPTCHA widgets, checkboxes, or "Verify you are human" buttons — the
   background solver handles this. Just wait for the page to advance.
5. Use 'click' actions to interact with form elements. If an element doesn't respond,
   try 'evaluate' with JavaScript to click it directly.
6. If the SAME action fails twice in a row, do NOT retry it a third time. Move on to a
   different action or element.
"""

    async def _on_step_start(self, agent: Agent):
        """Hook called before each step's LLM call.

        Injects dynamic persona context (emotional state, progress, metric
        instruction) into the agent's task so the LLM sees updated framing.
        Updates agent.message_manager.task which is read at create_state_messages().
        """
        try:
            # Enforce time requirement if specified (e.g., "browse for 2 minutes")
            if self._required_duration_seconds and self._start_time:
                import time
                elapsed = time.time() - self._start_time
                remaining = self._required_duration_seconds - elapsed

                if remaining > 0 and self.step_count > 0:
                    # Still need more time - inject reminder into task context
                    time_reminder = (
                        f"\n\n[TIME REQUIREMENT ENFORCEMENT]\n"
                        f"You have spent {int(elapsed)} seconds so far. "
                        f"You MUST continue for at least {int(remaining)} more seconds before completing the mission. "
                        f"Keep browsing, scrolling, clicking, and observing the page. "
                        f"Do NOT call 'done' until you have met the full time requirement.\n"
                    )
                    # Prepend to task so agent sees it immediately
                    agent.message_manager.task = time_reminder + agent.message_manager.task
                elif remaining <= 0 and self.step_count > 0:
                    self.logger.info(f"Time requirement met: {int(elapsed)}s elapsed (required: {self._required_duration_seconds}s)")


            settings = get_settings()
            if settings.ENABLE_STATE_MANAGER and self.step_count > 0:
                persona_ctx = self.state_manager.generate_persona_context()

                # SOTA 4.1 + 4.6: Retrieve memories and knowledge in parallel
                memory_ctx = ""
                kb_ctx = ""

                # Build coroutines for parallel retrieval
                memory_coro = None
                kb_coro = None

                if self.embedding_memory and self.step_count > 1:
                    query = f"Step {self.step_count} navigating {self.site_url}"
                    if self._last_page_context:
                        query = f"{query} on page: {self._last_page_context.url}"
                    memory_coro = self.embedding_memory.retrieve(query, k=3)

                current_url = self._previous_url or self.site_url
                if self.knowledge_base and self.step_count > 0:
                    kb_coro = self.knowledge_base.get_relevant_knowledge(
                        current_url, self._base_task[:200]
                    )

                # Run both retrievals in parallel (return_exceptions=True so one
                # failure doesn't cancel the other)
                if memory_coro and kb_coro:
                    results = await asyncio.gather(memory_coro, kb_coro, return_exceptions=True)
                    memories = results[0] if not isinstance(results[0], Exception) else []
                    kb_entries = results[1] if not isinstance(results[1], Exception) else []
                    if isinstance(results[0], Exception):
                        self.logger.warning(f"Memory retrieval failed: {results[0]}")
                    if isinstance(results[1], Exception):
                        self.logger.warning(f"Knowledge retrieval failed: {results[1]}")
                elif memory_coro:
                    try:
                        memories = await memory_coro
                    except Exception as e:
                        memories = []
                        self.logger.warning(f"Memory retrieval failed: {e}")
                    kb_entries = []
                elif kb_coro:
                    memories = []
                    try:
                        kb_entries = await kb_coro
                    except Exception as e:
                        kb_entries = []
                        self.logger.warning(f"Knowledge retrieval failed: {e}")
                else:
                    memories = []
                    kb_entries = []

                if memories:
                    memory_ctx = self.embedding_memory.format_memories_for_prompt(memories)
                if kb_entries:
                    kb_ctx = self.knowledge_base.format_knowledge_for_prompt(kb_entries)

                # SOTA 4.5: Planning — generate/inject plan.
                # Split-brain prevention: disabled in flow-managed mode.
                plan_ctx = ""
                if self.planning_agent and not self._flow_managed:
                    try:
                        if self.planning_agent.should_replan(self.step_count):
                            progress = self.state_manager.get_compressed_progress()
                            await self.planning_agent.generate_plan(
                                step=self.step_count,
                                current_url=self._previous_url or self.site_url,
                                progress_summary=progress,
                                kb_context=kb_ctx,
                            )
                        plan_ctx = self.planning_agent.format_plan_for_prompt()
                    except Exception as e:
                        self.logger.warning(f"Planning failed: {e}")

                # Cap each context section to control prompt token budget
                if memory_ctx and len(memory_ctx) > 800:
                    memory_ctx = memory_ctx[:800]
                if kb_ctx and len(kb_ctx) > 400:
                    kb_ctx = kb_ctx[:400]
                if plan_ctx and len(plan_ctx) > 300:
                    plan_ctx = plan_ctx[:300]

                parts = [self._base_task]
                if self._flow_managed and self._flow_step_text:
                    parts.append(
                        f"--- Flow Step Directive ---\n"
                        f"Execute this bounded step now: {self._flow_step_text}\n"
                        f"Do not replan globally. Follow this step and report outcome."
                    )
                if memory_ctx:
                    parts.append(memory_ctx)
                if kb_ctx:
                    parts.append(kb_ctx)
                if plan_ctx:
                    parts.append(plan_ctx)
                parts.append(
                    f"--- Current Persona State (Step {self.step_count}) ---\n"
                    f"{persona_ctx}"
                )
                assembled = "\n\n".join(parts)
                if len(assembled) > 12000:
                    self.logger.warning(f"Task context exceeds budget: {len(assembled)} chars")
                agent.message_manager.task = assembled
            else:
                agent.message_manager.task = self._base_task
        except Exception as e:
            self.logger.warning(f"Step start persona context injection failed: {e}")

    async def _on_step_end(self, agent: Agent):
        """
        Hook called after each browser action.

        Captures state, takes screenshot, extracts thought, streams update,
        and adds human-like random delays between steps.

        IMPORTANT: This callback MUST NOT raise exceptions — doing so would
        crash browser-use's internal event loop and kill the agent silently.
        """
        try:
            await self._on_step_end_impl(agent)
        except Exception as e:
            self.logger.error(f"Step {self.step_count} callback error: {e}", exc_info=True)

    async def _on_step_error(self, agent: Agent, error: Exception):
        """Callback for when a step fails (e.g., LLM validation error)."""
        self.logger.error(f"Step {self.step_count} failed with error: {error}")
        self._log_flow_diagnostic(
            "on_step_error_callback",
            error_type=type(error).__name__,
            error_message=str(error),
            consecutive_failures=int(getattr(getattr(agent, "state", None), "consecutive_failures", 0)),
            extracted_step_error=self._extract_agent_step_error(agent),
        )

        # Broadcast error update to frontend so it doesn't get stuck
        try:
            # Create a synthetic thought entry for the error
            await self._broadcast_update(
                agent=agent,
                current_url=self._previous_url or self.site_url,
                thought=f"Error encountered: {str(error)}",
                evaluation="Error",
                memory="Error encountered",
                next_goal="Retry step",
                action_text="Error",
                screenshot_b64="", # Skip screenshot for error
                issue_detected=f"Agent Error: {str(error)}",
                emotional_state=EmotionalState.FRUSTRATED,
                parsed_metric=self.current_metric_value
            )
        except Exception as e:
            self.logger.error(f"Failed to broadcast error update: {e}")
            self._log_flow_diagnostic(
                "on_step_error_broadcast_failed",
                error_type=type(e).__name__,
                error_message=str(e),
                step_count=self.step_count,
            )


    # ── Pipeline Stage: Capture browser state ──

    async def _capture_browser_state(self, agent: Agent) -> dict:
        """Stage 1: Capture URL, thought, action, and screenshot from browser.

        Returns dict with keys: state, current_url, thought, evaluation,
        memory, next_goal, action_text, screenshot_b64.
        """
        # Get browser state (without screenshot for stability in CDP-attached Chrome)
        # Screenshot capture has shown intermittent watchdog timeouts in this environment.
        state = None
        current_url = self.site_url
        state_error_message: Optional[str] = None
        try:
            state = await asyncio.wait_for(
                agent.browser_session.get_browser_state_summary(include_screenshot=False),
                timeout=10.0,
            )
            if state:
                current_url = state.url or self.site_url
        except asyncio.TimeoutError:
            self.logger.warning("Browser state timed out (10s) — retrying")
            try:
                state = await asyncio.wait_for(
                    agent.browser_session.get_browser_state_summary(include_screenshot=False),
                    timeout=5.0,
                )
                if state:
                    current_url = state.url or self.site_url
            except Exception as e2:
                self.logger.warning(f"Browser state retry also failed: {e2}")
                state_error_message = str(e2)
        except Exception as e:
            self.logger.warning(f"Failed to get browser state: {e}")
            state_error_message = str(e)

        # If we're accidentally at the footer (common on heavy / bot-protected competitor sites),
        # scroll back to the top so the agent can actually see the signup form.
        # This is intentionally heuristic and only triggers when we are far down the page AND
        # the likely signup inputs are not currently visible in the viewport.
        try:
            await self._maybe_scroll_to_top_if_stuck(agent, current_url)
        except Exception as e:
            self.logger.debug(f"Step {self.step_count}: Scroll-to-top heuristic skipped: {e}")

        # Extract thought from agent's last reasoning
        thought = "Processing..."
        evaluation = ""
        memory = ""
        next_goal = ""
        action_text = ""
        if agent.history and agent.history.model_thoughts():
            thoughts = agent.history.model_thoughts()
            if thoughts:
                last_thought = thoughts[-1]
                if hasattr(last_thought, 'thinking'):
                    thought = last_thought.thinking or ""
                if hasattr(last_thought, 'evaluation'):
                    evaluation = last_thought.evaluation or ""
                elif hasattr(last_thought, 'eval'):
                    evaluation = last_thought.eval or ""
                if hasattr(last_thought, 'memory'):
                    memory = last_thought.memory or ""
                if hasattr(last_thought, 'next_goal'):
                    next_goal = last_thought.next_goal or ""
                    if not thought:
                        thought = next_goal

        # Extract last action text
        if agent.history and agent.history.model_actions():
            actions = agent.history.model_actions()
            if actions:
                last_actions = actions[-1]
                if last_actions:
                    try:
                        action_text = str(last_actions[0]) if last_actions else ""
                    except Exception:
                        action_text = ""

        # Track this action for reproduction steps
        if action_text:
            self.action_history.append({
                "step": self.step_count,
                "action": action_text,
                "url": current_url,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "thought": thought if thought else ""
            })

        # Capture & resize screenshot (resize immediately to keep memory low)
        screenshot_b64 = ""
        try:
            if state and state.screenshot:
                ss = state.screenshot
                if not ss.startswith("data:image"):
                    ss = f"data:image/png;base64,{ss}"
                screenshot_b64 = await asyncio.to_thread(self._resize_screenshot, ss)
                self.logger.info(f"Step {self.step_count}: Screenshot captured ({len(screenshot_b64)} chars after resize)")
        except Exception as e:
            self.logger.warning(f"Step {self.step_count}: Failed to get screenshot from state: {e}")

        if not screenshot_b64 and not self._is_fatal_browser_error(state_error_message):
            try:
                if agent.browser_session:
                    raw_bytes = await asyncio.wait_for(
                        agent.browser_session.take_screenshot(),
                        timeout=8.0,
                    )
                    if raw_bytes:
                        b64_str = base64.b64encode(raw_bytes).decode('utf-8')
                        raw_data_uri = f"data:image/png;base64,{b64_str}"
                        screenshot_b64 = await asyncio.to_thread(self._resize_screenshot, raw_data_uri)
                        del raw_bytes, b64_str, raw_data_uri
            except asyncio.TimeoutError:
                self.logger.warning(f"Step {self.step_count}: Screenshot fallback timed out (8s)")
            except Exception as e:
                if self._is_fatal_browser_error(str(e)):
                    self.logger.debug(
                        f"Step {self.step_count}: Screenshot fallback skipped due to unavailable browser session: {e}"
                    )
                else:
                    self.logger.warning(f"Step {self.step_count}: Screenshot fallback error: {e}")

        return {
            "state": state,
            "current_url": current_url,
            "thought": thought if thought else "",
            "evaluation": evaluation,
            "memory": memory,
            "next_goal": next_goal,
            "action_text": action_text,
            "screenshot_b64": screenshot_b64,
        }

        async def _maybe_scroll_to_top_if_stuck(self, agent: Agent, current_url: str) -> None:
                """Heuristic to avoid AFK loops when competitor page opens at the footer.

                Some competitor sites can load/scoll to the bottom (cookie banners, locale scripts,
                focus jumps, etc.). If the agent keeps issuing `scroll` actions, browser-use defaults
                to scrolling DOWN, which makes it worse.

                We detect a "footer-like" situation (scrolled far down, while signup inputs exist but
                are not in the current viewport) and force `window.scrollTo(0, 0)`.
                """
                if not agent.browser_session:
                        return
                if not current_url or current_url == "about:blank":
                        return

                page = await agent.browser_session.get_current_page()
                if not page:
                        return

                js = """
() => {
    const scrollY = window.scrollY || document.documentElement.scrollTop || document.body.scrollTop || 0;
    const innerHeight = window.innerHeight || 0;
    const scrollHeight = document.documentElement?.scrollHeight || document.body?.scrollHeight || 0;

    const selectors = [
        'input[type="email"]',
        'input[name*="email" i]',
        'input[placeholder*="email" i]',
        'input[type="password"]',
        'input[type="tel"]',
        'input[name*="phone" i]',
        'input[placeholder*="phone" i]',
        'form input'
    ];

    let el = null;
    for (const sel of selectors) {
        el = document.querySelector(sel);
        if (el) break;
    }

    let inViewport = false;
    if (el && el.getBoundingClientRect) {
        const r = el.getBoundingClientRect();
        inViewport = r.bottom > 0 && r.top < (window.innerHeight || 0);
    }

    const nearBottom = (scrollY + innerHeight) >= (scrollHeight - 200);
    const farDown = scrollY > Math.max(1200, innerHeight * 1.5);

    return {
        scrollY,
        innerHeight,
        scrollHeight,
        farDown,
        nearBottom,
        candidateFound: Boolean(el),
        candidateInViewport: inViewport,
    };
}
                """

                info = await page.evaluate(js)
                if not isinstance(info, dict):
                        return

                far_down = bool(info.get("farDown"))
                near_bottom = bool(info.get("nearBottom"))
                candidate_found = bool(info.get("candidateFound"))
                candidate_in_view = bool(info.get("candidateInViewport"))

                # Trigger when we're far down (or near bottom) AND inputs exist but aren't visible.
                if (far_down or near_bottom) and candidate_found and not candidate_in_view:
                        await page.evaluate("() => window.scrollTo(0, 0)")
                        await asyncio.sleep(0.5)
                        self.logger.info(
                                f"Step {self.step_count}: Auto-scrolled to top (stuck at footer). url={current_url} info={info}"
                        )

    # ── Pipeline Stage: Extract page context ──

    async def _extract_page_context(self, agent: Agent, screenshot_b64: str, settings, current_url: str = "", current_title: str = "") -> None:
        """Stage 2 (Phase 1): Extract DOM + performance + security signals."""
        self._last_page_context = None
        if not settings.ENABLE_PAGE_CONTEXT:
            return
        try:
            if agent.browser_session:
                page = await agent.browser_session.get_current_page()
                if page:
                    self._last_page_context = await self.page_context_extractor.extract(
                        page, screenshot_b64,
                        url=current_url,
                        title=current_title,
                    )
                    self.logger.debug(
                        f"Step {self.step_count}: PageContext extracted "
                        f"({len(self._last_page_context.form_fields)} fields, "
                        f"{len(self._last_page_context.buttons)} buttons)"
                    )
        except Exception as e:
            self.logger.warning(f"Step {self.step_count}: PageContext extraction failed: {e}")

    # ── Pipeline Stage: Update metrics ──

    def _update_metrics(
        self, thought: str, action_text: str, current_url: str, settings
    ) -> tuple[Optional[str], Optional[EmotionalState], Optional[int]]:
        """Stage 3 (Phase 2): Blend objective + subjective metrics, detect issues.

        Returns (issue_detected, emotional_state, parsed_metric).
        """
        issue_detected = None
        emotional_state = None
        parsed_metric = self._parse_metric_from_thought(thought)

        if settings.ENABLE_STATE_MANAGER and self._last_page_context:
            metric_int, emotional_state, state_issue = self.state_manager.update_state(
                step=self.step_count,
                page_context=self._last_page_context,
                agent_thought=thought,
                subjective_metric=parsed_metric,
                action_taken=action_text,
            )
            self.current_metric_value = metric_int

            # Read deduplicated issues from faculty state (US-006)
            deduped = self.state_manager._faculty_state.get("deduplicated_issues", [])
            new_issues = deduped[self._last_issue_index:]
            if new_issues:
                self.issues_detected.extend(new_issues)
                self._last_issue_index = len(deduped)
                issue_detected = new_issues[0]
            elif state_issue:
                # Fallback if no faculties are active
                issue_detected = state_issue
                self.issues_detected.append(state_issue)

            self.logger.info(
                f"Step {self.step_count}: Blended metric={metric_int}/10, "
                f"state={emotional_state.value}, "
                f"obj={self.state_manager.last_objective_metric:.1f}"
            )
        else:
            # Fallback to old behavior when PageContext unavailable
            if parsed_metric is not None:
                self.current_metric_value = parsed_metric
                self.logger.info(
                    f"Step {self.step_count}: Parsed {self.persona.metric_name} = "
                    f"{parsed_metric}/10 from thought (fallback)"
                )

            trigger_result = self._check_triggers(thought, current_url)
            if trigger_result:
                issue_detected, is_terminal = trigger_result if isinstance(trigger_result, tuple) else (trigger_result, False)

                if is_terminal:
                    self.current_metric_value = max(self.current_metric_value, 8)
                    self.logger.info(f"Terminal expression detected: metric set to {self.current_metric_value}/10")
                else:
                    trigger_value = min(10, self.current_metric_value + 1)
                    if trigger_value > self.current_metric_value:
                        self.current_metric_value = trigger_value

                self.issues_detected.append(issue_detected)

        return issue_detected, emotional_state, parsed_metric

    # ── Evidence collection helpers ──

    def _get_issue_selector(self, issue_text: str) -> str:
        """Extract a CSS selector from issue context. Falls back to body."""
        if hasattr(self, 'accessibility_auditor') and self.accessibility_auditor:
            for v in self.accessibility_auditor.get_all_violations():
                if v.get("description", "") in issue_text or issue_text in v.get("description", ""):
                    return v.get("first_selector", "body")
        if self.state_manager:
            fs = self.state_manager._faculty_state
            for key in ("last_selector", "problematic_element"):
                if key in fs:
                    return fs[key]
        return "body"

    async def _collect_evidence_for_issues(
        self, new_issue_texts: list[str], current_url: str
    ) -> None:
        """Collect CDP evidence for a batch of newly detected issues."""
        if not self._evidence_collector or not new_issue_texts:
            return
        for issue_text in new_issue_texts:
            try:
                screenshot_b64 = ""
                if hasattr(self, '_issue_screenshots') and self._issue_screenshots:
                    screenshot_b64 = self._issue_screenshots.get(issue_text, "")
                step_number = self.step_count if hasattr(self, 'step_count') else 0
                evidence = await self._evidence_collector.collect_element_evidence(
                    issue_text=issue_text,
                    element_selector=self._get_issue_selector(issue_text),
                    page_url=current_url or "",
                    step_number=step_number,
                    screenshot_b64=screenshot_b64,
                )
                self.issue_evidence.append(evidence)
            except Exception as e:
                self.logger.warning(f"Evidence collection failed for issue: {e}")

    # ── Pipeline Stage: Run reflection ──

    async def _run_reflection(
        self, agent: Agent, current_url: str, thought: str, parsed_metric: Optional[int], settings
    ) -> None:
        """Stage 4 (Phase 3): Self-correction via rule-based + LLM reflection."""
        if not settings.ENABLE_REFLECTION:
            return
        try:
            action_succeeded = self._infer_action_success(agent, current_url)
            obj_metric = self.state_manager.last_objective_metric if self._last_page_context else 0.0
            subj_metric = float(parsed_metric) if parsed_metric is not None else float(self.current_metric_value)

            if self.reflection_loop.should_reflect(
                self.step_count, current_url, action_succeeded, obj_metric, subj_metric
            ):
                reflection_result = await self.reflection_loop.reflect(
                    self.step_count, self.state_manager, self._last_page_context,
                    self.action_history[-5:], thought, obj_metric, subj_metric
                )
                self._handle_reflection_verdict(reflection_result)
        except Exception as e:
            self.logger.warning(f"Step {self.step_count}: Reflection failed: {e}")

    # ── Crash resilience: periodic checkpoint ──

    async def _persist_checkpoint(self, *, on_error: str = None) -> None:
        """Persist current agent state to agent_checkpoints table.

        Called every ``_checkpoint_interval`` steps and on crash.  Runs as
        fire-and-forget so checkpoint failures never block the agent.
        """
        try:
            emotional = self.state_manager.emotional_state
            await self._checkpoint_repo.upsert_checkpoint(
                test_id=self.test_id,
                persona=self.persona.name,
                site=self.site_url,
                step_number=self.step_count,
                status="crashed" if on_error else "running",
                thought_history=[e.model_dump() for e in self.thought_history],
                action_history=self.action_history,
                issues_detected=self.issues_detected,
                issue_evidence=[e.to_dict() for e in self.issue_evidence],
                current_metric_value=self.current_metric_value,
                emotional_state=emotional.value if hasattr(emotional, "value") else str(emotional),
                network_summary=self.network_monitor.get_summary() if self.network_monitor else None,
                performance_summary=self.performance_monitor.get_summary() if self.performance_monitor else None,
                accessibility_summary=self.accessibility_auditor.get_summary() if self.accessibility_auditor else None,
                last_error=on_error,
            )
        except Exception as e:
            self.logger.warning(f"Checkpoint persist failed (non-fatal): {e}")

    # ── Pipeline Stage: Broadcast update ──

    async def _broadcast_update(
        self, agent: Agent, current_url: str, thought: str, evaluation: str,
        memory: str, next_goal: str, action_text: str, screenshot_b64: str,
        issue_detected: Optional[str], emotional_state, parsed_metric: Optional[int],
    ) -> None:
        """Stage 5: Record thought history + stream WebSocket update."""
        step_number = max(1, self.step_count)

        # Check quit threshold
        if self.current_metric_value >= self.persona.quit_threshold:
            self.should_quit = True
            try:
                agent.pause()
            except (UnicodeEncodeError, OSError):
                pass  # Windows cp1252 can't print emoji from browser_use

        # Accumulate thought history entry WITHOUT screenshot (prevents OOM)
        thought_entry = AgentThoughtEntry(
            step_number=step_number,
            timestamp=datetime.now(timezone.utc).isoformat(),
            current_url=current_url,
            thought=thought or "",
            evaluation=evaluation,
            memory=memory,
            next_goal=next_goal,
            action=action_text,
            metric_value=self.current_metric_value,
            issue_detected=issue_detected,
            screenshot="",  # Do NOT store screenshots in memory
            emotional_state=emotional_state.value if emotional_state else None,
        )
        self.thought_history.append(thought_entry)

        # Crash resilience: persist checkpoint every N steps (fire-and-forget)
        if step_number % self._checkpoint_interval == 0 or issue_detected:
            asyncio.create_task(self._persist_checkpoint())

        # Stream update via WebSocket
        if self.websocket_callback:
            try:
                update = AgentUpdate(
                    persona=self.persona.name,
                    site=self.site_url,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    current_url=current_url,
                    screenshot=screenshot_b64,
                    thought=thought or "",
                    metric_value=self.current_metric_value,
                    metric_name=self.persona.metric_name,
                    issue_detected=issue_detected,
                    step_number=step_number,
                    thought_history=[e.model_dump() for e in self.thought_history],
                    emotional_state=emotional_state.value if emotional_state else None,
                    compressed_progress=self.state_manager.get_compressed_progress() if self._last_page_context else None,
                    objective_metric=self.state_manager.last_objective_metric if self._last_page_context else None,
                    target_id=self.target_id,
                    target_name=self.target_name,
                )
                await self.websocket_callback(update.model_dump())
            except Exception as e:
                self.logger.error(f"Step {self.step_count}: WebSocket broadcast error: {e}")

        # Send real-time alert when issue detected (skip for prototype URLs)
        if issue_detected and self.notifier and not self._is_prototype:
            try:
                asyncio.create_task(
                    self.notifier.send_realtime_issue(
                        persona_name=self.persona.name,
                        site_url=self.site_url,
                        issue=issue_detected,
                        step=self.step_count,
                        screenshot_b64=screenshot_b64 if screenshot_b64 else None,
                        emotional_state=emotional_state.value if emotional_state else None,
                        metric_value=self.current_metric_value,
                    )
                )
            except Exception as e:
                self.logger.debug(f"Real-time alert failed: {e}")

        # Save screenshot for this issue before it gets freed (for post-test alerts)
        if issue_detected and screenshot_b64:
            self._issue_screenshots[issue_detected] = screenshot_b64

        # Visual regression check (CI mode only, every 3rd step to limit storage)
        if self.ci_project_id and screenshot_b64 and self.step_count % 3 == 1:
            try:
                from backend.utils.visual_regression import check_and_compare
                vr_diff = await check_and_compare(
                    project_id=self.ci_project_id,
                    persona_name=self.persona.name,
                    step_number=self.step_count,
                    current_screenshot_b64=screenshot_b64,
                    page_url=current_url,
                )
                if vr_diff and vr_diff.has_regression:
                    self.issues_detected.append(
                        f"Visual regression at step {self.step_count} "
                        f"(distance={vr_diff.hamming_distance}): {current_url}"
                    )
            except Exception as e:
                self.logger.debug(f"Visual regression check failed: {e}")

        # Save screenshot to disk for GIF stitching (before freeing memory)
        if self.enable_recording and screenshot_b64:
            self._save_screenshot_to_disk(screenshot_b64)

        # Explicitly free the screenshot string now that it's been sent
        del screenshot_b64

    # ── Bounded fire-and-forget helper ──

    async def _bounded_fire_and_forget(self, coro):
        """Run a coroutine with backpressure to prevent unbounded task accumulation."""
        async with self._ff_semaphore:
            try:
                await coro
            except Exception as e:
                self.logger.warning(f"Background task failed: {e}")

    # ── Main pipeline orchestrator ──

    async def _on_step_end_impl(self, agent: Agent):
        """Step-end pipeline: capture -> extract -> metrics -> reflect -> broadcast.

        Each stage is independently error-isolated so that a failure in one
        stage (e.g. metrics) doesn't prevent later stages (e.g. broadcast)
        from running. Stage 5 (broadcast) always fires.
        """
        self.step_count += 1

        # Human-like random delay between actions (anti-bot)
        delay = random.uniform(0.8, 2.5)
        self.logger.debug(f"Step {self.step_count}: Anti-bot delay {delay:.1f}s")
        await asyncio.sleep(delay)

        # Simulate human-like mouse movement via CDP
        await self._simulate_mouse_movement(agent)

        # Mobile fumble: accidental scroll simulation
        if self.mobile_simulator:
            try:
                page = await agent.browser_session.get_current_page()
                if page:
                    await self.mobile_simulator.simulate_accidental_scroll(page)
            except Exception as e:
                self.logger.debug(f"Mobile scroll simulation skipped: {e}")

        # Apply network throttling on first step (browser is now started)
        if not self._throttling_applied and self.network_profile and self.browser_session:
            self._throttling_applied = True
            await self._apply_network_throttling(agent)

        # Apply auth + pre-solve cookies on first step
        if self.step_count == 1:
            await self._apply_startup_cookies(agent)

        # Attach Sprint 1 monitors on first step (browser is now available)
        if not self._monitors_attached:
            self._monitors_attached = True
            await self._attach_monitors(agent)

        settings = get_settings()

        # Stage 1: Capture browser state (has internal error handling)
        ctx = await self._capture_browser_state(agent)

        # CAPTCHA check: Detect and solve CAPTCHAs in real-time
        # CRITICAL: Always run CAPTCHA check if solver available, even if state capture failed
        if self.captcha_solver:
            current_url = ctx.get('current_url', '?')
            self.logger.info(f"Step {self.step_count}: === CAPTCHA CHECK START === URL: {current_url}")
            await self._handle_runtime_captcha(agent, ctx)
            self.logger.info(f"Step {self.step_count}: === CAPTCHA CHECK END ===")
        else:
            if not self._captcha_solver_unavailable_logged:
                self._captcha_solver_unavailable_logged = True
                self.logger.info(
                    "CAPTCHA solver not configured; runtime CAPTCHA checks are disabled for this agent"
                )

        # Stage 2: Extract page context (Phase 1) — pass pre-fetched URL/title to avoid redundant evaluate()
        try:
            ctx_title = ""
            if ctx["state"] and hasattr(ctx["state"], "title"):
                ctx_title = ctx["state"].title or ""
            await self._extract_page_context(
                agent, ctx["screenshot_b64"], settings,
                current_url=ctx["current_url"],
                current_title=ctx_title,
            )
        except Exception as e:
            self.logger.error(f"Stage 2 (page context) failed: {e}", exc_info=True)

        # Stage 2.5: Vision analysis (SOTA 4.3)
        try:
            if self.vision_faculty and ctx["screenshot_b64"]:
                if self.vision_faculty.should_analyze(self.step_count, self._last_page_context):
                    vision_result = await self.vision_faculty.analyze(
                        ctx["screenshot_b64"], self.step_count
                    )
                    if vision_result and "visual_score" in vision_result:
                        self.state_manager._faculty_state["vision_score"] = float(vision_result["visual_score"])
                        vision_issues = vision_result.get("issues", [])
                        if vision_issues:
                            pending = self.state_manager._faculty_state.setdefault("pending_issues", [])
                            for vi in vision_issues:
                                pending.append(f"[Visual] {vi}")
        except Exception as e:
            self.logger.error(f"Stage 2.5 (vision) failed: {e}", exc_info=True)

        # Stage 3: Update metrics (Phase 2) — defaults if fails
        issue_detected, emotional_state, parsed_metric = None, None, None
        _issues_before_metrics = len(self.issues_detected)
        try:
            issue_detected, emotional_state, parsed_metric = self._update_metrics(
                ctx["thought"], ctx["action_text"], ctx["current_url"], settings
            )
        except Exception as e:
            self.logger.error(f"Stage 3 (metrics) failed: {e}", exc_info=True)

        # Collect CDP evidence for issues found during metric update
        _new_metric_issues = self.issues_detected[_issues_before_metrics:]
        if _new_metric_issues:
            try:
                await self._collect_evidence_for_issues(_new_metric_issues, ctx["current_url"])
            except Exception as e:
                self.logger.warning(f"Evidence collection (metrics stage) failed: {e}")

        # Stage 3.5: Collect Sprint 1 monitor data (network errors, perf, a11y)
        _issues_before_monitors = len(self.issues_detected)
        await self._collect_monitor_data(agent, ctx["current_url"])

        # Collect CDP evidence for issues found during monitor collection
        _new_monitor_issues = self.issues_detected[_issues_before_monitors:]
        if _new_monitor_issues:
            try:
                await self._collect_evidence_for_issues(_new_monitor_issues, ctx["current_url"])
            except Exception as e:
                self.logger.warning(f"Evidence collection (monitor stage) failed: {e}")

        # Fire-and-forget stores (bounded by _ff_semaphore)
        if self.embedding_memory:
            thought_text = ctx.get("thought", "")
            action_text = ctx.get("action_text", "")
            if thought_text:
                asyncio.create_task(self._bounded_fire_and_forget(
                    self.embedding_memory.store(thought_text, "thought", self.step_count)
                ))
            if action_text:
                asyncio.create_task(self._bounded_fire_and_forget(
                    self.embedding_memory.store(
                        f"Action: {action_text} on {ctx['current_url']}", "action", self.step_count
                    )
                ))
            if self.step_count % 5 == 0:
                asyncio.create_task(self._bounded_fire_and_forget(
                    self.embedding_memory.batch_score_importance(self.step_count)
                ))

        if self.knowledge_base:
            action_text_kb = ctx.get("action_text", "")
            if action_text_kb:
                asyncio.create_task(self._bounded_fire_and_forget(
                    self.knowledge_base.record_interaction(
                        url=ctx["current_url"],
                        action=action_text_kb,
                        element_desc=action_text_kb[:200],
                        outcome="navigated" if ctx["current_url"] != self._previous_url else "stayed",
                    )
                ))

        # SOTA 4.5: Track action outcome for planning
        if self.planning_agent:
            url_changed = ctx["current_url"] != self._previous_url
            self.planning_agent.record_action_outcome(
                succeeded=url_changed or bool(ctx.get("action_text"))
            )

        # Stage 4: Reflection (Phase 3)
        try:
            await self._run_reflection(
                agent, ctx["current_url"], ctx["thought"], parsed_metric, settings
            )
        except Exception as e:
            self.logger.error(f"Stage 4 (reflection) failed: {e}", exc_info=True)

        # Update _previous_url AFTER reflection uses it
        self._previous_url = ctx["current_url"]

        # Stage 5: Broadcast update (ALWAYS runs — protected by outer _on_step_end try/except)
        await self._broadcast_update(
            agent, ctx["current_url"], ctx["thought"], ctx["evaluation"],
            ctx["memory"], ctx["next_goal"], ctx["action_text"],
            ctx["screenshot_b64"], issue_detected, emotional_state, parsed_metric,
        )

    def _resize_screenshot(self, screenshot_b64: str, max_width: int = 1280) -> str:
        """
        Resize and compress a base64 screenshot to balance quality and memory.

        Args:
            screenshot_b64: Base64-encoded screenshot with data URI prefix
            max_width: Maximum width in pixels

        Returns:
            Resized, compressed base64-encoded screenshot
        """
        try:
            from PIL import Image

            # Strip data URI prefix
            if ";base64," in screenshot_b64:
                header, b64_data = screenshot_b64.split(";base64,", 1)
            else:
                return screenshot_b64

            # Decode
            raw_bytes = base64.b64decode(b64_data)
            img = Image.open(io.BytesIO(raw_bytes))

            # Resize if wider than max_width
            if img.width > max_width:
                ratio = max_width / img.width
                new_height = int(img.height * ratio)
                img = img.resize((max_width, new_height), Image.LANCZOS)

            # Re-encode as PNG for crisp screenshots
            buffer = io.BytesIO()
            img.save(buffer, format="PNG", optimize=True)
            b64_str = base64.b64encode(buffer.getvalue()).decode('utf-8')

            # Free intermediates
            del raw_bytes, buffer

            return f"data:image/png;base64,{b64_str}"
        except ImportError:
            self.logger.warning("Pillow not installed — screenshots will be large and may cause OOM!")
            return screenshot_b64
        except Exception as e:
            self.logger.warning(f"Screenshot resize failed: {e}")
            return screenshot_b64

    def _parse_metric_from_thought(self, thought: str) -> Optional[int]:
        """
        Parse the agent's self-reported metric rating from its thought text.

        Looks for patterns like [impatience: 5/10], [frustration: 7/10],
        frustration: 3/10, etc.

        Returns:
            Parsed integer (clamped 0-10) or None if not found.
        """
        if not thought:
            return None

        metric_name = self.persona.metric_name.lower()

        # Match patterns: various LLM output formats for metric ratings
        patterns = [
            rf'\[?\s*{re.escape(metric_name)}\s*:\s*(\d+)\s*/\s*10\s*\]?',
            rf'\[?\s*{re.escape(metric_name)}\s*:\s*(\d+)\s*\]',
            rf'{re.escape(metric_name)}\s+level\s*:\s*(\d+)\s*/\s*10',
            rf'{re.escape(metric_name)}\s*=\s*(\d+)\s*(?:/\s*10)?',
            rf'{re.escape(metric_name)}\s*:\s*(\d+)',
            rf'"{re.escape(metric_name)}"\s*:\s*(\d+)',
        ]

        for pattern in patterns:
            match = re.search(pattern, thought.lower())
            if match:
                value = int(match.group(1))
                return max(0, min(10, value))

        return None

    def _check_triggers(self, thought, current_url):
        """
        Check if any persona triggers are present in current state.

        Args:
            thought: Agent's current thought/reasoning
            current_url: Current page URL

        Returns:
            Issue description if trigger detected, None otherwise
        """
        # Guard against None thought (LLM error / no response)
        if not thought:
            return None
        thought_lower = thought.lower()

        # Check persona-specific triggers
        for trigger in self.persona.triggers:
            trigger_lower = trigger.lower()

            # Simple keyword matching
            if trigger_lower in thought_lower:
                return (f"Detected: {trigger}", False)  # Not terminal

            # URL-based checks
            if "non-https" in trigger_lower and not current_url.startswith("https://"):
                return ("Non-HTTPS connection detected", False)  # Not terminal

        # Terminal expressions = agent reached breaking point (giving up, quitting)
        # These should set metric to 8/10 minimum to reflect severity
        terminal_phrases = ["giving up", "quit", "quitting"]
        for phrase in terminal_phrases:
            if phrase in thought_lower:
                metric_name = self.persona.metric_name
                return (f"Terminal {metric_name}: {phrase}", True)  # IS TERMINAL

        # NEW: Check for general expressions of the metric (impatience/frustration/alarm)
        # These catch when the agent expresses the metric feeling without specific triggers
        metric_name = self.persona.metric_name.lower()

        if metric_name == "impatience":
            impatience_phrases = [
                "too slow", "taking too long", "waste of time",
                "impatient", "frustrated with speed", "painfully slow",
                "unacceptably slow"
            ]
            for phrase in impatience_phrases:
                if phrase in thought_lower:
                    return (f"Expressing impatience: {phrase}", False)

        elif metric_name == "frustration":
            frustration_phrases = [
                "frustrated", "confusing", "can't find", "unclear",
                "difficult to", "hard to", "too hard",
                "doesn't make sense", "lost", "confused"
            ]
            for phrase in frustration_phrases:
                if phrase in thought_lower:
                    return (f"Expressing frustration: {phrase}", False)

        elif metric_name == "alarm_level":
            alarm_phrases = [
                "security concern", "unsafe", "suspicious", "worried",
                "alarming", "red flag", "security issue", "privacy concern",
                "not secure", "dangerous", "concerning"
            ]
            for phrase in alarm_phrases:
                if phrase in thought_lower:
                    return (f"Expressing alarm: {phrase}", False)

        return None

    def _infer_action_success(self, agent: Agent, current_url: str) -> bool:
        """Infer whether the last action succeeded.

        Checks agent's evaluation for failure keywords and compares URLs.
        Defaults to True (optimistic) if neither signal available.
        """
        try:
            if agent.history and agent.history.model_thoughts():
                thoughts = agent.history.model_thoughts()
                if thoughts:
                    last = thoughts[-1]
                    eval_text = ""
                    if hasattr(last, 'evaluation'):
                        eval_text = (last.evaluation or "").lower()
                    elif hasattr(last, 'eval'):
                        eval_text = (last.eval or "").lower()
                    if eval_text:
                        failure_words = ["failed", "error", "couldn't", "unable", "not found", "blocked"]
                        if any(w in eval_text for w in failure_words):
                            return False

            # URL comparison: if a navigation action was taken but URL didn't change
            # Note: "click" is excluded — many valid clicks (form fields, modals,
            # dropdowns, accordions) don't change the URL.
            if self._previous_url and self._previous_url == current_url:
                if self.action_history:
                    last_action = self.action_history[-1].get("action", "").lower()
                    if any(w in last_action for w in ["navigate", "goto", "go_to", "go_back"]):
                        return False
        except Exception:
            pass

        return True

    def _handle_reflection_verdict(self, result) -> None:
        """Apply a ReflectionResult verdict to the agent state."""
        if result.verdict == ReflectionVerdict.CONTINUE:
            return

        self.logger.info(f"Reflection verdict: {result.verdict.value} — {result.reason}")

        if result.verdict == ReflectionVerdict.RETRY_ACTION:
            pass  # Guidance will be injected via persona context

        elif result.verdict == ReflectionVerdict.CHANGE_STRATEGY:
            # Reset repeated actions to break the loop
            self.state_manager.memory.repeated_actions.clear()
            if self.planning_agent and not self._flow_managed:
                self.planning_agent.trigger_replan()
            if self.navigation_controller and not self._flow_managed:
                self.navigation_controller.force_llm_next_step()

        elif result.verdict == ReflectionVerdict.ADJUST_METRIC:
            if result.suggested_metric is not None:
                self.current_metric_value = result.suggested_metric

        elif result.verdict == ReflectionVerdict.QUIT_GRACEFULLY:
            self.should_quit = True
            self.logger.info(f"Reflection triggered quit: {result.reason}")

    async def _attach_monitors(self, agent: Agent) -> None:
        """Attach Sprint 1 monitoring (network, performance, accessibility) on first step."""
        settings = get_settings()
        try:
            page = await agent.browser_session.get_current_page()
            if not page:
                return

            # CDP evidence collector for rich issue snapshots
            try:
                self._evidence_collector = CDPEvidenceCollector(page)
                self.logger.info("CDPEvidenceCollector initialized")
            except Exception as e:
                self.logger.warning(f"CDPEvidenceCollector init failed (non-fatal): {e}")

            # Network monitor (CDP-based)
            if settings.NETWORK_MONITOR_ENABLED:
                try:
                    self.network_monitor = NetworkMonitor()
                    if await self.network_monitor.attach(page):
                        self.logger.info("NetworkMonitor attached")
                    else:
                        self.network_monitor = None
                except Exception as e:
                    self.logger.warning(f"NetworkMonitor attach failed: {e}")
                    self.network_monitor = None

            # Performance monitor (JS injection)
            if settings.PERFORMANCE_MONITOR_ENABLED:
                try:
                    net_profile = self.network_profile.value if self.network_profile else "4G"
                    self.performance_monitor = PerformanceMonitor(network_profile=net_profile)
                    if await self.performance_monitor.inject(page):
                        self.logger.info(f"PerformanceMonitor injected (profile: {net_profile})")
                    else:
                        self.performance_monitor = None
                except Exception as e:
                    self.logger.warning(f"PerformanceMonitor inject failed: {e}")
                    self.performance_monitor = None

            # Accessibility auditor (axe-core injection — deferred until first audit)
            if settings.ACCESSIBILITY_AUDIT_ENABLED:
                try:
                    self.accessibility_auditor = AccessibilityAuditor()
                    self.logger.info("AccessibilityAuditor initialized (axe-core loads on first audit)")
                except Exception as e:
                    self.logger.warning(f"AccessibilityAuditor init failed: {e}")
                    self.accessibility_auditor = None

        except Exception as e:
            self.logger.warning(f"Monitor attachment failed: {e}")

    async def _collect_monitor_data(self, agent: Agent, current_url: str) -> None:
        """Collect data from Sprint 1 monitors and emit issues into the agent pipeline."""
        try:
            page = await agent.browser_session.get_current_page()
            if not page:
                return

            # Performance metrics (collect every step, check thresholds)
            if self.performance_monitor:
                try:
                    # Re-inject observer if page navigated (observer lost on navigation)
                    await self.performance_monitor.inject(page)
                    metrics = await self.performance_monitor.collect(
                        page, step=self.step_count, url=current_url
                    )
                    perf_issues = self.performance_monitor.check_thresholds(metrics)
                    for pi in perf_issues:
                        issue_text = pi.to_issue_text()
                        if issue_text not in self.issues_detected:
                            self.issues_detected.append(issue_text)
                            self.logger.info(f"Performance issue: {issue_text}")
                except Exception as e:
                    self.logger.debug(f"Performance collection failed: {e}")

            # Network errors (captured continuously by CDP listener, just emit new ones)
            if self.network_monitor:
                try:
                    new_issues = self.network_monitor.get_issues()
                    for issue_text in new_issues:
                        if issue_text not in self.issues_detected:
                            self.issues_detected.append(issue_text)
                except Exception as e:
                    self.logger.debug(f"Network issue collection failed: {e}")

            # Accessibility audit (run every 5 steps to avoid overhead)
            if self.accessibility_auditor and self.step_count % 5 == 0:
                try:
                    violations = await self.accessibility_auditor.audit(page)
                    for v in violations:
                        issue_text = v.to_issue_text()
                        if issue_text not in self.issues_detected:
                            self.issues_detected.append(issue_text)
                            self.logger.info(f"Accessibility issue: {issue_text}")
                except Exception as e:
                    self.logger.debug(f"Accessibility audit failed: {e}")

        except Exception as e:
            self.logger.debug(f"Monitor data collection failed: {e}")

    async def _apply_startup_cookies(self, agent: Agent) -> None:
        """Apply auth cookies and pre-solved CAPTCHA cookies at agent startup.

        Order: auth cookies FIRST (Google login state), then pre-solve cookies.
        Auth cookies are injected before navigation so the site sees us as
        already signed in with Google, bypassing CAPTCHA loops.

        If a pre_solve_future is pending, wait up to 5s for it to complete.
        If it doesn't finish in time, proceed without — the runtime CAPTCHA
        handler will catch it.
        """
        if self._captcha_applied:
            return
        self._captcha_applied = True

        try:
            page = await agent.browser_session.get_current_page()
            if not page:
                return

            cdp_client = page._client
            session_id = await page.session_id
        except Exception as e:
            self.logger.warning(f"Failed to get CDP session for cookie injection: {e}")
            return

        # --- Phase 0: Set browser locale via CDP ---
        if self.locale and self.locale != "en-US":
            try:
                await cdp_client.send_raw(
                    "Emulation.setLocaleOverride",
                    {"locale": self.locale},
                    session_id=session_id,
                )
                await cdp_client.send_raw(
                    "Network.setExtraHTTPHeaders",
                    {"headers": {"Accept-Language": self.locale}},
                    session_id=session_id,
                )
                self.logger.info(f"Browser locale set to {self.locale} via CDP")
            except Exception as locale_err:
                self.logger.debug(f"Locale override failed (non-critical): {locale_err}")

        # --- Phase 1: Inject auth cookies (Google login state) ---
        if self.auth_cookies:
            applied = 0
            for c in self.auth_cookies:
                try:
                    params = {
                        "name": c.get("name", ""),
                        "value": c.get("value", ""),
                        "domain": c.get("domain", ""),
                        "path": c.get("path", "/"),
                    }
                    if c.get("secure"):
                        params["secure"] = True
                    if c.get("httpOnly"):
                        params["httpOnly"] = True
                    if c.get("sameSite"):
                        params["sameSite"] = c["sameSite"]
                    await cdp_client.send_raw("Network.setCookie", params=params, session_id=session_id)
                    applied += 1
                except Exception as cookie_err:
                    self.logger.debug(f"Failed to set auth cookie {c.get('name')}: {cookie_err}")
            self.logger.info(f"Applied {applied}/{len(self.auth_cookies)} auth cookies via CDP")

        # --- Phase 2: Inject pre-solve CAPTCHA cookies ---
        if self.pre_solve_future and not self.pre_solve_data:
            try:
                self.pre_solve_data = await asyncio.wait_for(self.pre_solve_future, timeout=5.0)
                if self.pre_solve_data:
                    self.logger.info("Pre-solve completed in time — applying cookies")
                else:
                    self.logger.info("Pre-solve returned no data — proceeding without")
            except asyncio.TimeoutError:
                self.logger.info("Pre-solve still running after 5s — proceeding without (runtime handler will catch)")
                return
            except Exception as e:
                self.logger.warning(f"Pre-solve future error: {e} — proceeding without")
                return

        if self.pre_solve_data:
            cookies = self.pre_solve_data.get("cookies", [])
            if cookies:
                applied = 0
                for c in cookies:
                    try:
                        params = {
                            "name": c.get("name", ""),
                            "value": c.get("value", ""),
                            "domain": c.get("domain", ""),
                            "path": c.get("path", "/"),
                        }
                        if c.get("secure"):
                            params["secure"] = True
                        if c.get("httpOnly"):
                            params["httpOnly"] = True
                        await cdp_client.send_raw("Network.setCookie", params=params, session_id=session_id)
                        applied += 1
                    except Exception as cookie_err:
                        self.logger.debug(f"Failed to set cookie {c.get('name')}: {cookie_err}")
                self.logger.info(f"Applied {applied}/{len(cookies)} pre-solved cookies via CDP")

    async def _handle_runtime_captcha(self, agent: Agent, ctx: dict) -> None:
        """
        Detect and solve CAPTCHAs encountered during agent execution.

        Primary strategy: Turnstile TOKEN INJECTION
        - Extract sitekey from the LIVE page via JavaScript
        - Call CapSolver to solve the Turnstile server-side
        - Inject the token back into THIS browser's page
        - Cloudflare validates token, sets cookies in THIS browser
        - Page auto-submits and redirects to real content

        This works because token validation + cookie setting happens in
        the SAME browser session (unlike cookie transfer which fails).
        """
        try:
            self.logger.debug(f"Step {self.step_count}: _handle_runtime_captcha called")
            page = await agent.browser_session.get_current_page()
            if not page:
                self.logger.debug(f"Step {self.step_count}: No page available, skipping CAPTCHA check")
                return

            # First, use JS-based challenge detection (more reliable than HTML parsing)
            from backend.utils.captcha.turnstile_injector import (
                is_cloudflare_challenge, solve_turnstile_on_page
            )

            cf_check = await is_cloudflare_challenge(page)
            self.logger.debug(f"Step {self.step_count}: CF check result: {cf_check}")

            if not cf_check.get("isChallenge"):
                # Not a Cloudflare challenge — check for other CAPTCHA types
                self.logger.debug(f"Step {self.step_count}: Not a CF challenge, checking for other CAPTCHA types")
                # browser-use Page is a CDP wrapper — use evaluate() to get HTML
                html = await page.evaluate("() => document.documentElement.outerHTML")
                challenge = await self.captcha_solver.detect_captcha_from_page(html, ctx["current_url"])
                if not challenge:
                    self.logger.debug(f"Step {self.step_count}: No CAPTCHA detected")
                    return  # No CAPTCHA detected

                self.logger.info(f"Step {self.step_count}: Non-CF CAPTCHA detected: {challenge.captcha_type.value}")

                # For non-Turnstile CAPTCHAs, use the standard solving flow
                if challenge.captcha_type.value not in ("cloudflare_turnstile", "cloudflare_challenge"):
                    await self._solve_non_turnstile_captcha(agent, page, challenge, ctx)
                    return

            # === CLOUDFLARE CHALLENGE DETECTED ===
            # All modern Cloudflare challenges use Turnstile under the hood.
            # Always try Turnstile token injection first (works reliably),
            # then fall back to FlareSolverr only if that fails.
            has_turnstile = cf_check.get('hasTurnstile', False)
            self.logger.info(
                f"Step {self.step_count}: Cloudflare challenge detected on {ctx['current_url']} "
                f"(title={cf_check.get('title', '?')}, hasTurnstile={has_turnstile})"
            )

            # Broadcast CAPTCHA detection via WebSocket
            if self.websocket_callback:
                await self.websocket_callback({
                    "type": "captcha_detected",
                    "persona": self.persona.name,
                    "site": self.site_url,
                    "captcha_type": "cloudflare_turnstile",
                    "url": ctx["current_url"],
                })

            # Try Turnstile token injection (works for ALL CF challenges)
            self.logger.info(f"Step {self.step_count}: Attempting Turnstile token injection")
            success, error = await solve_turnstile_on_page(
                page=page,
                captcha_solver=self.captcha_solver,
                url=ctx["current_url"],
                max_timeout=180,
            )

            if not success:
                # Turnstile injection failed — fall back to FlareSolverr
                self.logger.warning(
                    f"Step {self.step_count}: Turnstile injection failed ({error}), "
                    f"trying FlareSolverr fallback"
                )
                from backend.utils.captcha.models import SolveRequest, CaptchaType

                response = await self.captcha_solver.solve(SolveRequest(
                    url=ctx["current_url"],
                    captcha_type=CaptchaType.CLOUDFLARE_CHALLENGE,
                    max_timeout_seconds=120,
                ))

                if response.success and response.solution and response.solution.cookies:
                    cdp_client = page._client
                    session_id = await page.session_id
                    for c in response.solution.cookies:
                        try:
                            params = {
                                "name": c.get("name", ""),
                                "value": c.get("value", ""),
                                "domain": c.get("domain", ""),
                                "path": c.get("path", "/"),
                            }
                            if c.get("secure"):
                                params["secure"] = True
                            if c.get("httpOnly"):
                                params["httpOnly"] = True
                            await cdp_client.send_raw("Network.setCookie", params=params, session_id=session_id)
                        except Exception as cookie_err:
                            self.logger.debug(f"Failed to set cookie {c.get('name')}: {cookie_err}")

                    await page.evaluate("() => location.reload()")
                    await asyncio.sleep(5)

                    self.logger.info(f"Step {self.step_count}: FlareSolverr solved Cloudflare interstitial!")
                    success = True
                    error = None

                    if self.websocket_callback:
                        await self.websocket_callback({
                            "type": "captcha_solved",
                            "persona": self.persona.name,
                            "site": self.site_url,
                            "provider": response.solution.provider_used.value,
                            "solve_time": response.solution.solve_time_seconds,
                        })
                else:
                    self.logger.error(f"Step {self.step_count}: FlareSolverr failed: {response.error}")
                    success = False
                    error = response.error

            # Success/failure logging (for Turnstile path only, FlareSolverr already logged above)
            if has_turnstile:
                if success:
                    self.logger.info(f"Step {self.step_count}: Cloudflare Turnstile SOLVED via CapSolver token injection!")
                    if self.websocket_callback:
                        await self.websocket_callback({
                            "type": "captcha_solved",
                            "persona": self.persona.name,
                            "site": self.site_url,
                            "provider": "capsolver_token_injection",
                            "solve_time": 0,
                        })
                else:
                    self.logger.warning(
                        f"Step {self.step_count}: CapSolver token injection failed: {error}"
                    )

        except Exception as e:
            self.logger.error(
                f"Step {self.step_count}: !!! CAPTCHA HANDLER EXCEPTION !!! {type(e).__name__}: {e}",
                exc_info=True
            )

    async def _solve_non_turnstile_captcha(self, agent: Agent, page, challenge, ctx: dict) -> None:
        """Handle non-Turnstile CAPTCHAs (reCAPTCHA, hCaptcha, etc.) via token injection or API."""
        self.logger.info(
            f"Step {self.step_count}: CAPTCHA detected ({challenge.captcha_type.value}) "
            f"on {ctx['current_url']}"
        )

        if self.websocket_callback:
            await self.websocket_callback({
                "type": "captcha_detected",
                "persona": self.persona.name,
                "site": self.site_url,
                "captcha_type": challenge.captcha_type.value,
                "url": ctx["current_url"],
            })

        # Non-Turnstile providers need a valid site key. Skip noisy provider calls
        # when detection is ambiguous or key extraction failed.
        from backend.utils.captcha.models import CaptchaType
        if challenge.captcha_type in {
            CaptchaType.RECAPTCHA_V2,
            CaptchaType.RECAPTCHA_V3,
            CaptchaType.HCAPTCHA,
        }:
            site_key = (challenge.site_key or "").strip()
            if not site_key:
                self.logger.info(
                    f"Step {self.step_count}: Skipping {challenge.captcha_type.value} solve "
                    f"because site_key is missing"
                )
                return
            if challenge.captcha_type in {CaptchaType.RECAPTCHA_V2, CaptchaType.RECAPTCHA_V3}:
                if not (site_key.startswith("6L") and 30 <= len(site_key) <= 120):
                    self.logger.info(
                        f"Step {self.step_count}: Skipping {challenge.captcha_type.value} solve "
                        f"because detected site_key format is invalid"
                    )
                    return

        from backend.utils.captcha.models import SolveRequest
        response = await self.captcha_solver.solve(SolveRequest(
            url=ctx["current_url"],
            captcha_type=challenge.captcha_type,
            site_key=challenge.site_key,
            max_timeout_seconds=120,
        ))

        if response.success and response.solution:
            self.logger.info(
                f"Step {self.step_count}: CAPTCHA solved by {response.solution.provider_used.value}"
            )

            # Inject token for reCAPTCHA/hCaptcha
            if response.solution.token:
                await self._inject_captcha_token(page, challenge.captcha_type, response.solution.token)

            # Apply cookies if returned (for cookie-based solutions)
            if response.solution.cookies:
                # Use CDP to set cookies (browser-use Page is CDP-based, not Playwright)
                cdp_client = page._client
                session_id = await page.session_id
                for c in response.solution.cookies:
                    try:
                        params = {
                            "name": c.get("name", ""),
                            "value": c.get("value", ""),
                            "domain": c.get("domain", ""),
                            "path": c.get("path", "/"),
                        }
                        if c.get("secure"):
                            params["secure"] = True
                        if c.get("httpOnly"):
                            params["httpOnly"] = True
                        await cdp_client.send_raw("Network.setCookie", params=params, session_id=session_id)
                    except Exception as cookie_err:
                        self.logger.debug(f"Failed to set cookie {c.get('name')}: {cookie_err}")
                # Reload page to apply cookies
                await page.evaluate("() => location.reload()")
                await asyncio.sleep(5)

            if self.websocket_callback:
                await self.websocket_callback({
                    "type": "captcha_solved",
                    "persona": self.persona.name,
                    "site": self.site_url,
                    "provider": response.solution.provider_used.value,
                    "solve_time": response.solution.solve_time_seconds,
                })
        else:
            self.logger.warning(f"Step {self.step_count}: CAPTCHA solve failed: {response.error}")

    async def _inject_captcha_token(self, page, captcha_type, token: str) -> None:
        """Inject a solved CAPTCHA token into the page for reCAPTCHA/hCaptcha."""
        try:
            from backend.utils.captcha.models import CaptchaType

            if captcha_type in (CaptchaType.RECAPTCHA_V2, CaptchaType.RECAPTCHA_V3):
                await page.evaluate(f"""
                    (token) => {{
                        document.querySelectorAll('[name="g-recaptcha-response"]').forEach(el => el.value = token);
                        document.querySelectorAll('textarea[name="g-recaptcha-response"]').forEach(el => el.value = token);
                        if (window.___grecaptcha_cfg) {{
                            Object.keys(window.___grecaptcha_cfg.clients).forEach(key => {{
                                const client = window.___grecaptcha_cfg.clients[key];
                                if (client && client.callback) client.callback(token);
                            }});
                        }}
                    }}
                """, token)
            elif captcha_type == CaptchaType.HCAPTCHA:
                await page.evaluate(f"""
                    (token) => {{
                        document.querySelectorAll('[name="h-captcha-response"]').forEach(el => el.value = token);
                        document.querySelectorAll('[name="g-recaptcha-response"]').forEach(el => el.value = token);
                        if (window.hcaptcha) {{
                            // Try to trigger the callback
                            const iframes = document.querySelectorAll('iframe[data-hcaptcha-widget-id]');
                            iframes.forEach(iframe => {{
                                const widgetId = iframe.getAttribute('data-hcaptcha-widget-id');
                                if (widgetId) window.hcaptcha.execute(widgetId);
                            }});
                        }}
                    }}
                """, token)

            self.logger.info(f"Injected {captcha_type.value} token into page")
        except Exception as e:
            self.logger.warning(f"Token injection for {captcha_type.value} failed: {e}")

    def _is_flow_managed_enabled(self) -> bool:
        """Feature flag for PlanningFlow-managed runtime."""
        settings = get_settings()
        return bool(getattr(settings, "FLOW_MANAGED_RUNTIME", False))

    def _build_observable_agent(self) -> ObservableAgent:
        """Create a browser-use observable agent with current runtime settings."""
        agent = ObservableAgent(
            task=self.task,
            llm=self.llm,
            fallback_llm=self.fallback_llm,
            extend_system_message=self.system_prompt,
            use_vision=True,
            browser_session=self.browser_session,
            llm_timeout=max(self.persona.browser_config.step_timeout or 120, 120),
            max_failures=max(self.persona.browser_config.max_failures or 8, 8),
        )
        agent.register_error_callback = self._on_step_error
        return agent

    def _log_flow_diagnostic(self, event: str, **fields: Any) -> None:
        """Emit structured runtime diagnostics for flow-managed execution."""
        payload: Dict[str, Any] = {
            "event": event,
            "persona": self.persona.name,
            "site": self.site_url,
            "test_id": self.test_id,
            "step_count": self.step_count,
        }
        payload.update(fields)
        if payload.get("error_message"):
            payload["error_message"] = str(payload["error_message"])[:800]
        self.logger.info("FLOW_DIAG %s", payload)

    async def _safe_browser_state(
        self,
        agent: Agent,
        *,
        phase: str = "unknown",
        run_id: Optional[str] = None,
        step_id: Optional[str] = None,
    ):
        """Best-effort state summary for flow receipts."""
        try:
            return await asyncio.wait_for(
                agent.browser_session.get_browser_state_summary(include_screenshot=False),
                timeout=5.0,
            )
        except Exception as exc:
            self._log_flow_diagnostic(
                "browser_state_summary_failed",
                phase=phase,
                run_id=run_id,
                step_id=step_id,
                error_type=type(exc).__name__,
                error_message=str(exc),
                consecutive_failures=int(getattr(getattr(agent, "state", None), "consecutive_failures", 0)),
            )
            return None

    @staticmethod
    def _extract_agent_step_error(agent: Agent) -> Optional[str]:
        """Extract browser-use step error text from agent state, if present."""
        try:
            last_result = getattr(agent.state, "last_result", None)
            if isinstance(last_result, list) and last_result:
                error = getattr(last_result[-1], "error", None)
                if error:
                    return str(error)
        except Exception:
            return None
        return None

    @staticmethod
    def _is_fatal_browser_error(error_message: Optional[str]) -> bool:
        """Detect unrecoverable browser/CDP session failures."""
        if not error_message:
            return False
        text = error_message.lower()
        fatal_markers = (
            "browserstaterequestevent",
            "expected at least one handler to return a non-none result",
            "root cdp client not initialized",
            "target closed",
            "session closed",
            "connection closed",
            "browser disconnected",
        )
        return any(marker in text for marker in fatal_markers)

    @staticmethod
    def _is_retryable_startup_browser_error(error_message: Optional[str]) -> bool:
        """Detect startup browser errors that are often transient."""
        if not error_message:
            return False
        text = error_message.lower()
        return (
            "browserstaterequestevent" in text
            and "expected at least one handler to return a non-none result" in text
        )

    @staticmethod
    def _max_total_failures(agent: Agent) -> int:
        """Get browser-use total failure threshold (max + optional final retry)."""
        try:
            max_failures = int(getattr(agent.settings, "max_failures", 0))
            final_retry = int(bool(getattr(agent.settings, "final_response_after_failure", False)))
            return max_failures + final_retry
        except Exception:
            return 0

    def _build_semantic_observation_fingerprint(self, url: str, state=None) -> str:
        """Generate a semantic page fingerprint resilient to minor visual noise."""
        from urllib.parse import urlsplit

        split = urlsplit(url or self.site_url)
        normalized_path = re.sub(r"/\d+", "/:id", split.path or "/")
        title = ""
        if state and hasattr(state, "title"):
            title = state.title or ""

        form_count = 0
        button_count = 0
        link_count = 0
        if self._last_page_context:
            form_count = len(self._last_page_context.form_fields)
            button_count = len(self._last_page_context.buttons)
            link_count = len(self._last_page_context.links)

        payload = (
            f"url={split.scheme}://{split.netloc}{normalized_path}"
            f"|q={bool(split.query)}"
            f"|title={title[:80]}"
            f"|forms={form_count}|buttons={button_count}|links={link_count}"
        )
        return f"obs_{sha256(payload.encode('utf-8')).hexdigest()[:16]}"

    def _build_persona_snapshot(self, run_id: str) -> PersonaStateSnapshot:
        emotional = self.state_manager.emotional_state.value if self.state_manager else "calm"
        unresolved_count = len(self.state_manager.memory.unresolved_issues) if self.state_manager else 0
        progress = self.state_manager.get_compressed_progress() if self.state_manager else ""
        return PersonaStateSnapshot(
            run_id=run_id,
            version=0,
            metric_name=self.persona.metric_name,
            metric_value=float(self.current_metric_value),
            emotional_state=emotional,
            unresolved_issue_count=unresolved_count,
            compressed_progress=progress,
        )

    def _build_task_snapshot(self, run_id: str, goal: str) -> TaskStateSnapshot:
        current_url = self._previous_url or self.site_url
        obs_hash = self._build_semantic_observation_fingerprint(current_url)
        return TaskStateSnapshot(
            run_id=run_id,
            version=0,
            current_goal=goal,
            step_cursor="step-0",
            current_url=current_url,
            observation_hash=obs_hash,
            completed_subgoals=(),
            blocked_reason=None,
        )

    async def _execute_flow_step(self, request: StepExecutionRequest) -> StepExecutionResult:
        """Flow adapter: execute one bounded browser step and return deltas + receipt."""
        if not self._flow_agent:
            raise RuntimeError("Flow agent is not initialized")

        agent = self._flow_agent
        issues_before = len(self.issues_detected)
        started = time.perf_counter()
        self._log_flow_diagnostic(
            "flow_step_begin",
            run_id=request.run_id,
            step_id=request.step_id,
            plan_id=request.plan_id,
            plan_revision=request.plan_revision,
            step_timeout_sec=request.step_timeout_sec,
            max_actions_per_step=request.max_actions_per_step,
            safety_decision=request.safety_decision,
            safety_policy_id=request.safety_policy_id,
            safety_trace_id=request.safety_trace_id,
        )

        before_state = await self._safe_browser_state(
            agent,
            phase="pre_step_initial",
            run_id=request.run_id,
            step_id=request.step_id,
        )
        if before_state is None:
            # One short retry helps avoid false positives during transient tab startup.
            await asyncio.sleep(0.3)
            before_state = await self._safe_browser_state(
                agent,
                phase="pre_step_retry",
                run_id=request.run_id,
                step_id=request.step_id,
            )
        before_url = (before_state.url if before_state and getattr(before_state, "url", None) else (self._previous_url or self.site_url))
        before_hash = self._build_semantic_observation_fingerprint(before_url, before_state)
        self._log_flow_diagnostic(
            "flow_step_pre_state",
            run_id=request.run_id,
            step_id=request.step_id,
            pre_state_available=before_state is not None,
            pre_state_url=before_url,
            pre_state_hash=before_hash,
        )

        tool_status = "ok"
        error_code = None
        error_message = None
        refusal = None
        run_status = "continue"
        step_status = "in_progress"
        summary = "Step executed"

        self._flow_step_text = request.step_text
        try:
            if before_state is None:
                # Warm-start races are possible just after browser/session creation.
                # Continue with execution and let explicit step failures drive termination.
                self.logger.debug(
                    "Flow step pre-state unavailable for %s/%s; proceeding with bounded step execution",
                    request.run_id,
                    request.step_id,
                )

            failures_before = int(getattr(agent.state, "consecutive_failures", 0))
            self._log_flow_diagnostic(
                "flow_step_invoke",
                run_id=request.run_id,
                step_id=request.step_id,
                failures_before=failures_before,
            )
            await asyncio.wait_for(self._on_step_start(agent), timeout=request.step_timeout_sec)
            await asyncio.wait_for(agent.step(), timeout=request.step_timeout_sec)

            failures_after = int(getattr(agent.state, "consecutive_failures", 0))
            step_error_message = self._extract_agent_step_error(agent)
            has_step_failure = failures_after > failures_before or bool(step_error_message)
            self._log_flow_diagnostic(
                "flow_step_post_invoke",
                run_id=request.run_id,
                step_id=request.step_id,
                failures_after=failures_after,
                has_step_failure=has_step_failure,
                step_error_message=step_error_message,
            )

            if has_step_failure:
                tool_status = "error"
                error_code = "step_execution_error"
                error_message = step_error_message or "agent step failed without explicit error"
                max_total_failures = self._max_total_failures(agent)
                if self._is_fatal_browser_error(error_message):
                    retryable_startup_error = self._is_retryable_startup_browser_error(error_message)
                    retryable_limit = 3
                    if max_total_failures > 0:
                        retryable_limit = max(1, min(retryable_limit, max_total_failures))

                    if retryable_startup_error and failures_after < retryable_limit:
                        run_status = "continue"
                        step_status = "in_progress"
                        summary = (
                            f"recoverable startup browser state failure "
                            f"({failures_after}/{retryable_limit}): {error_message}"
                        )
                        self._log_flow_diagnostic(
                            "flow_step_failure_classified_recoverable_startup",
                            run_id=request.run_id,
                            step_id=request.step_id,
                            failures_after=failures_after,
                            retryable_limit=retryable_limit,
                            error_message=error_message,
                        )
                    else:
                        error_code = "browser_session_unavailable"
                        run_status = "terminated_error"
                        step_status = "failed"
                        summary = f"fatal browser session error: {error_message}"
                        self._log_flow_diagnostic(
                            "flow_step_failure_classified_fatal_browser",
                            run_id=request.run_id,
                            step_id=request.step_id,
                            failures_after=failures_after,
                            retryable_startup_error=retryable_startup_error,
                            retryable_limit=retryable_limit,
                            error_message=error_message,
                        )
                elif max_total_failures > 0 and failures_after >= max_total_failures:
                    run_status = "terminated_error"
                    step_status = "failed"
                    summary = (
                        f"max consecutive failures reached: {failures_after}/{max_total_failures}. "
                        f"Last error: {error_message}"
                    )
                    self._log_flow_diagnostic(
                        "flow_step_failure_max_failures",
                        run_id=request.run_id,
                        step_id=request.step_id,
                        failures_after=failures_after,
                        max_total_failures=max_total_failures,
                        error_message=error_message,
                    )
                else:
                    # Allow transient parser/tool errors to continue.
                    run_status = "continue"
                    step_status = "in_progress"
                    summary = f"recoverable step failure: {error_message}"
                    self._log_flow_diagnostic(
                        "flow_step_failure_recoverable",
                        run_id=request.run_id,
                        step_id=request.step_id,
                        failures_after=failures_after,
                        max_total_failures=max_total_failures,
                        error_message=error_message,
                    )
            else:
                await asyncio.wait_for(self._on_step_end(agent), timeout=request.step_timeout_sec)
        except asyncio.TimeoutError:
            tool_status = "error"
            error_code = "step_timeout"
            error_message = f"step exceeded timeout={request.step_timeout_sec}s"
            run_status = "terminated_abandoned"
            step_status = "abandoned"
            summary = error_message
            self._log_flow_diagnostic(
                "flow_step_timeout",
                run_id=request.run_id,
                step_id=request.step_id,
                step_timeout_sec=request.step_timeout_sec,
                error_message=error_message,
            )
        except Exception as exc:
            tool_status = "error"
            error_code = "step_execution_error"
            error_message = str(exc)
            run_status = "terminated_error"
            step_status = "failed"
            summary = f"step execution error: {exc}"
            self._log_flow_diagnostic(
                "flow_step_exception",
                run_id=request.run_id,
                step_id=request.step_id,
                error_type=type(exc).__name__,
                error_message=str(exc),
            )
        finally:
            self._flow_step_text = None

        if self._flow_step_text is not None:
            self._flow_step_text = None

        after_state = await self._safe_browser_state(
            agent,
            phase="post_step",
            run_id=request.run_id,
            step_id=request.step_id,
        )
        after_url = (after_state.url if after_state and getattr(after_state, "url", None) else (self._previous_url or before_url))
        after_hash = self._build_semantic_observation_fingerprint(after_url, after_state)
        page_changed = before_url != after_url
        latency_ms = int((time.perf_counter() - started) * 1000)
        self._log_flow_diagnostic(
            "flow_step_result",
            run_id=request.run_id,
            step_id=request.step_id,
            run_status=run_status,
            step_status=step_status,
            tool_status=tool_status,
            error_code=error_code,
            error_message=error_message,
            latency_ms=latency_ms,
            before_url=before_url,
            after_url=after_url,
            before_hash=before_hash,
            after_hash=after_hash,
            page_changed=page_changed,
            new_issue_count=len(self.issues_detected[issues_before:]),
        )

        new_issues = self.issues_detected[issues_before:]
        evidence_bundle_id = None
        if new_issues and hasattr(self, "_flow_evidence_store"):
            evidence_bundle_id = self._flow_evidence_store.create_bundle(
                run_id=request.run_id,
                step_id=request.step_id,
                issue_tags=list(new_issues),
                artifact_refs=[after_url],
                policy_trace_id=request.safety_trace_id,
            )

        if self.should_quit and run_status == "continue":
            tool_status = "refusal"
            run_status = "terminated_refusal"
            step_status = "refused"
            summary = "Persona refusal: quit threshold reached"
            refusal = {
                "refusal_type": "rage_quit",
                "reason": "Persona metric exceeded quit threshold",
                "metric_name": self.persona.metric_name,
                "metric_value": float(self.current_metric_value),
                "threshold": float(self.persona.quit_threshold),
                "terminal": True,
                "refusal_channel": "SimulatedRefusal",
            }
        elif getattr(agent.state, "is_done", False) and run_status == "continue":
            step_status = "completed"
            run_status = "completed"
            summary = "Agent reported done"

        emotional_state = self.state_manager.emotional_state.value if self.state_manager else request.persona_state.emotional_state
        persona_delta = PersonaStateDelta(
            base_version=request.persona_state.version,
            metric_after=float(self.current_metric_value),
            emotional_state_after=emotional_state,
            new_issues=list(new_issues),
            repeated_actions=dict(self.state_manager.memory.repeated_actions) if self.state_manager else {},
            should_quit=self.should_quit,
            quit_reason="Exceeded quit threshold" if self.should_quit else None,
        )
        task_delta = TaskStateDelta(
            base_version=request.task_state.version,
            next_step_cursor=request.step_id,
            goal_progress_delta=1.0 / max(1, self.persona.browser_config.max_steps),
            completed_subgoals_add=[request.step_text] if step_status == "completed" else [],
            blocked_reason_after=error_message,
            requires_replan=before_hash != after_hash,
        )

        safety_check = {
            "decision": request.safety_decision,
            "policy_id": request.safety_policy_id,
            "rationale": request.safety_rationale,
            "confidence": 1.0,
            "trace_id": request.safety_trace_id,
        }
        tool_result = ToolResult(
            run_id=request.run_id,
            plan_id=request.plan_id,
            step_id=request.step_id,
            action_index=0,
            tool_call_id=f"tc_{request.step_id}_{self.step_count}",
            tool_name="browser.step",
            status=tool_status,
            output=None,
            error_code=error_code,
            error_message=error_message,
            refusal=refusal,
            safety_check=safety_check,
            page_before_url=before_url,
            page_after_url=after_url,
            page_changed=page_changed,
            observation_before_hash=before_hash,
            observation_after_hash=after_hash,
            latency_ms=latency_ms,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            metric_delta=float(self.current_metric_value) - float(request.persona_state.metric_value),
            issue_tags=list(new_issues),
            issue_evidence_bundle_id=evidence_bundle_id,
            requires_replan=before_hash != after_hash,
        )

        return StepExecutionResult(
            run_id=request.run_id,
            step_id=request.step_id,
            plan_step_status=step_status,
            run_status=run_status,
            summary=summary,
            tool_results=[tool_result],
            persona_delta=persona_delta,
            task_delta=task_delta,
            replan_required=task_delta.requires_replan,
            replan_hint="Observation fingerprint drift detected" if task_delta.requires_replan else None,
        )

    async def _run_with_flow_runtime(self) -> Dict[str, Any]:
        """Run agent through PlanningFlow while preserving legacy result schema."""
        settings = get_settings()
        goal_text = self.ai_instruction or "Complete the signup process"
        run_id = f"{self.test_id}:{self.persona.id}:{abs(hash(self.site_url)) % 100000}"
        self._log_flow_diagnostic(
            "flow_runtime_start",
            run_id=run_id,
            goal=goal_text,
            max_steps=self.persona.browser_config.max_steps,
            flow_max_actions_per_step=max(1, int(getattr(settings, "FLOW_MAX_ACTIONS_PER_STEP", 4))),
            flow_step_timeout_sec=max(1, int(getattr(settings, "FLOW_STEP_TIMEOUT_SEC", 120))),
            flow_persistence_enabled=bool(getattr(settings, "FLOW_PERSISTENCE_ENABLED", True)),
        )

        agent = self._build_observable_agent()
        # Must start browser session before calling agent.step() directly.
        # agent.run() does this internally, but the flow runtime calls step() directly.
        await agent.browser_session.start()
        persistence = None
        if bool(getattr(settings, "FLOW_PERSISTENCE_ENABLED", True)):
            try:
                persistence = FlowPersistenceRepository()
            except Exception as exc:
                self.logger.warning(f"Flow persistence init failed, using in-memory only: {exc}")

        flow = PlanningFlow(
            evidence_store=EvidenceStore(),
            persistence=persistence,
            event_callback=self._emit_flow_event,
        )
        self._flow_evidence_store = flow.evidence_store
        self._flow_agent = agent
        self._flow_managed = True

        try:
            flow_result = await flow.run(
                FlowRunRequest(
                    run_id=run_id,
                    goal=goal_text,
                    plan_steps=[goal_text],
                    persona_state=self._build_persona_snapshot(run_id),
                    task_state=self._build_task_snapshot(run_id, goal_text),
                    max_steps=self.persona.browser_config.max_steps,
                    test_id=self.test_id,
                    persona=self.persona.name,
                    site=self.site_url,
                    max_actions_per_step=max(1, int(getattr(settings, "FLOW_MAX_ACTIONS_PER_STEP", 4))),
                    step_timeout_sec=max(1, int(getattr(settings, "FLOW_STEP_TIMEOUT_SEC", 120))),
                ),
                execute_step=self._execute_flow_step,
            )

            completed = flow_result.run_status == "completed"
            if flow_result.run_status == "terminated_refusal":
                quit_reason = "Exceeded quit threshold"
            elif flow_result.run_status == "terminated_policy_block":
                quit_reason = "Policy blocked action"
            elif flow_result.run_status == "terminated_confirmation_required":
                quit_reason = "Confirmation required"
            elif flow_result.run_status == "terminated_abandoned":
                quit_reason = "Exceeded step budget"
            elif flow_result.run_status == "terminated_error":
                quit_reason = flow_result.summary
            else:
                quit_reason = None

            final_result = flow_result.summary
            reproduction_steps = self._extract_reproduction_steps()
            video_path = await self._handle_video_recording(has_issues=len(self.issues_detected) > 0 or not completed)

            await self._broadcast_summary(
                final_result=final_result,
                completed=completed,
                quit_reason=quit_reason,
                error=None if completed else quit_reason,
            )

            return {
                "persona": self.persona.name,
                "site": self.site_url,
                "target_id": self.target_id,
                "target_name": self.target_name,
                "completed": completed,
                "quit_reason": quit_reason,
                "steps_taken": self.step_count,
                "final_metric_value": self.current_metric_value,
                "issues_detected": self.issues_detected,
                "issue_evidence": [e.to_dict() for e in self.issue_evidence],
                "final_result": final_result,
                "thought_history": [e.model_dump() for e in self.thought_history],
                "reproduction_steps": reproduction_steps,
                "action_history": self.action_history,
                "video_path": video_path,
            }
        finally:
            self._flow_managed = False
            self._flow_agent = None

    async def _emit_flow_event(self, event: Dict[str, Any]) -> None:
        """Best-effort websocket emission for PlanningFlow state machine events."""
        if not self.websocket_callback:
            return
        try:
            await self.websocket_callback(event)
        except Exception as exc:
            self.logger.debug(f"Flow event websocket callback failed: {exc}")

    async def run(self) -> Dict[str, Any]:
        """
        Run the persona agent through the target flow.

        Returns:
            Dict with execution results (completion status, metrics, issues,
            reproduction_steps, and video_path if issues were found)
        """
        # Record start time for time requirement enforcement
        self._start_time = time.time()

        if self._is_flow_managed_enabled():
            return await self._run_with_flow_runtime()

        # Legacy runtime path
        agent = self._build_observable_agent()

        try:
            if self.navigation_controller:
                # Must start browser session before calling agent.step() directly.
                await agent.browser_session.start()
                # SOTA 4.7: Manual step loop with navigation decisions
                max_steps = self.persona.browser_config.max_steps
                for step_idx in range(max_steps):
                    await self._on_step_start(agent)

                    # Navigation decision
                    decision = self.navigation_controller.decide(
                        step=self.step_count,
                        current_plan_step=(
                            self.planning_agent.current_plan_step_text
                            if self.planning_agent else None
                        ),
                    )

                    self.logger.debug(
                        f"Step {self.step_count}: Nav decision={decision.reason} (use_llm={decision.use_llm})"
                    )

                    # Always use agent.step() for now (mechanical execution reserved for future)
                    await agent.step()

                    await self._on_step_end(agent)

                    # Track URL for stuck detection
                    if self._previous_url:
                        self.navigation_controller.record_url(self._previous_url)

                    if self.should_quit or agent.state.is_done:
                        break

                completed = not self.should_quit
                final_result = agent.state.last_result if hasattr(agent.state, 'last_result') else "Completed"

            else:
                # Original path: agent.run() manages the loop
                history = await agent.run(
                    on_step_start=self._on_step_start,
                    on_step_end=self._on_step_end,
                    max_steps=self.persona.browser_config.max_steps
                )
                completed = not self.should_quit
                final_result = history.final_result() if history else "Unknown"

            # Extract actual reproduction steps from browser history
            reproduction_steps = self._extract_reproduction_steps()

            # Handle video recording based on issues detected
            video_path = await self._handle_video_recording(has_issues=len(self.issues_detected) > 0)

            # Gather Sprint 1 monitoring summaries
            network_errors_list = self.network_monitor.get_errors_as_dicts() if self.network_monitor else []
            network_summary = self.network_monitor.get_summary() if self.network_monitor else None
            perf_summary = self.performance_monitor.get_summary() if self.performance_monitor else None
            a11y_summary = self.accessibility_auditor.get_summary() if self.accessibility_auditor else None

            # Run exit diagnosis if agent quit early
            exit_diagnosis = None
            if self.should_quit or not completed:
                try:
                    diagnoser = ExitDiagnoser()
                    confusion_data = self.state_manager._faculty_state.get("confusion_data")
                    net_profile = self.network_profile.value if self.network_profile else None
                    exit_diagnosis = diagnoser.diagnose(
                        thought_history=[e.model_dump() for e in self.thought_history],
                        action_history=self.action_history,
                        confusion_data=confusion_data,
                        network_profile=net_profile,
                        network_errors=network_errors_list,
                    ).to_dict()
                    self.logger.info(
                        f"Exit diagnosis: {exit_diagnosis['primary_category']} "
                        f"(confidence={exit_diagnosis['confidence']})"
                    )
                except Exception as diag_err:
                    self.logger.warning(f"Exit diagnosis failed: {diag_err}")

            # Completion verification (Feature 20)
            completion_result = None
            settings = get_settings()
            if settings.COMPLETION_VERIFY_ENABLED:
                try:
                    verifier = CompletionVerifier()
                    final_url = self.action_history[-1].get("url", "") if self.action_history else ""
                    completion_result = verifier.verify(
                        thought_history=[e.model_dump() for e in self.thought_history],
                        action_history=self.action_history,
                        initial_url=self.site_url,
                        final_url=final_url,
                        network_errors=network_errors_list,
                        agent_completed=completed,
                        agent_quit=self.should_quit,
                    ).to_dict()
                    self.logger.info(
                        f"Completion: {completion_result['final_state']} "
                        f"(confidence={completion_result['confidence']})"
                    )
                except Exception as cv_err:
                    self.logger.warning(f"Completion verification failed: {cv_err}")

            # Detach monitors
            if self.network_monitor:
                await self.network_monitor.detach()

            # Create and broadcast summary
            await self._broadcast_summary(
                final_result=final_result or "Agent completed",
                completed=completed,
                quit_reason="Exceeded quit threshold" if self.should_quit else None,
                error=None
            )

            # Final checkpoint: mark agent as completed
            try:
                await self._persist_checkpoint()
                await self._checkpoint_repo.mark_completed(
                    self.test_id, self.persona.name, self.site_url
                )
            except Exception:
                pass  # Non-fatal

            return {
                "persona": self.persona.name,
                "site": self.site_url,
                "target_id": self.target_id,
                "target_name": self.target_name,
                "completed": completed,
                "quit_reason": "Exceeded quit threshold" if self.should_quit else None,
                "steps_taken": self.step_count,
                "final_metric_value": self.current_metric_value,
                "issues_detected": self.issues_detected,
                "issue_evidence": [e.to_dict() for e in self.issue_evidence],
                "final_result": final_result,
                "thought_history": [e.model_dump() for e in self.thought_history],
                "reproduction_steps": reproduction_steps,
                "action_history": self.action_history,
                "video_path": video_path,
                "exit_diagnosis": exit_diagnosis,
                "completion_verification": completion_result,
                "network_summary": network_summary,
                "performance_summary": perf_summary,
                "accessibility_summary": a11y_summary,
            }

        except Exception as e:
            self.logger.error(f"Agent error for {self.persona.name} on {self.site_url}: {e}", exc_info=True)

            # Crash resilience: persist checkpoint with error state
            try:
                await self._persist_checkpoint(on_error=str(e))
            except Exception:
                pass  # Never let checkpoint failure mask the original error

            # For errors, always try to save video for debugging
            video_path = await self._handle_video_recording(has_issues=True)
            reproduction_steps = self._extract_reproduction_steps()

            # Gather monitoring data even on error
            network_summary = self.network_monitor.get_summary() if self.network_monitor else None
            perf_summary = self.performance_monitor.get_summary() if self.performance_monitor else None
            a11y_summary = self.accessibility_auditor.get_summary() if self.accessibility_auditor else None
            if self.network_monitor:
                await self.network_monitor.detach()

            # Create and broadcast error summary (protected to avoid masking original error)
            try:
                await self._broadcast_summary(
                    final_result=f"Agent encountered an error: {e}",
                    completed=False,
                    quit_reason=None,
                    error=str(e)
                )
            except Exception as broadcast_err:
                self.logger.error(f"Failed to broadcast error summary: {broadcast_err}")

            return {
                "persona": self.persona.name,
                "site": self.site_url,
                "target_id": self.target_id,
                "target_name": self.target_name,
                "completed": False,
                "error": str(e),
                "steps_taken": self.step_count,
                "final_metric_value": self.current_metric_value,
                "issues_detected": self.issues_detected,
                "issue_evidence": [e.to_dict() for e in self.issue_evidence],
                "thought_history": [e.model_dump() for e in self.thought_history],
                "reproduction_steps": reproduction_steps,
                "action_history": self.action_history,
                "video_path": video_path,
                "network_summary": network_summary,
                "performance_summary": perf_summary,
                "accessibility_summary": a11y_summary,
            }

    async def _broadcast_summary(
        self,
        final_result: str,
        completed: bool,
        quit_reason: Optional[str],
        error: Optional[str]
    ):
        """
        Create a summary thought entry and broadcast it as the final WebSocket update.

        Args:
            final_result: The agent's final result text
            completed: Whether the agent completed successfully
            quit_reason: Reason for quitting (if applicable)
            error: Error message (if applicable)
        """
        last_url = self.thought_history[-1].current_url if self.thought_history else self.site_url

        # Build evaluation line
        if error:
            eval_text = f"Error: {error}"
        elif completed:
            eval_text = "Completed successfully"
        else:
            eval_text = f"Quit: {quit_reason}" if quit_reason else "Did not complete"

        issues_text = "; ".join(self.issues_detected) if self.issues_detected else "None"

        summary_entry = AgentThoughtEntry(
            step_number=self.step_count + 1,
            timestamp=datetime.now(timezone.utc).isoformat(),
            current_url=last_url,
            thought=final_result,
            evaluation=eval_text,
            memory=f"Total steps: {self.step_count}. Issues found: {len(self.issues_detected)}. Issues: {issues_text}",
            next_goal="",
            action="done",
            metric_value=self.current_metric_value,
            issue_detected=None,
            screenshot="",
            is_summary=True
        )
        self.thought_history.append(summary_entry)

        if self.websocket_callback:
            try:
                update = AgentUpdate(
                    persona=self.persona.name,
                    site=self.site_url,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    current_url=last_url,
                    screenshot="",
                    thought=final_result,
                    metric_value=self.current_metric_value,
                    metric_name=self.persona.metric_name,
                    issue_detected=None,
                    step_number=self.step_count + 1,
                    thought_history=[e.model_dump() for e in self.thought_history],
                    is_done=True,
                    target_id=self.target_id,
                    target_name=self.target_name,
                )
                await self.websocket_callback(update.model_dump())
            except Exception as e:
                self.logger.error(f"Summary broadcast error: {e}")

    async def _simulate_mouse_movement(self, agent: Agent):
        """
        Simulate human-like mouse movement via CDP Input.dispatchMouseEvent.

        Moves the mouse through several random waypoints with slight pauses,
        mimicking natural cursor drift that bot detectors look for.

        Uses browser-use's public get_or_create_cdp_session() API.
        """
        try:
            if not agent.browser_session:
                return

            # Get CDP session via public API
            cdp_session = await agent.browser_session.get_or_create_cdp_session()
            if not cdp_session:
                return

            # Generate 3-6 random waypoints within the viewport
            vw = self.viewport.get("width", 393)
            vh = self.viewport.get("height", 852)
            num_points = random.randint(3, 6)
            points = [
                (random.randint(20, vw - 23), random.randint(50, vh - 52))
                for _ in range(num_points)
            ]

            for x, y in points:
                await cdp_session.send("Input.dispatchMouseEvent", {
                    "type": "mouseMoved",
                    "x": x,
                    "y": y,
                })
                await asyncio.sleep(random.uniform(0.02, 0.08))

        except Exception as e:
            # Non-critical — don't let mouse simulation errors break the test
            self.logger.debug(f"Mouse simulation skipped: {e}")

    async def _apply_network_throttling(self, agent: Agent):
        """
        Apply network throttling via CDP before agent navigation.

        Args:
            agent: browser-use Agent instance
        """
        from backend.utils.network_profiles import apply_network_throttling_cdp

        if not self.network_profile or not self.browser_session:
            return

        self.logger.info(f"Applying network profile: {self.network_profile.value}")
        success = await apply_network_throttling_cdp(
            self.browser_session,
            self.network_profile
        )

        if not success:
            self.logger.warning("Throttling failed - continuing at full speed")

    def _extract_reproduction_steps(self) -> List[str]:
        """
        Extract human-readable reproduction steps from actual browser action history.

        Unlike AI-generated guesses, these are the REAL actions taken by the agent.

        Returns:
            List of human-readable steps for bug reproduction
        """
        if not self.action_history:
            return ["No actions recorded"]

        steps = []
        prev_url = None

        for action_entry in self.action_history:
            action = action_entry.get("action", "")
            url = action_entry.get("url", "")

            # Handle URL navigation
            if url != prev_url:
                if prev_url is None:
                    steps.append(f"Navigate to {url}")
                else:
                    steps.append(f"Page changed to {url}")
                prev_url = url

            # Parse action text to human-readable format
            step = self._parse_action_to_step(action)
            if step:
                steps.append(step)

        return steps if steps else ["Session recorded but no specific actions identified"]

    def _parse_action_to_step(self, action_text: str) -> Optional[str]:
        """
        Parse browser-use action string into human-readable step.

        Args:
            action_text: Raw action string from browser-use agent

        Returns:
            Human-readable step description or None if not parseable
        """
        if not action_text:
            return None

        action_lower = action_text.lower()

        # Parse common action patterns
        if "click" in action_lower:
            # Extract element info if available
            if "element" in action_lower:
                # Try to extract element description
                return f"Click on {self._extract_element_info(action_text)}"
            return "Click on element"

        if "type" in action_lower or "input" in action_lower or "fill" in action_lower:
            return "Enter text in form field"

        if "scroll" in action_lower:
            if "down" in action_lower:
                return "Scroll down the page"
            elif "up" in action_lower:
                return "Scroll up the page"
            return "Scroll on the page"

        if "navigate" in action_lower or "goto" in action_lower or "go_to" in action_lower:
            return "Navigate to URL"

        if "wait" in action_lower:
            return "Wait for page to load"

        if "select" in action_lower:
            return "Select option from dropdown"

        if "hover" in action_lower:
            return "Hover over element"

        if "submit" in action_lower:
            return "Submit form"

        # Fallback: return truncated action text
        return action_text[:100] if len(action_text) > 100 else action_text

    def _extract_element_info(self, action_text: str) -> str:
        """Extract element description from action text."""
        # Simple extraction - look for common patterns
        import re

        # Look for text content
        text_match = re.search(r'text[=:]\s*["\']?([^"\']+)["\']?', action_text, re.IGNORECASE)
        if text_match:
            return f'"{text_match.group(1)}"'

        # Look for id or class
        id_match = re.search(r'id[=:]\s*["\']?([^"\']+)["\']?', action_text, re.IGNORECASE)
        if id_match:
            return f'element with id "{id_match.group(1)}"'

        # Look for button, link, etc.
        if "button" in action_text.lower():
            return "button"
        if "link" in action_text.lower():
            return "link"
        if "input" in action_text.lower():
            return "input field"

        return "element"

    async def _handle_video_recording(self, has_issues: bool) -> Optional[str]:
        """
        Create animated GIF from saved screenshots as video evidence.

        Uses screenshot_recorder to stitch saved screenshots into a GIF.
        - If issues detected: create and SAVE the GIF
        - If no issues: clean up screenshots to save storage

        Args:
            has_issues: Whether any issues were detected during the run

        Returns:
            Path to saved GIF if issues found, None otherwise
        """
        if not self.enable_recording or not self._screenshot_dir:
            return None

        if not self._screenshot_dir.exists():
            return None

        screenshot_files = sorted(self._screenshot_dir.glob("*.png"))
        if not screenshot_files:
            self.logger.debug("No screenshots saved for GIF creation")
            return None

        if has_issues:
            # Read screenshots from disk and stitch into GIF
            import base64
            screenshots_b64 = []
            for f in screenshot_files:
                try:
                    with open(f, "rb") as fh:
                        screenshots_b64.append(base64.b64encode(fh.read()).decode())
                except Exception as e:
                    self.logger.warning(f"Failed to read screenshot {f}: {e}")

            safe_persona = self.persona.name.replace(" ", "_").lower()
            safe_site = self.site_url.replace("https://", "").replace("http://", "").replace("/", "_")[:30]
            gif_filename = f"{self.test_id}_{safe_persona}_{safe_site}.gif"
            gif_path = str(RECORDINGS_DIR / gif_filename)

            from backend.utils.screenshot_recorder import stitch_screenshots_to_gif
            result = stitch_screenshots_to_gif(screenshots_b64, gif_path)

            if result:
                self.video_path = result
                self.logger.info(f"GIF recording saved ({len(screenshots_b64)} frames): {result}")
            else:
                self.logger.warning("Failed to create GIF from screenshots")

            # Clean up individual screenshot files
            self._cleanup_screenshot_dir()
            return result
        else:
            # No issues — clean up screenshots
            self._cleanup_screenshot_dir()
            return None

    def _save_screenshot_to_disk(self, screenshot_b64: str) -> None:
        """Save a screenshot to disk for later GIF stitching.

        Only saves every Nth screenshot to avoid excessive disk I/O.
        """
        self._screenshot_count += 1
        if self._screenshot_count % self._screenshot_save_interval != 0:
            return

        if not self._screenshot_dir:
            safe_persona = self.persona.name.replace(" ", "_").lower()
            self._screenshot_dir = RECORDINGS_DIR / f"frames_{self.test_id}_{safe_persona}"
            self._screenshot_dir.mkdir(parents=True, exist_ok=True)

        try:
            import base64 as b64module
            data = screenshot_b64
            if "," in data:
                data = data.split(",", 1)[1]
            raw = b64module.b64decode(data)
            path = self._screenshot_dir / f"frame_{self._screenshot_count:04d}.png"
            with open(path, "wb") as f:
                f.write(raw)
        except Exception as e:
            self.logger.debug(f"Failed to save screenshot frame: {e}")

    def _cleanup_screenshot_dir(self) -> None:
        """Remove temporary screenshot directory."""
        if self._screenshot_dir and self._screenshot_dir.exists():
            try:
                import shutil as shu
                shu.rmtree(str(self._screenshot_dir), ignore_errors=True)
            except Exception:
                pass
