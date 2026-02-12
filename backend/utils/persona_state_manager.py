"""
PersonaStateManager - Dynamic persona state with emotional state machine.

Phase 2 of the Persona Engine transformation. Manages:
- Dual-signal metric blending (objective + subjective + temporal)
- Emotional state FSM with hysteresis and dwell times
- Memory tracking (URLs, actions, issues, metric trajectory)
- Dynamic persona context generation for LLM prompts

Key design decisions (from validation):
- MetricStrategy injected via constructor (not if/elif)
- Concrete fields in PersonaMemory (not BDI vocabulary)
- Proper FSM with _transition_emotional_state() (not range lookup)
- generate_persona_context() preserves [metric: X/10] instruction
- All memory lists have enforced max bounds
"""
import logging
import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from backend.utils.hybrid_page_context import PageContext
from backend.utils.metric_strategies import MetricStrategy

logger = logging.getLogger(__name__)


class EmotionalState(str, Enum):
    """Persona emotional state progression."""
    CALM = "calm"
    UNEASY = "uneasy"
    FRUSTRATED = "frustrated"
    DISTRESSED = "distressed"
    BREAKING = "breaking"


# Ordered list for state transitions
_STATE_ORDER = [
    EmotionalState.CALM,
    EmotionalState.UNEASY,
    EmotionalState.FRUSTRATED,
    EmotionalState.DISTRESSED,
    EmotionalState.BREAKING,
]


@dataclass(frozen=True)
class StateTransition:
    """Transition table entry with hysteresis thresholds."""
    escalation_threshold: float
    deescalation_threshold: float
    min_dwell_steps: int


# Transition table: prevents oscillation at boundaries via hysteresis + dwell times
TRANSITION_TABLE: dict[EmotionalState, StateTransition] = {
    EmotionalState.CALM: StateTransition(
        escalation_threshold=2.5, deescalation_threshold=-1.0, min_dwell_steps=1
    ),
    EmotionalState.UNEASY: StateTransition(
        escalation_threshold=4.5, deescalation_threshold=2.0, min_dwell_steps=2
    ),
    EmotionalState.FRUSTRATED: StateTransition(
        escalation_threshold=6.5, deescalation_threshold=4.0, min_dwell_steps=3
    ),
    EmotionalState.DISTRESSED: StateTransition(
        escalation_threshold=8.5, deescalation_threshold=6.0, min_dwell_steps=3
    ),
    EmotionalState.BREAKING: StateTransition(
        escalation_threshold=11.0, deescalation_threshold=8.0, min_dwell_steps=2
    ),
}


@dataclass
class UnresolvedIssue:
    """An issue that persists across steps, accumulating temporal pressure."""
    description: str
    first_seen_step: int
    last_seen_step: int
    occurrences: int = 1


@dataclass
class PersonaMemory:
    """Concrete memory state — no BDI vocabulary.

    All lists have enforced max bounds to prevent memory accumulation.
    """
    compressed_progress: str = ""
    current_goal: str = ""
    unresolved_issues: list[UnresolvedIssue] = field(default_factory=list)
    visited_urls: list[str] = field(default_factory=list)
    repeated_actions: dict[str, int] = field(default_factory=dict)
    metric_trajectory: list[float] = field(default_factory=list)

    # Max bounds
    MAX_URLS: int = 50
    MAX_ACTIONS: int = 100
    MAX_TRAJECTORY: int = 30
    MAX_ISSUES: int = 20

    def add_url(self, url: str):
        self.visited_urls.append(url)
        if len(self.visited_urls) > self.MAX_URLS:
            self.visited_urls = self.visited_urls[-self.MAX_URLS:]

    def add_metric(self, value: float):
        self.metric_trajectory.append(value)
        if len(self.metric_trajectory) > self.MAX_TRAJECTORY:
            self.metric_trajectory = self.metric_trajectory[-self.MAX_TRAJECTORY:]

    def record_action(self, action_key: str):
        self.repeated_actions[action_key] = self.repeated_actions.get(action_key, 0) + 1
        if len(self.repeated_actions) > self.MAX_ACTIONS:
            # Evict least-repeated actions
            sorted_keys = sorted(self.repeated_actions, key=self.repeated_actions.get)
            for k in sorted_keys[:20]:
                del self.repeated_actions[k]

    def add_issue(self, description: str, step: int):
        # Check if this issue already exists
        for issue in self.unresolved_issues:
            if issue.description == description:
                issue.last_seen_step = step
                issue.occurrences += 1
                return
        # New issue
        if len(self.unresolved_issues) >= self.MAX_ISSUES:
            # Remove oldest
            self.unresolved_issues.pop(0)
        self.unresolved_issues.append(
            UnresolvedIssue(description=description, first_seen_step=step, last_seen_step=step)
        )


