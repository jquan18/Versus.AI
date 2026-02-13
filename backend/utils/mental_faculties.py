"""
Mental Faculties — Composable cognitive skills for persona agents.

Design decisions:
- Protocol (structural typing), not ABC (nominal typing)
- Faculties mutate a shared state dict — no return values, no event buses
- No dependency graphs. Order in the list IS the execution order.
- Each faculty is a plain class with process(). That's it.

Source patterns:
- TinyTroupe TinyMentalFaculty (simplified: no requires_faculties)
- v2.2 critique FrustrationTracker example (adopted verbatim)
"""
import re
import logging
from typing import Protocol, Dict, Any, List, Optional, runtime_checkable
from dataclasses import dataclass

from backend.utils.hybrid_page_context import PageContext
from backend.utils.metric_strategies import MetricStrategy

logger = logging.getLogger(__name__)


@dataclass
class StepContext:
    """Read-only input for each faculty's process() call. Created once per step."""
    step: int
    url: str
    thought: str
    action: str
    page_context: Optional[PageContext] = None
    subjective_metric: Optional[int] = None


@runtime_checkable
class MentalFaculty(Protocol):
    """Protocol for a composable cognitive skill.

    Contract:
    - process() receives immutable StepContext + mutable state dict
    - process() mutates state dict in-place (no return value)
    """
    def process(self, context: StepContext, state: Dict[str, Any]) -> None: ...


class FrustrationTracker:
    """Tracks frustration from being stuck on the same URL.

    Increases frustration by 1.5 when URL doesn't change.
    Decays by decay_rate when URL changes.
    Writes: state["stuck_frustration"], state["url_history"]
    """
    def __init__(self, decay_rate: float = 0.9):
        self.decay_rate = decay_rate

    def process(self, context: StepContext, state: Dict[str, Any]) -> None:
        history = state.get("url_history", [])
        current = state.get("stuck_frustration", 0.0)

        if history and history[-1] == context.url:
            state["stuck_frustration"] = min(10.0, current + 1.5)
        else:
            state["stuck_frustration"] = max(0.0, current * self.decay_rate)

        state.setdefault("url_history", []).append(context.url)
        # Cap history length
        if len(state["url_history"]) > 50:
            state["url_history"] = state["url_history"][-50:]


class IssueDeduplicator:
    """Deduplicates issues within a single agent run.

    Normalizes issue text (lowercase, strip numbers) to detect
    "Found 12 elements with..." and "Found 15 elements with..." as same issue.

    Reads:  state["pending_issues"] (list of raw issue strings from MetricStrategy)
    Writes: state["deduplicated_issues"] (list of unique issues for this run)
            state["seen_issue_keys"] (set of normalized keys)
    """
    def process(self, context: StepContext, state: Dict[str, Any]) -> None:
        pending = state.pop("pending_issues", [])
        if not pending:
            return

        seen = state.setdefault("seen_issue_keys", set())
        deduped = state.setdefault("deduplicated_issues", [])

        for issue_text in pending:
            key = re.sub(r'\d+', 'N', issue_text.lower().strip())
            if key not in seen:
                seen.add(key)
                deduped.append(issue_text)
                logger.debug(f"New issue recorded: {issue_text}")
            else:
                logger.debug(f"Issue deduped: {issue_text}")


class ArchetypeAuditor:
    """Delegates to MetricStrategy for archetype-specific metric computation.

    Reads:  context.page_context (PageContext from HybridPageContextExtractor)
    Writes: state["objective_metric"] (float 0-10)
            state["pending_issues"] (list of new issues this step)
    """
    def __init__(self, strategy: MetricStrategy):
        self.strategy = strategy

    def process(self, context: StepContext, state: Dict[str, Any]) -> None:
        if not context.page_context:
            return

        objective = self.strategy.compute_objective(context.page_context)
        state["objective_metric"] = objective

        issues = self.strategy.detect_issues(context.page_context)
        state["pending_issues"] = issues


# Factory: archetype string → list of faculties
def get_faculties_for_archetype(
    archetype: str,
    strategy: MetricStrategy,
    locale: str = "en-US",
) -> List[MentalFaculty]:
    """Build the faculty list for a given archetype.

    Per-archetype compositions (SOTA 4.2):
    - Accessibility: ArchetypeAuditor → ContrastAnalyzer → ReadabilityScorer → IssueDeduplicator → FrustrationTracker
    - Speed: ArchetypeAuditor → PerformanceBudget → FormComplexityAnalyzer → IssueDeduplicator → FrustrationTracker
    - Security: ArchetypeAuditor → PrivacyAuditor → DataExposureTracker → IssueDeduplicator → FrustrationTracker

    Order matters: ArchetypeAuditor produces pending_issues + objective_metric,
    specialized faculties append to pending_issues and blend objective_metric,
    IssueDeduplicator consumes pending_issues, FrustrationTracker is independent.
    """
    from backend.utils.specialized_faculties import (
        ContrastAnalyzer, ReadabilityScorer,
        PerformanceBudget, FormComplexityAnalyzer,
        PrivacyAuditor, DataExposureTracker,
    )
    from backend.utils.confusion_detector import ConfusionDetector

    base_start = [ArchetypeAuditor(strategy)]
    base_end = [ConfusionDetector(), IssueDeduplicator(), FrustrationTracker()]

    archetype_faculties = {
        "accessibility_focused": [ContrastAnalyzer(), ReadabilityScorer()],
        "speed_focused": [PerformanceBudget(), FormComplexityAnalyzer()],
        "security_focused": [PrivacyAuditor(), DataExposureTracker()],
    }

    specialized = archetype_faculties.get(archetype, [])

    # Add LocaleAuditor for non-English locales
    locale_faculties = []
    if locale and locale != "en-US":
        from backend.utils.locale_faculty import LocaleAuditor
        locale_faculties = [LocaleAuditor(locale)]

    return base_start + specialized + locale_faculties + base_end
