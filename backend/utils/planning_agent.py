"""
Planning agent for strategic navigation.
Generates 3-5 step plans injected into browser-use task prompt.
Papers: WebPilot, SeeAct
"""
import json
import logging
from typing import Optional, List

from openai import AsyncOpenAI
from pydantic import BaseModel, TypeAdapter

from backend.utils.openai_compat import token_limit_kwargs

logger = logging.getLogger(__name__)


class PlanStep(BaseModel):
    """A single structured plan step with action type hints."""
    description: str
    action_type: str  # click, fill, scroll, navigate, wait, verify
    target_hint: str  # e.g. "'Sign Up' button", "email field"


plan_adapter = TypeAdapter(List[PlanStep])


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
        self._current_plan: List[PlanStep] = []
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
        """Generate a new 3-5 step navigation plan as structured JSON.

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

Generate a plan of 3-5 concrete navigation steps as a JSON array.

Rules:
- Be specific (e.g., "Click the 'Sign Up' button" not "Navigate to signup")
- Consider the persona's archetype ({self.archetype}) in priorities
- If on a form page, plan field-by-field completion
- If stuck, suggest alternative approaches
- action_type must be one of: click, fill, scroll, navigate, wait, verify
- Return ONLY a valid JSON array, no markdown or other text

Example:
[
  {{"description": "Fill in the email field with a test email", "action_type": "fill", "target_hint": "email input field"}},
  {{"description": "Fill in the password field", "action_type": "fill", "target_hint": "password input field"}},
  {{"description": "Click the Create Account button", "action_type": "click", "target_hint": "'Create Account' button"}}
]"""

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                **token_limit_kwargs(self.model, 400),
            )

            plan_text = response.choices[0].message.content.strip()

            # Handle markdown code blocks
            if plan_text.startswith("```"):
                plan_text = plan_text.split("```")[1]
                if plan_text.startswith("json"):
                    plan_text = plan_text[4:]
                plan_text = plan_text.strip()

            # Try structured JSON parsing first
            try:
                steps = plan_adapter.validate_json(plan_text)
            except Exception:
                # Fallback: try json.loads then manual construction
                try:
                    raw = json.loads(plan_text)
                    steps = [
                        PlanStep(
                            description=s.get("description", str(s)),
                            action_type=s.get("action_type", "click"),
                            target_hint=s.get("target_hint", ""),
                        )
                        for s in raw
                    ]
                except (json.JSONDecodeError, TypeError):
                    # Final fallback: parse as numbered list
                    steps = []
                    for line in plan_text.split("\n"):
                        line = line.strip()
                        if line and line[0].isdigit():
                            cleaned = line.lstrip("0123456789").lstrip(".)- ").strip()
                            if cleaned:
                                steps.append(PlanStep(
                                    description=cleaned,
                                    action_type="click",
                                    target_hint="",
                                ))

            if steps:
                self._current_plan = steps[:5]  # Cap at 5 steps
                self._plan_step_index = 0
                self._last_plan_step = step
                self.logger.info(f"New plan ({len(steps)} steps): {[s.description for s in steps]}")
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
            return self._current_plan[self._plan_step_index].description
        return None

    @property
    def current_plan_step(self) -> Optional[PlanStep]:
        """Get the current PlanStep object, or None if no active plan."""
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
            lines.append(f"{status} {i+1}. [{step.action_type}] {step.description} (target: {step.target_hint})")

        if self._plan_step_index < len(self._current_plan):
            lines.append(f"\nFocus on step {self._plan_step_index + 1} next.")

        return "\n".join(lines)
