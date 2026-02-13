"""
Exit Diagnosis - Structured classification of WHY an agent quit.

When an agent exceeds its quit threshold, this module analyzes the last N steps
to determine the primary blocker category, confidence level, and evidence.
"""
import re
import logging
from enum import Enum
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)


class ExitCategory(str, Enum):
    """Categories for why an agent quit or got stuck."""
    SERVER_ERROR = "SERVER_ERROR"
    UI_BLOCKER = "UI_BLOCKER"
    COPY_AMBIGUITY = "COPY_AMBIGUITY"
    TIMEOUT = "TIMEOUT"
    INTEGRATION_FAILURE = "INTEGRATION_FAILURE"
    CAPTCHA_BLOCK = "CAPTCHA_BLOCK"
    ACCESSIBILITY_BARRIER = "ACCESSIBILITY_BARRIER"
    FLOW_DEAD_END = "FLOW_DEAD_END"
    PERFORMANCE_DEGRADATION = "PERFORMANCE_DEGRADATION"
    USER_CONFUSION = "USER_CONFUSION"


@dataclass
class ExitDiagnosis:
    """Structured diagnosis of agent exit."""
    primary_category: ExitCategory
    confidence: float  # 0.0 - 1.0
    secondary_category: Optional[ExitCategory] = None
    evidence: List[str] = field(default_factory=list)
    blocker_description: str = ""
    time_stuck_seconds: float = 0.0

    def to_dict(self) -> dict:
        return {
            "primary_category": self.primary_category.value,
            "confidence": round(self.confidence, 2),
            "secondary_category": self.secondary_category.value if self.secondary_category else None,
            "evidence": self.evidence[:5],
            "blocker_description": self.blocker_description,
            "time_stuck_seconds": round(self.time_stuck_seconds, 1),
        }


# Pattern sets for classification
SERVER_ERROR_PATTERNS = [
    r"\b500\b", r"\b502\b", r"\b503\b", r"\b504\b",
    r"server error", r"internal error", r"service unavailable",
    r"bad gateway", r"gateway timeout",
]
TIMEOUT_PATTERNS = [
    r"timeout", r"timed out", r"took too long",
    r"loading.*forever", r"still loading", r"page.*load",
]
CAPTCHA_PATTERNS = [
    r"captcha", r"recaptcha", r"hcaptcha", r"turnstile",
    r"verify.*human", r"robot", r"challenge", r"cloudflare",
]
CONFUSION_PATTERNS = [
    r"can'?t find", r"unclear", r"confused", r"not sure",
    r"where is", r"looking for", r"don'?t understand",
    r"what does.*mean", r"ambiguous",
]
ACCESSIBILITY_PATTERNS = [
    r"too small", r"can'?t read", r"hard to see",
    r"low contrast", r"tiny.*text", r"font.*size",
    r"can'?t click", r"touch target",
]
PERFORMANCE_PATTERNS = [
    r"slow", r"laggy", r"unresponsive", r"jank",
    r"freezing", r"stuttering", r"paint.*delay",
]


