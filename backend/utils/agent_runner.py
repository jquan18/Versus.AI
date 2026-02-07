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
from datetime import datetime
from typing import Optional, Callable, Dict, Any
from browser_use import Agent

from backend.models import Persona, AgentUpdate
from backend.utils.persona_prompt_builder import PersonaPromptBuilder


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
        websocket_callback: Optional[Callable] = None
    ):
        """
        Initialize PersonaAgent.

        Args:
            persona: Persona configuration
            site_url: Target site URL to test
            llm: LangChain LLM instance (ChatGoogle, ChatOpenAI, etc)
            websocket_callback: Async function to broadcast updates
        """
        self.persona = persona
        self.site_url = site_url
        self.llm = llm
        self.websocket_callback = websocket_callback

        # Tracking state
        self.current_metric_value = 0  # Starts at 0, increases with frustration
        self.step_count = 0
        self.issues_detected = []
        self.should_quit = False

        # Build persona-specific system prompt
        prompt_builder = PersonaPromptBuilder()
        self.system_prompt = prompt_builder.build_prompt(persona)

        # Task description for the agent
        self.task = self._build_task_description()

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

        # Get browser state
        try:
            state = await agent.browser_session.get_browser_state_summary()
            current_url = state.url if state else self.site_url
        except:
            current_url = self.site_url

        # Extract thought from agent's last reasoning
        thought = "Processing..."
        if agent.history and agent.history.model_thoughts():
            thoughts = agent.history.model_thoughts()
            if thoughts:
                last_thought = thoughts[-1]
                # Extract thinking field from AgentBrain object
                if hasattr(last_thought, 'thinking'):
                    thought = last_thought.thinking
                elif hasattr(last_thought, 'next_goal'):
                    thought = last_thought.next_goal

        # Take screenshot
        screenshot_b64 = None
        try:
            screenshots = agent.history.screenshots()
            if screenshots:
                screenshot_b64 = screenshots[-1]
        except Exception as e:
            print(f"Screenshot error: {e}")

        # Update metric value based on triggers
        issue_detected = self._check_triggers(thought, current_url)
        if issue_detected:
            self.current_metric_value = min(10, self.current_metric_value + 1)
            self.issues_detected.append(issue_detected)

        # Check quit threshold
        if self.current_metric_value >= self.persona.quit_threshold:
            self.should_quit = True
            agent.pause()

        # Stream update via WebSocket
        if self.websocket_callback:
            update = AgentUpdate(
                persona=self.persona.name,
                site=self.site_url,
                timestamp=datetime.utcnow().isoformat() + "Z",
                current_url=current_url,
                screenshot=screenshot_b64 or "",
                thought=thought,
                metric_value=self.current_metric_value,
                metric_name=self.persona.metric_name,
                issue_detected=issue_detected,
                step_number=self.step_count
            )
            await self.websocket_callback(update.model_dump())

    def _check_triggers(self, thought: str, current_url: str) -> Optional[str]:
        """
        Check if any persona triggers are present in current state.

        Args:
            thought: Agent's current thought/reasoning
            current_url: Current page URL

        Returns:
            Issue description if trigger detected, None otherwise
        """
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
        # Create browser-use Agent with persona prompt
        agent = Agent(
            task=self.task,
            llm=self.llm,
            extend_system_message=self.system_prompt,
            use_vision=True  # Enable vision for screenshot analysis
        )

        # Inject browser context (browser-use will use this instead of creating new one)
        # Note: browser-use API may require setting browser_session manually
        # For now, we'll run with default and let browser-use manage it
        # TODO: Investigate browser-use API for context injection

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
                "final_result": final_result
            }

        except Exception as e:
            print(f"Agent error for {self.persona.name} on {self.site_url}: {e}")
            return {
                "persona": self.persona.name,
                "site": self.site_url,
                "completed": False,
                "error": str(e),
                "steps_taken": self.step_count,
                "final_metric_value": self.current_metric_value,
                "issues_detected": self.issues_detected
            }