# Loop detection threshold
LOOP_DETECTION_THRESHOLD = 3


class PersonaStateManager:
    """Manages dynamic persona state with dual-signal metric blending.

    The core innovation: blends objective page signals (from MetricStrategy)
    with subjective LLM self-reports and temporal issue accumulation to
    produce a stable, grounded metric value.

    Formula: blended = alpha * objective + (1-alpha) * subjective + temporal
    Smoothed: final = MOMENTUM * prev + (1-MOMENTUM) * blended
    """

    METRIC_MOMENTUM = 0.3  # Smoothing: 30% previous, 70% new

    def __init__(
        self,
        persona_name: str,
        persona_age: int,
        archetype: str,
        metric_name: str,
        quit_threshold: int,
        traits: str,
        triggers: list[str],
        strategy: MetricStrategy,
        alpha: float = 0.4,
        faculties: list = None,
    ):
        self.persona_name = persona_name
        self.persona_age = persona_age
        self.archetype = archetype
        self.metric_name = metric_name
        self.quit_threshold = quit_threshold
        self.traits = traits
        self.triggers = triggers
        self.strategy = strategy
        self.alpha = alpha  # Weight for objective metric (0-1)
        self.faculties = faculties or []
        self._faculty_state: dict[str, any] = {}

        # State
        self._emotional_state = EmotionalState.CALM
        self._steps_in_current_state = 0
        self._current_metric: float = 0.0
        self._last_objective_metric: float = 0.0
        self.memory = PersonaMemory(current_goal="Complete the signup process")

        self.logger = logging.getLogger(f"{__name__}.{persona_name}")

    @property
    def emotional_state(self) -> EmotionalState:
        return self._emotional_state

    @property
    def current_metric(self) -> float:
        return self._current_metric

    @property
    def last_objective_metric(self) -> float:
        """Read-only access to the last computed objective metric."""
        return self._last_objective_metric

    def update_state(
        self,
        step: int,
        page_context: PageContext,
        agent_thought: str,
        subjective_metric: Optional[int],
        action_taken: str,
    ) -> tuple[int, EmotionalState, Optional[str]]:
        """Update persona state with new step data.

        Args:
            step: Current step number
            page_context: Extracted page context
            agent_thought: LLM's raw thought text
            subjective_metric: Parsed metric from LLM self-report (0-10), or None
            action_taken: Action text from this step

        Returns:
            Tuple of (metric_int, emotional_state, first_issue_or_none)
        """
        # 1. Compute objective metric via faculties or direct strategy
        if self.faculties:
            from backend.utils.mental_faculties import StepContext
            step_context = StepContext(
                step=step,
                url=page_context.url,
                thought=agent_thought,
                action=action_taken,
                page_context=page_context,
                subjective_metric=subjective_metric,
            )
            for faculty in self.faculties:
                faculty.process(step_context, self._faculty_state)
            objective = self._faculty_state.get("objective_metric", 0.0)
        else:
            objective = self.strategy.compute_objective(page_context)
        self._last_objective_metric = objective

        # 2. Use subjective signal (default to current if LLM didn't report)
        subjective = float(subjective_metric) if subjective_metric is not None else self._current_metric

        # 3. Compute temporal adjustment from unresolved issues
        temporal = self._compute_temporal_adjustment(step)

        # 4. Blend signals (SOTA 4.3: include vision score if available)
        vision = self._faculty_state.get("vision_score", 0.0)
        if vision > 0:
            blended = 0.35 * objective + 0.15 * vision + 0.50 * subjective + temporal
        else:
            blended = self.alpha * objective + (1 - self.alpha) * subjective + temporal

        # 5. Apply momentum smoothing
        if step == 1:
            smoothed = blended
        else:
            smoothed = self.METRIC_MOMENTUM * self._current_metric + (1 - self.METRIC_MOMENTUM) * blended

        # Clamp to 0-10
        smoothed = max(0.0, min(10.0, smoothed))
        self._current_metric = smoothed

        # 6. Transition emotional state (proper FSM with dwell times)
        self._emotional_state = self._transition_emotional_state(smoothed)

        # 7. Detect new issues via faculties or direct strategy
        if self.faculties:
            issues = self._faculty_state.get("deduplicated_issues", [])
            # Only process NEW issues since last check
            existing_count = len(self.memory.unresolved_issues)
            new_issues = issues[existing_count:] if len(issues) > existing_count else []
        else:
            new_issues = self.strategy.detect_issues(page_context)
        first_issue = None
        for issue_text in new_issues:
            self.memory.add_issue(issue_text, step)
            if first_issue is None:
                first_issue = issue_text

        # 8. Update memory
        self.memory.add_url(page_context.url)
        self.memory.add_metric(smoothed)
        if action_taken:
            action_key = f"{action_taken}@{page_context.url}"
            self.memory.record_action(action_key)

        # 9. Update compressed progress
        self.memory.compressed_progress = self._build_compressed_progress(step)

        self.logger.debug(
            f"Step {step}: obj={objective:.1f} subj={subjective:.1f} "
            f"temp={temporal:.1f} → blended={smoothed:.1f} "
            f"state={self._emotional_state.value}"
        )

        return round(smoothed), self._emotional_state, first_issue

    def _compute_temporal_adjustment(self, current_step: int) -> float:
        """Compute temporal pressure from unresolved issues.

        Each unresolved issue adds 0.5 per step since first seen,
        with logarithmic decay (issues become normalized over time).
        """
        total = 0.0
        for issue in self.memory.unresolved_issues:
            steps_since = current_step - issue.first_seen_step
            if steps_since > 0:
                # Logarithmic: sharp initial rise, then plateau
                total += 0.5 * math.log1p(steps_since)
        return min(total, 3.0)  # Cap temporal adjustment at 3.0

    def _transition_emotional_state(self, blended_metric: float) -> EmotionalState:
        """Proper FSM transition with hysteresis and dwell times.

        Prevents oscillation at boundaries by requiring:
        1. Minimum dwell time in current state before transitioning
        2. Metric must exceed hysteresis threshold (not just boundary)
        """
        self._steps_in_current_state += 1
        current = self._emotional_state
        transition = TRANSITION_TABLE[current]

        # Must dwell long enough before transitioning
        if self._steps_in_current_state < transition.min_dwell_steps:
            return current

        current_idx = _STATE_ORDER.index(current)

        # Check escalation
        if blended_metric >= transition.escalation_threshold:
            next_idx = current_idx + 1
            if next_idx < len(_STATE_ORDER):
                self._emotional_state = _STATE_ORDER[next_idx]
                self._steps_in_current_state = 0
                return self._emotional_state

        # Check de-escalation
        if blended_metric <= transition.deescalation_threshold:
            next_idx = current_idx - 1
            if next_idx >= 0:
                self._emotional_state = _STATE_ORDER[next_idx]
                self._steps_in_current_state = 0
                return self._emotional_state

        return current

    def is_stuck(self) -> bool:
        """Check if the persona is stuck in a loop."""
        for count in self.memory.repeated_actions.values():
            if count >= LOOP_DETECTION_THRESHOLD:
                return True
        return False

    def get_stuck_actions(self) -> list[str]:
        """Get actions that are being repeated (for ReflectionLoop)."""
        return [
            action for action, count in self.memory.repeated_actions.items()
            if count >= LOOP_DETECTION_THRESHOLD
        ]

    def _build_compressed_progress(self, step: int) -> str:
        """Build a <500 token progress summary."""
        unique_urls = len(set(self.memory.visited_urls))
        unresolved = len(self.memory.unresolved_issues)

        # Metric trend
        trajectory = self.memory.metric_trajectory
        if len(trajectory) >= 3:
            recent = trajectory[-3:]
            if all(recent[i] <= recent[i + 1] for i in range(len(recent) - 1)):
                trend = "increasing"
            elif all(recent[i] >= recent[i + 1] for i in range(len(recent) - 1)):
                trend = "decreasing"
            else:
                trend = "fluctuating"
        else:
            trend = "stable"

        return (
            f"{step} steps across {unique_urls} pages. "
            f"{self.metric_name}: {round(self._current_metric)}/10 (trend: {trend}). "
            f"Issues: {unresolved} unresolved."
        )

    def generate_persona_context(self) -> str:
        """Generate dynamic persona context for the current step.

        CRITICAL: Must include the [metric_name: X/10] instruction so the LLM
        continues to self-report its subjective metric. This was in the original
        PersonaPromptBuilder and removing it breaks the dual-signal model.
        """
        state = self._emotional_state.value
        progress = self.memory.compressed_progress

        emotional_framing = {
            "calm": "You're feeling patient and open-minded.",
            "uneasy": "You're starting to feel a bit uncertain. Small issues are adding up.",
            "frustrated": "You're clearly frustrated. Things aren't going smoothly.",
            "distressed": "You're very upset. Seriously considering giving up.",
            "breaking": "You're at your breaking point. One more issue and you'll quit.",
        }.get(state, "")

        return (
            f"Current emotional state: {state}\n"
            f"{emotional_framing}\n\n"
            f"Progress so far: {progress}\n"
            f"Unresolved issues: {len(self.memory.unresolved_issues)}\n\n"
            f"IMPORTANT: In your response, include [{self.metric_name}: X/10] "
            f"where X is your current {self.metric_name} level "
            f"(0=none, 10=maximum). This is essential for tracking your experience."
        )

    def get_compressed_progress(self) -> str:
        """Get the current compressed progress summary."""
        return self.memory.compressed_progress