class ExitDiagnoser:
    """Analyzes agent thought/action history to diagnose exit cause."""

    def diagnose(
        self,
        thought_history: List[Dict[str, Any]],
        action_history: List[Dict[str, Any]],
        confusion_data: Optional[Dict[str, Any]] = None,
        network_profile: Optional[str] = None,
        network_errors: Optional[List[Dict[str, Any]]] = None,
    ) -> ExitDiagnosis:
        """Analyze last steps to classify exit cause.

        Args:
            thought_history: List of thought entry dicts (last 10 used)
            action_history: List of action entry dicts (last 10 used)
            confusion_data: Optional confusion metrics from ConfusionDetector
            network_profile: Optional network profile name for context
            network_errors: Optional list of network error dicts from NetworkMonitor

        Returns:
            ExitDiagnosis with category, confidence, and evidence
        """
        last_thoughts = thought_history[-10:] if thought_history else []
        last_actions = action_history[-10:] if action_history else []

        scores: Dict[ExitCategory, float] = {cat: 0.0 for cat in ExitCategory}
        evidence: Dict[ExitCategory, List[str]] = {cat: [] for cat in ExitCategory}

        # Analyze thoughts for keyword patterns
        for entry in last_thoughts:
            thought_text = (
                (entry.get("thought", "") or "") + " " +
                (entry.get("evaluation", "") or "") + " " +
                (entry.get("memory", "") or "")
            ).lower()

            self._score_patterns(thought_text, SERVER_ERROR_PATTERNS, ExitCategory.SERVER_ERROR, scores, evidence)
            self._score_patterns(thought_text, TIMEOUT_PATTERNS, ExitCategory.TIMEOUT, scores, evidence)
            self._score_patterns(thought_text, CAPTCHA_PATTERNS, ExitCategory.CAPTCHA_BLOCK, scores, evidence)
            self._score_patterns(thought_text, CONFUSION_PATTERNS, ExitCategory.COPY_AMBIGUITY, scores, evidence)
            self._score_patterns(thought_text, ACCESSIBILITY_PATTERNS, ExitCategory.ACCESSIBILITY_BARRIER, scores, evidence)
            self._score_patterns(thought_text, PERFORMANCE_PATTERNS, ExitCategory.PERFORMANCE_DEGRADATION, scores, evidence)

        # Analyze URL patterns (repeated URL = stuck)
        urls = [a.get("url", "") for a in last_actions if a.get("url")]
        if len(urls) >= 3:
            last_url = urls[-1]
            repeats = sum(1 for u in urls[-5:] if u == last_url)
            if repeats >= 4:
                scores[ExitCategory.FLOW_DEAD_END] += 3.0
                evidence[ExitCategory.FLOW_DEAD_END].append(
                    f"Stuck on {last_url} for {repeats} consecutive steps"
                )
            elif repeats >= 3:
                scores[ExitCategory.UI_BLOCKER] += 2.0
                evidence[ExitCategory.UI_BLOCKER].append(
                    f"Repeated URL {last_url} ({repeats} times)"
                )

        # Factor in confusion data from ConfusionDetector
        if confusion_data:
            dwell = confusion_data.get("dwell_count", 0)
            hesitations = confusion_data.get("hesitation_count", 0)
            if dwell >= 3 and hesitations >= 1:
                scores[ExitCategory.USER_CONFUSION] += 2.5
                evidence[ExitCategory.USER_CONFUSION].append(
                    f"Confusion detected: {dwell} steps dwelled, {hesitations} hesitation phrases"
                )
            if confusion_data.get("confusion_detected"):
                scores[ExitCategory.USER_CONFUSION] += 1.5

        # Factor in network errors from NetworkMonitor
        if network_errors:
            server_errors = [e for e in network_errors if e.get("status", 0) >= 500]
            client_errors = [e for e in network_errors if 400 <= e.get("status", 0) < 500]
            conn_failures = [e for e in network_errors if e.get("status", 0) == 0 and e.get("error_text")]

            if server_errors:
                scores[ExitCategory.SERVER_ERROR] += 3.0
                urls = [e.get("url", "?")[:60] for e in server_errors[:3]]
                evidence[ExitCategory.SERVER_ERROR].append(
                    f"HTTP 5xx errors: {', '.join(urls)}"
                )
            if conn_failures:
                failure_types = set(e.get("error_type", "unknown") for e in conn_failures)
                if "cors" in failure_types:
                    scores[ExitCategory.INTEGRATION_FAILURE] += 2.5
                    evidence[ExitCategory.INTEGRATION_FAILURE].append(
                        f"CORS errors detected on {len(conn_failures)} requests"
                    )
                else:
                    scores[ExitCategory.SERVER_ERROR] += 2.0
                    evidence[ExitCategory.SERVER_ERROR].append(
                        f"Network failures: {', '.join(failure_types)}"
                    )

        # Network-aware adjustments
        if network_profile and network_profile in ("Slow3G", "3G"):
            # Reduce performance/timeout scores on slow networks (expected behavior)
            scores[ExitCategory.PERFORMANCE_DEGRADATION] *= 0.5
            scores[ExitCategory.TIMEOUT] *= 0.5

        # Determine primary and secondary categories
        sorted_cats = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        primary = sorted_cats[0]
        secondary = sorted_cats[1] if len(sorted_cats) > 1 and sorted_cats[1][1] > 0 else None

        # Calculate confidence (0-1 based on score strength)
        max_score = primary[1]
        if max_score <= 0:
            return ExitDiagnosis(
                primary_category=ExitCategory.FLOW_DEAD_END,
                confidence=0.3,
                evidence=["No clear pattern detected in agent history"],
                blocker_description="Agent quit without a clear identifiable blocker",
            )

        confidence = min(1.0, max_score / 5.0)

        # Calculate time stuck from timestamps
        time_stuck = self._calc_time_stuck(last_actions)

        # Build blocker description
        primary_evidence = evidence[primary[0]][:3]
        blocker = "; ".join(primary_evidence) if primary_evidence else f"Classified as {primary[0].value}"

        return ExitDiagnosis(
            primary_category=primary[0],
            confidence=round(confidence, 2),
            secondary_category=secondary[0] if secondary else None,
            evidence=primary_evidence,
            blocker_description=blocker[:200],
            time_stuck_seconds=time_stuck,
        )

    def _score_patterns(
        self,
        text: str,
        patterns: List[str],
        category: ExitCategory,
        scores: Dict[ExitCategory, float],
        evidence: Dict[ExitCategory, List[str]],
    ):
        """Score text against pattern list and accumulate evidence."""
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                scores[category] += 1.0
                evidence[category].append(f"Matched '{pattern}' in agent output")

    def _calc_time_stuck(self, actions: List[Dict[str, Any]]) -> float:
        """Calculate seconds spent on the last URL."""
        if len(actions) < 2:
            return 0.0
        try:
            from datetime import datetime
            last_url = actions[-1].get("url", "")
            first_at_url = None
            for a in reversed(actions):
                if a.get("url") == last_url:
                    first_at_url = a
                else:
                    break
            if first_at_url and first_at_url.get("timestamp"):
                start = datetime.fromisoformat(first_at_url["timestamp"].rstrip("Z"))
                end = datetime.fromisoformat(actions[-1]["timestamp"].rstrip("Z"))
                return (end - start).total_seconds()
        except Exception:
            pass
        return 0.0
