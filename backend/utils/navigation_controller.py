"""
Navigation controller for intermittent LLM guidance.
Decides per step whether to use full LLM or mechanical Playwright action.
Paper: WebPilot
"""
import logging
from dataclasses import dataclass
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)


@dataclass
class NavigationDecision:
    """Per-step decision: use LLM or execute mechanically."""
    use_llm: bool
    reason: str
    mechanical_action: Optional[Dict[str, Any]] = None


class NavigationController:
    """Decides per-step whether to use the LLM or a mechanical action.

    LLM forced when ANY:
    - Multiple actionable elements match plan step
    - Agent stuck (same URL 3+ steps)
    - New page (URL changed)
    - Every N mechanical steps (safety net)
    - First step on any page
    - CHANGE_STRATEGY or RETRY verdict

    LLM skipped when ALL:
    - Single obvious element matches plan step
    - KB has high-confidence (>0.8) entry for target
    - Not stuck
    - Previous action succeeded
    """

    MECHANICAL_SAFETY_NET = 5  # Force LLM every N mechanical steps
    STUCK_THRESHOLD = 3  # Same URL this many steps = stuck

    def __init__(self):
        self._url_history: list[str] = []
        self._mechanical_streak: int = 0
        self._force_llm: bool = False
        self._last_action_succeeded: bool = True
        self.logger = logging.getLogger(f"{__name__}.NavigationController")

    def force_llm_next_step(self) -> None:
        """Force LLM on next step (called from reflection verdict)."""
        self._force_llm = True

    def record_url(self, url: str) -> None:
        """Track URL for stuck detection."""
        self._url_history.append(url)
        if len(self._url_history) > 20:
            self._url_history = self._url_history[-20:]

    def record_action_result(self, succeeded: bool) -> None:
        """Track whether the last action succeeded."""
        self._last_action_succeeded = succeeded

    def _is_stuck(self) -> bool:
        """Check if stuck on same URL."""
        if len(self._url_history) < self.STUCK_THRESHOLD:
            return False
        recent = self._url_history[-self.STUCK_THRESHOLD:]
        return len(set(recent)) == 1

    def _is_new_page(self) -> bool:
        """Check if URL just changed."""
        if len(self._url_history) < 2:
            return True  # First step
        return self._url_history[-1] != self._url_history[-2]

    def decide(
        self,
        step: int,
        current_plan_step: Optional[str] = None,
        kb_entries: Optional[list] = None,
    ) -> NavigationDecision:
        """Make per-step LLM vs mechanical decision.

        Args:
            step: Current step number
            current_plan_step: The current plan step text (if planning is active)
            kb_entries: Knowledge base entries for current page

        Returns:
            NavigationDecision with use_llm flag and reason
        """
        # Always use LLM for step 0
        if step == 0:
            return NavigationDecision(use_llm=True, reason="First step")

        # Forced LLM (from reflection verdict)
        if self._force_llm:
            self._force_llm = False
            self._mechanical_streak = 0
            return NavigationDecision(use_llm=True, reason="Forced by reflection")

        # Stuck detection
        if self._is_stuck():
            self._mechanical_streak = 0
            return NavigationDecision(use_llm=True, reason="Stuck on same URL")

        # New page
        if self._is_new_page():
            self._mechanical_streak = 0
            return NavigationDecision(use_llm=True, reason="New page detected")

        # Safety net: force LLM periodically
        if self._mechanical_streak >= self.MECHANICAL_SAFETY_NET:
            self._mechanical_streak = 0
            return NavigationDecision(use_llm=True, reason="Safety net (periodic LLM)")

        # Previous action failed
        if not self._last_action_succeeded:
            self._mechanical_streak = 0
            return NavigationDecision(use_llm=True, reason="Previous action failed")

        # Check for high-confidence KB match
        if kb_entries and current_plan_step:
            high_conf = [e for e in kb_entries if hasattr(e, 'confidence') and e.confidence > 0.8]
            if high_conf:
                # We have a confident mechanical target, but we can't execute it
                # mechanically without knowing the exact selector. For now, still
                # use LLM but track the streak for future optimization.
                pass

        # Default: use LLM (conservative -- mechanical execution requires selector knowledge
        # that we don't reliably have without parsing the browser-use DOM tree)
        self._mechanical_streak = 0
        return NavigationDecision(use_llm=True, reason="Default: LLM for reliability")
