"""
ReflectionLoop - Two-tier self-correction mechanism.

Phase 3 of the Persona Engine transformation. Prevents stuck loops,
dead-ends, and metric inconsistencies via:
1. Fast rule-based checks every step (<5ms)
2. Periodic LLM reflection (throttled by semaphore across agents)

Key design decisions (from validation):
- sanitize_dom_text() on all DOM strings before LLM prompts
- asyncio.Semaphore(2) limits concurrent LLM reflections across 6 agents
- ReflectionLoop accesses PersonaStateManager via public API only (is_stuck, get_stuck_actions)
- action_succeeded inference is done by caller and passed as bool
"""
import asyncio
import logging
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from browser_use.llm.messages import UserMessage

from backend.utils.hybrid_page_context import PageContext, sanitize_dom_text

logger = logging.getLogger(__name__)


class ReflectionVerdict(str, Enum):
    """What the reflection recommends.

    ADJUST_METRIC is only triggered by rule-based checks (metric divergence),
    not by LLM reflection. The LLM prompt intentionally omits it to keep
    responses focused on actionable verdicts.
    """
    CONTINUE = "continue"
    RETRY_ACTION = "retry_action"
    CHANGE_STRATEGY = "change_strategy"
    ADJUST_METRIC = "adjust_metric"  # Rule-based only (metric divergence)
    QUIT_GRACEFULLY = "quit_gracefully"


@dataclass
class ReflectionResult:
    """Result of a reflection check."""
    verdict: ReflectionVerdict = ReflectionVerdict.CONTINUE
    reason: str = ""
    suggested_metric: Optional[int] = None
    guidance: str = ""  # Injected into next step's context


