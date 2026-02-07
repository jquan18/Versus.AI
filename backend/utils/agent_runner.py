"""
PersonaAgent - Wrapper around browser-use Agent with persona-specific behavior.

Handles:
- Persona system prompt injection
- Real-time streaming via WebSocket
- Metric tracking (frustration, impatience, alarm_level)
- Screenshot capture and thought extraction
- Quit threshold enforcement
"""
import base64
import logging
from datetime import datetime
from typing import Optional, Callable, Dict, Any
from browser_use import Agent, Browser

from backend.models import Persona, AgentUpdate, AgentThoughtEntry
from backend.utils.persona_prompt_builder import PersonaPromptBuilder
from backend.utils.network_profiles import NetworkProfile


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
        network_profile: Optional[NetworkProfile] = None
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
        """
        self.persona = persona
        self.site_url = site_url
        self.llm = llm
        self.websocket_callback = websocket_callback
        self.browser_session = browser_session
        self.network_profile = network_profile

        # Tracking state
        self.current_metric_value = 0  # Starts at 0, increases with frustration
        self.step_count = 0
        self.issues_detected = []
        self.should_quit = False
        self._throttling_applied = False
        self.thought_history: list[AgentThoughtEntry] = []

        # Build persona-specific system prompt
        prompt_builder = PersonaPromptBuilder()
        self.system_prompt = prompt_builder.build_prompt(persona)

        # Task description for the agent
        self.task = self._build_task_description()

        # Logger
        self.logger = logging.getLogger(f"{__name__}.{persona.name}")

    def _build_task_description(self) -> str:
        """
        Build task description for browser-use Agent.

        Returns:
            Task string with persona context and goal
        """
        return f"""
You are {self.persona.name}, a {self.persona.age}-year-old user testing the signup flow at {self.site_url}.

Your goal: Complete the signup process while staying in character as someone with these traits:
{self.persona.traits}

Your triggers (things that frustrate you):
{', '.join(self.persona.triggers)}

Start by navigating to {self.site_url} and attempt to complete the signup flow.
Think out loud about your experience and report any issues you encounter.
"""

    async def _on_step_end(self, agent: Agent):
        """
        Hook called after each browser action.

        Captures state, takes screenshot, extracts thought, and streams update.
        """
        self.step_count += 1

        # Apply network throttling on first step (browser is now started)
        if not self._throttling_applied and self.network_profile and self.browser_session:
            self._throttling_applied = True
            await self._apply_network_throttling(agent)

        # Get browser state
        try:
            state = await agent.browser_session.get_browser_state_summary()
            current_url = state.url if state else self.site_url
        except:
            current_url = self.site_url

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
                # Extract thinking field from AgentBrain object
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

        # Take screenshot
        screenshot_b64 = None
        try:
            screenshots = agent.history.screenshots()
            if screenshots:
                raw_b64 = screenshots[-1]
                if raw_b64:
                    # Add data URL prefix so frontend <img> can render it
                    screenshot_b64 = f"data:image/png;base64,{raw_b64}"
        except Exception as e:
            self.logger.error(f"Screenshot error: {e}", exc_info=True)

        # Update metric value based on triggers
        thought = thought if thought else ""
        issue_detected = self._check_triggers(thought, current_url)
        if issue_detected:
            self.current_metric_value = min(10, self.current_metric_value + 1)
            self.issues_detected.append(issue_detected)

        # Check quit threshold
        if self.current_metric_value >= self.persona.quit_threshold:
            self.should_quit = True
            agent.pause()

        # Accumulate thought history entry
        thought_entry = AgentThoughtEntry(
            step_number=self.step_count,
            timestamp=datetime.utcnow().isoformat() + "Z",
            current_url=current_url,
            thought=thought or "",
            evaluation=evaluation,
            memory=memory,
            next_goal=next_goal,
            action=action_text,
            metric_value=self.current_metric_value,
            issue_detected=issue_detected
        )
        self.thought_history.append(thought_entry)

        # Stream update via WebSocket
        if self.websocket_callback:
            update = AgentUpdate(
                persona=self.persona.name,
                site=self.site_url,
                timestamp=datetime.utcnow().isoformat() + "Z",
                current_url=current_url,
                screenshot=screenshot_b64 or "",
                thought=thought or "",
                metric_value=self.current_metric_value,
                metric_name=self.persona.metric_name,
                issue_detected=issue_detected,
                step_number=self.step_count,
                thought_history=[e.model_dump() for e in self.thought_history]
            )
            await self.websocket_callback(update.model_dump())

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

        for trigger in self.persona.triggers:
            trigger_lower = trigger.lower()

            # Simple keyword matching
            if trigger_lower in thought_lower:
                return f"Detected: {trigger}"

            # URL-based checks
            if "non-https" in trigger_lower and not current_url.startswith("https://"):
                return "Non-HTTPS connection detected"

        return None

    async def run(self) -> Dict[str, Any]:
        """
        Run the persona agent through the signup flow.

        Returns:
            Dict with execution results (completion status, metrics, issues)
        """
        # Create browser-use Agent with persona prompt and its own browser
        agent = Agent(
            task=self.task,
            llm=self.llm,
            extend_system_message=self.system_prompt,
            use_vision=True,  # Enable vision for screenshot analysis
            browser_session=self.browser_session  # Each agent has its own browser
        )

        # Run agent with lifecycle hook
        # Network throttling is applied inside _on_step_end on first step
        # (after browser is started and CDP session is available)

        # Run agent with lifecycle hook
        try:
            history = await agent.run(
                on_step_end=self._on_step_end,
                max_steps=self.persona.browser_config.max_steps
            )

            # Determine completion status
            completed = not self.should_quit
            final_result = history.final_result() if history else "Unknown"

            return {
                "persona": self.persona.name,
                "site": self.site_url,
                "completed": completed,
                "quit_reason": "Exceeded quit threshold" if self.should_quit else None,
                "steps_taken": self.step_count,
                "final_metric_value": self.current_metric_value,
                "issues_detected": self.issues_detected,
                "final_result": final_result,
                "thought_history": [e.model_dump() for e in self.thought_history]
            }

        except Exception as e:
            self.logger.error(f"Agent error for {self.persona.name} on {self.site_url}: {e}", exc_info=True)
            return {
                "persona": self.persona.name,
                "site": self.site_url,
                "completed": False,
                "error": str(e),
                "steps_taken": self.step_count,
                "final_metric_value": self.current_metric_value,
                "issues_detected": self.issues_detected,
                "thought_history": [e.model_dump() for e in self.thought_history]
            }

        # NOTE: No finally block with browser cleanup
        # Browser is managed by test orchestrator when using shared browser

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
