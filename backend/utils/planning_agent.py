"""
Planning agent for strategic navigation.
Generates 3-5 step plans injected into browser-use task prompt.
Papers: WebPilot, SeeAct
"""
import logging
from typing import Optional, List

from openai import AsyncOpenAI

logger = logging.getLogger(__name__)


class PlanningAgent:
    """Generates strategic navigation plans for persona agents.

    Plans are 3-5 steps, regenerated on triggers.
    Plan text is capped at 500 tokens to avoid bloating context.
    """

    def __init__(
        self,
        persona_name: str,
        archetype: str,
        goal: str,
        llm_client: AsyncOpenAI,
        model: str = "gpt-4.1-mini",
    ):
        self.persona_name = persona_name
        self.archetype = archetype
        self.goal = goal
        self.client = llm_client
        self.model = model
        self._current_plan: List[str] = []
        self._plan_step_index: int = 0
        self._last_plan_step: int = -1
        self._consecutive_failures: int = 0
        self._force_replan: bool = False
        self.logger = logging.getLogger(f"{__name__}.{persona_name}")

    def should_replan(self, step: int) -> bool:
        """Determine if a new plan should be generated."""
        # Initial plan
        if step == 0:
            return True
        # Forced replan (from CHANGE_STRATEGY verdict)
        if self._force_replan:
            self._force_replan = False
            return True
        # Every 5 steps
        if step - self._last_plan_step >= 5:
            return True
        # After 2 consecutive failures
        if self._consecutive_failures >= 2:
            self._consecutive_failures = 0
            return True
        # Plan exhausted
        if self._plan_step_index >= len(self._current_plan):
            return True
        return False

    def record_action_outcome(self, succeeded: bool) -> None:
        """Track consecutive failures for replan trigger."""
        if succeeded:
            self._consecutive_failures = 0
            self._plan_step_index += 1
        else:
            self._consecutive_failures += 1

    def trigger_replan(self) -> None:
        """Force replan on next should_replan() check (called from CHANGE_STRATEGY)."""
        self._force_replan = True

    async def generate_plan(
        self,
        step: int,
        current_url: str,
        progress_summary: str,
        page_summary: str = "",
        kb_context: str = "",
    ) -> None:
        """Generate a new 3-5 step navigation plan.

        Args:
            step: Current step number
            current_url: Current page URL
            progress_summary: Compressed progress from state manager
            page_summary: Simplified HTML or page description
            kb_context: Knowledge base context (known elements)
        """
        prompt = f"""You are a navigation planner for a {self.archetype} UX testing agent named {self.persona_name}.

Goal: {self.goal}
Current URL: {current_url}
Progress: {progress_summary}
Step: {step}

{f"Known elements on this page:{chr(10)}{kb_context}" if kb_context else ""}
{f"Page summary:{chr(10)}{page_summary[:500]}" if page_summary else ""}

Generate a plan of 3-5 concrete navigation steps to make progress toward the goal.
Each step should be a single, actionable instruction.

Rules:
- Be specific (e.g., "Click the 'Sign Up' button" not "Navigate to signup")
- Consider the persona's archetype ({self.archetype}) in priorities
- If on a form page, plan field-by-field completion
- If stuck, suggest alternative approaches
- Return ONLY a numbered list, nothing else

Example:
1. Fill in the email field with a test email
2. Fill in the password field
3. Click the 'Create Account' button
4. Wait for the confirmation page
5. Verify account creation succeeded"""

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=300,
            )

            plan_text = response.choices[0].message.content.strip()

            # Parse numbered list
            steps = []
            for line in plan_text.split("\n"):
                line = line.strip()
                if line and line[0].isdigit():
                    # Remove leading number and punctuation
                    cleaned = line.lstrip("0123456789").lstrip(".)- ").strip()
                    if cleaned:
                        steps.append(cleaned)

            if steps:
                self._current_plan = steps[:5]  # Cap at 5 steps
                self._plan_step_index = 0
                self._last_plan_step = step
                self.logger.info(f"New plan ({len(steps)} steps): {steps}")
            else:
                self.logger.warning("Plan generation returned no parseable steps")

        except Exception as e:
            self.logger.warning(f"Plan generation failed: {e}")

    @property
    def current_plan_step_text(self) -> Optional[str]:
        """Get the text of the current plan step, or None if no active plan."""
        if (
            self._current_plan
            and self._plan_step_index < len(self._current_plan)
        ):
            return self._current_plan[self._plan_step_index]
        return None

    def format_plan_for_prompt(self) -> str:
        """Format current plan as context for LLM prompt. Capped at ~500 tokens."""
        if not self._current_plan:
            return ""

        lines = ["## Current Navigation Plan"]
        for i, step in enumerate(self._current_plan):
            if i < self._plan_step_index:
                status = "\u2713"
            elif i == self._plan_step_index:
                status = "\u2192"
            else:
                status = " "
            lines.append(f"{status} {i+1}. {step}")

        if self._plan_step_index < len(self._current_plan):
            lines.append(f"\nFocus on step {self._plan_step_index + 1} next.")

        return "\n".join(lines)