class ReflectionLoop:
    """Two-tier self-correction: rule-based + periodic LLM reflection.

    Rule-based checks run every step (<5ms). LLM reflection runs
    periodically, throttled by a shared semaphore.
    """

    def __init__(
        self,
        llm=None,
        reflection_interval: int = 3,
        llm_reflection_interval: int = 6,
        semaphore: Optional[asyncio.Semaphore] = None,
    ):
        self.llm = llm
        self.reflection_interval = reflection_interval
        self.llm_reflection_interval = llm_reflection_interval
        self._semaphore = semaphore or asyncio.Semaphore(2)

        # Tracking state
        self._consecutive_failures = 0
        self._url_history: list[str] = []
        self._last_reflection_step = 0

    def should_reflect(
        self,
        step: int,
        url: str,
        action_succeeded: bool,
        obj_metric: float,
        subj_metric: float,
    ) -> bool:
        """Check if reflection should run this step."""
        # Track URL history for stuck detection
        self._url_history.append(url)
        if len(self._url_history) > 20:
            self._url_history = self._url_history[-20:]

        # Track consecutive failures
        if not action_succeeded:
            self._consecutive_failures += 1
        else:
            self._consecutive_failures = 0

        # Interval trigger
        if step % self.reflection_interval == 0:
            return True

        # Stuck trigger: same URL for 5+ consecutive steps
        if len(self._url_history) >= 5 and len(set(self._url_history[-5:])) == 1:
            return True

        # Failure trigger
        if not action_succeeded:
            return True

        # Divergence trigger: |objective - subjective| >= 3
        if abs(obj_metric - subj_metric) >= 3:
            return True

        return False

    async def reflect(
        self,
        step: int,
        persona_state,  # PersonaStateManager (avoid circular import)
        page_context: Optional[PageContext],
        recent_actions: list,
        thought: str,
        obj_metric: float,
        subj_metric: float,
    ) -> ReflectionResult:
        """Run reflection checks (rule-based, then optionally LLM).

        Args:
            step: Current step number
            persona_state: PersonaStateManager instance
            page_context: Current PageContext (may be None)
            recent_actions: Last 5 actions
            thought: Agent's current thought
            obj_metric: Objective metric value
            subj_metric: Subjective metric value

        Returns:
            ReflectionResult with verdict and optional guidance
        """
        # Always run rule-based checks first
        result = self._rule_based_reflection(
            step, persona_state, page_context, obj_metric, subj_metric
        )

        if result.verdict != ReflectionVerdict.CONTINUE:
            self._last_reflection_step = step
            return result

        # If rules found nothing and it's time for LLM reflection
        if (
            self.llm
            and step % self.llm_reflection_interval == 0
            and step != self._last_reflection_step
        ):
            llm_result = await self._llm_based_reflection(
                step, persona_state, page_context, recent_actions,
                thought, obj_metric, subj_metric
            )
            if llm_result.verdict != ReflectionVerdict.CONTINUE:
                self._last_reflection_step = step
                return llm_result

        return ReflectionResult()

    def _rule_based_reflection(
        self,
        step: int,
        persona_state,
        page_context: Optional[PageContext],
        obj_metric: float,
        subj_metric: float,
    ) -> ReflectionResult:
        """Fast rule-based checks (<5ms). Returns first matching verdict."""

        # 1. Loop detection
        if persona_state.is_stuck():
            stuck = persona_state.get_stuck_actions()
            return ReflectionResult(
                verdict=ReflectionVerdict.CHANGE_STRATEGY,
                reason=f"Stuck in loop: repeating {stuck[0] if stuck else 'action'}",
                guidance="Try a completely different approach. Look for alternative buttons, links, or navigation paths.",
            )

        # 2. Consecutive action failures (3+)
        if self._consecutive_failures >= 3:
            return ReflectionResult(
                verdict=ReflectionVerdict.CHANGE_STRATEGY,
                reason=f"{self._consecutive_failures} consecutive action failures",
                guidance="Your recent actions keep failing. Try scrolling to find different elements or use a different interaction method.",
            )

        # 3. Metric divergence (objective >> subjective by 3+)
        if obj_metric - subj_metric >= 3:
            return ReflectionResult(
                verdict=ReflectionVerdict.ADJUST_METRIC,
                reason=f"Metric divergence: objective={obj_metric:.1f} vs subjective={subj_metric:.1f}",
                suggested_metric=round((obj_metric + subj_metric) / 2),
            )

        # 4. Dead-end (no interactive elements, step > 3)
        if page_context and step > 3:
            interactive_count = len(page_context.form_fields) + len(page_context.buttons) + len(page_context.links)
            if interactive_count == 0:
                return ReflectionResult(
                    verdict=ReflectionVerdict.CHANGE_STRATEGY,
                    reason="Dead-end: no interactive elements visible",
                    guidance="This page appears to have no interactive elements. Try scrolling down or navigating back.",
                )

        # 5. Persistent degradation (metric increasing 7+ steps, value >= 7)
        # Requires a longer window and higher threshold to avoid premature
        # quits for archetypes like accessibility where the objective metric
        # is naturally high on most websites.
        trajectory = persona_state.memory.metric_trajectory
        if len(trajectory) >= 7:
            recent = trajectory[-7:]
            if all(recent[i] <= recent[i + 1] for i in range(len(recent) - 1)):
                if recent[-1] >= 7:
                    return ReflectionResult(
                        verdict=ReflectionVerdict.QUIT_GRACEFULLY,
                        reason=f"Persistent degradation: metric rising for 7 steps, now at {recent[-1]:.1f}",
                    )

        return ReflectionResult()

    async def _llm_based_reflection(
        self,
        step: int,
        persona_state,
        page_context: Optional[PageContext],
        recent_actions: list,
        thought: str,
        obj_metric: float,
        subj_metric: float,
    ) -> ReflectionResult:
        """LLM-based reflection, throttled by semaphore."""
        try:
            # Build sanitized context for LLM
            actions_text = "\n".join(
                sanitize_dom_text(str(a), 200) for a in recent_actions[-5:]
            )
            page_summary = ""
            if page_context:
                page_summary = (
                    f"URL: {page_context.url}\n"
                    f"Form fields: {len(page_context.form_fields)}, "
                    f"Buttons: {len(page_context.buttons)}, "
                    f"Links: {len(page_context.links)}\n"
                    f"Load time: {page_context.page_load_time_ms}ms"
                )

            sanitized_thought = sanitize_dom_text(thought, 300)

            prompt = (
                f"You are evaluating a {persona_state.persona_name}'s browsing session.\n"
                f"Step: {step}\n"
                f"Emotional state: {persona_state.emotional_state.value}\n"
                f"Objective metric: {obj_metric:.1f}/10\n"
                f"Subjective metric: {subj_metric:.1f}/10\n"
                f"Page: {page_summary}\n"
                f"Recent actions:\n{actions_text}\n"
                f"Current thought: {sanitized_thought}\n\n"
                f"Should the agent: CONTINUE, RETRY_ACTION, CHANGE_STRATEGY, or QUIT_GRACEFULLY?\n"
                f"Respond with just the verdict and a brief reason (1 sentence)."
            )

            # Non-blocking semaphore with timeout to prevent unbounded waiting
            acquired = False
            try:
                await asyncio.wait_for(self._semaphore.acquire(), timeout=2.0)
                acquired = True
            except asyncio.TimeoutError:
                logger.debug("LLM reflection skipped: semaphore contended")
                return ReflectionResult()

            try:
                response = await self.llm.ainvoke([UserMessage(content=prompt)])
            finally:
                if acquired:
                    self._semaphore.release()

            response_text = response.completion if hasattr(response, 'completion') else str(response)
            response_lower = response_text.lower()

            # Parse verdict from LLM response
            if "quit" in response_lower:
                return ReflectionResult(
                    verdict=ReflectionVerdict.QUIT_GRACEFULLY,
                    reason=f"LLM reflection: {response_text[:200]}",
                )
            elif "change_strategy" in response_lower or "change strategy" in response_lower:
                return ReflectionResult(
                    verdict=ReflectionVerdict.CHANGE_STRATEGY,
                    reason=f"LLM reflection: {response_text[:200]}",
                    guidance="The reflection suggests trying a different approach.",
                )
            elif "retry" in response_lower:
                return ReflectionResult(
                    verdict=ReflectionVerdict.RETRY_ACTION,
                    reason=f"LLM reflection: {response_text[:200]}",
                    guidance="Try the last action again with a slight variation.",
                )

            return ReflectionResult()

        except asyncio.CancelledError:
            raise  # Let cancellation propagate
        except Exception as e:
            logger.warning(f"LLM reflection failed: {e}")
            return ReflectionResult()
