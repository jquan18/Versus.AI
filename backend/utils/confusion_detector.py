"""
Confusion Detector - Mental faculty that detects user confusion via dwell time analysis.

Measures when agent circles on same screen without progress, detects hesitation
language, and boosts the objective metric to accelerate persona frustration.

Writes to shared faculty state:
- confusion_data: dict with dwell_count, hesitation_count, confusion_detected
- pending_issues: appends confusion issues when detected
- objective_metric: boosts metric when confusion is high
"""
import re
import logging
from typing import Dict, Any

from backend.utils.mental_faculties import StepContext

logger = logging.getLogger(__name__)

# Hesitation language patterns
HESITATION_PATTERNS = [
    r"not sure",
    r"can'?t find",
    r"where is",
    r"confused",
    r"looking for",
    r"unclear",
    r"don'?t understand",
    r"what does.*mean",
    r"hard to",
    r"difficult to",
    r"lost",
    r"stuck",
    r"how do i",
    r"i don'?t see",
    r"doesn'?t make sense",
]


class ConfusionDetector:
    """Detects agent confusion via dwell time + hesitation language.

    Tracks consecutive steps on the same URL without form progress.
    When dwell >= 3 steps AND hesitation language detected, emits a
    confusion issue and boosts the objective metric.
    """

    def __init__(self, dwell_threshold: int = 3, metric_boost: float = 1.5):
        self.dwell_threshold = dwell_threshold
        self.metric_boost = metric_boost

    def process(self, context: StepContext, state: Dict[str, Any]) -> None:
        """Run confusion detection on current step.

        Reads: state["url_history"] (from FrustrationTracker)
        Writes: state["confusion_data"], state["pending_issues"], state["objective_metric"]
        """
        # Initialize confusion tracking
        confusion = state.setdefault("confusion_data", {
            "dwell_count": 0,
            "hesitation_count": 0,
            "confusion_detected": False,
            "last_confusion_step": -10,
            "total_confusions": 0,
        })

        # Track URL dwell time (consecutive steps on same URL)
        url_history = state.get("url_history", [])
        if len(url_history) >= 2 and url_history[-1] == url_history[-2]:
            confusion["dwell_count"] = confusion.get("dwell_count", 0) + 1
        else:
            # URL changed — reset dwell counter
            confusion["dwell_count"] = 0

        # Count hesitation language in current thought
        thought_lower = (context.thought or "").lower()
        hesitation_count = 0
        matched_phrases = []
        for pattern in HESITATION_PATTERNS:
            if re.search(pattern, thought_lower):
                hesitation_count += 1
                matched_phrases.append(pattern)

        confusion["hesitation_count"] = hesitation_count

        # Detect confusion: dwell >= threshold AND hesitation language present
        dwell = confusion["dwell_count"]
        is_confused = dwell >= self.dwell_threshold and hesitation_count >= 1

        # Cooldown: don't re-trigger within 5 steps of last confusion
        last_step = confusion.get("last_confusion_step", -10)
        if is_confused and (context.step - last_step) >= 5:
            confusion["confusion_detected"] = True
            confusion["last_confusion_step"] = context.step
            confusion["total_confusions"] = confusion.get("total_confusions", 0) + 1

            # Emit confusion issue
            issue_text = (
                f"User confusion detected: spent {dwell} steps on {context.url} "
                f"without progress. Hesitation: {', '.join(matched_phrases[:3])}"
            )
            pending = state.setdefault("pending_issues", [])
            pending.append(issue_text)

            # Boost objective metric to accelerate frustration
            current_metric = state.get("objective_metric", 0.0)
            state["objective_metric"] = min(10.0, current_metric + self.metric_boost)

            logger.info(
                f"Step {context.step}: Confusion detected! "
                f"Dwell={dwell}, hesitations={hesitation_count}, "
                f"metric boosted to {state['objective_metric']:.1f}"
            )
        else:
            confusion["confusion_detected"] = False
