"""
Completion Verifier — Binary pass/fail determination for signup flows.

Analyzes the agent's final state to determine whether the signup actually
succeeded, rather than relying solely on frustration/metric heuristics.

Returns a CompletionResult with:
- final_state: SUCCESS | PARTIAL | BLOCKED | ERROR
- confidence: 0.0 - 1.0
- evidence: list of signals used for determination
"""
import re
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)


class CompletionState(str, Enum):
    """Final completion state of an agent's flow."""
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    BLOCKED = "BLOCKED"
    ERROR = "ERROR"


@dataclass
class CompletionResult:
    """Result of completion verification."""
    completed: bool
    final_state: CompletionState
    confidence: float  # 0.0 - 1.0
    evidence: List[str] = field(default_factory=list)
    final_url: str = ""
    pages_visited: int = 0
    progress_percentage: float = 0.0  # Estimated 0-100

    def to_dict(self) -> dict:
        return {
            "completed": self.completed,
            "final_state": self.final_state.value,
            "confidence": round(self.confidence, 2),
            "evidence": self.evidence[:10],
            "final_url": self.final_url,
            "pages_visited": self.pages_visited,
            "progress_percentage": round(self.progress_percentage, 1),
        }


# URL patterns that indicate successful completion
SUCCESS_URL_PATTERNS = [
    r"/success", r"/welcome", r"/dashboard", r"/home",
    r"/verify-email", r"/email-verification", r"/check-email",
    r"/onboarding", r"/getting-started", r"/profile",
    r"/account/created", r"/registration-complete",
    r"/confirm", r"/thank-you", r"/thanks",
]

# URL query params that indicate success
SUCCESS_QUERY_PATTERNS = [
    r"registered=true", r"status=success", r"signup=complete",
    r"verified=true", r"created=true", r"step=complete",
]

# Page content signals for success
SUCCESS_CONTENT_PATTERNS = [
    r"account\s+created", r"welcome\s+to", r"registration\s+complete",
    r"check\s+your\s+email", r"verification\s+(?:link|code)\s+sent",
    r"successfully\s+registered", r"sign\s*up\s+successful",
    r"congratulations", r"you(?:'re| are)\s+all\s+set",
    r"account\s+activated", r"profile\s+created",
]

# Page content signals for errors
ERROR_CONTENT_PATTERNS = [
    r"something\s+went\s+wrong", r"error\s+occurred",
    r"try\s+again", r"oops", r"internal\s+server\s+error",
    r"500\s+error", r"service\s+unavailable",
    r"page\s+not\s+found", r"404",
]

# Page content signals for being stuck
STUCK_CONTENT_PATTERNS = [
    r"enter\s+your\s+(email|password|name)",
    r"create\s+(an?\s+)?account",
    r"sign\s*up\s+(?:for|with|now)",
    r"register\s+(?:for|with|now)",
]


class CompletionVerifier:
    """Verifies whether an agent's flow completed successfully.

    Usage:
        verifier = CompletionVerifier()
        result = verifier.verify(
            thought_history=[...],
            action_history=[...],
            initial_url="https://example.com/signup",
            final_url="https://example.com/welcome",
            network_errors=[...],
        )
    """

    def verify(
        self,
        thought_history: List[Dict[str, Any]],
        action_history: List[Dict[str, Any]],
        initial_url: str = "",
        final_url: str = "",
        network_errors: Optional[List[Dict[str, Any]]] = None,
        agent_completed: bool = True,
        agent_quit: bool = False,
    ) -> CompletionResult:
        """Verify whether the signup flow completed.

        Args:
            thought_history: Agent's thought history entries.
            action_history: Agent's action history entries.
            initial_url: Starting URL of the test.
            final_url: Final URL when agent finished.
            network_errors: Network errors captured during the session.
            agent_completed: Whether the agent finished without error.
            agent_quit: Whether the agent quit due to metric threshold.

        Returns:
            CompletionResult with final_state and evidence.
        """
        evidence = []
        scores = {
            CompletionState.SUCCESS: 0.0,
            CompletionState.PARTIAL: 0.0,
            CompletionState.BLOCKED: 0.0,
            CompletionState.ERROR: 0.0,
        }

        # 1. Agent quit early → strong signal for BLOCKED
        if agent_quit:
            scores[CompletionState.BLOCKED] += 3.0
            evidence.append("Agent quit due to metric threshold")

        if not agent_completed:
            scores[CompletionState.ERROR] += 2.0
            evidence.append("Agent did not complete (error or crash)")

        # 2. URL analysis
        final_url_lower = final_url.lower() if final_url else ""

        for pattern in SUCCESS_URL_PATTERNS:
            if re.search(pattern, final_url_lower):
                scores[CompletionState.SUCCESS] += 2.5
                evidence.append(f"Final URL matches success pattern: {pattern}")
                break

        for pattern in SUCCESS_QUERY_PATTERNS:
            if re.search(pattern, final_url_lower):
                scores[CompletionState.SUCCESS] += 2.0
                evidence.append(f"URL query param indicates success: {pattern}")
                break

        # 3. URL progress: did the agent move away from the signup page?
        unique_urls = set()
        for a in action_history:
            url = a.get("url", "")
            if url:
                unique_urls.add(url)

        pages_visited = len(unique_urls)

        if initial_url and final_url and initial_url != final_url:
            scores[CompletionState.PARTIAL] += 1.0
            evidence.append(f"URL changed from initial ({pages_visited} unique pages)")
        elif initial_url and final_url and initial_url == final_url:
            scores[CompletionState.BLOCKED] += 2.0
            evidence.append("Final URL same as initial — agent never progressed")

        if pages_visited >= 3:
            scores[CompletionState.PARTIAL] += 0.5
            evidence.append(f"Visited {pages_visited} unique pages (multi-step flow)")

        # 4. Thought content analysis (last 5 thoughts)
        last_thoughts = thought_history[-5:] if thought_history else []
        all_thought_text = " ".join(
            (t.get("thought", "") or "") + " " + (t.get("evaluation", "") or "")
            for t in last_thoughts
        ).lower()

        for pattern in SUCCESS_CONTENT_PATTERNS:
            if re.search(pattern, all_thought_text):
                scores[CompletionState.SUCCESS] += 2.0
                evidence.append(f"Agent thoughts mention success: {pattern}")
                break

        for pattern in ERROR_CONTENT_PATTERNS:
            if re.search(pattern, all_thought_text):
                scores[CompletionState.ERROR] += 1.5
                evidence.append(f"Agent thoughts mention error: {pattern}")
                break

        # Check if still on signup form
        for pattern in STUCK_CONTENT_PATTERNS:
            if re.search(pattern, all_thought_text):
                scores[CompletionState.BLOCKED] += 1.0
                evidence.append(f"Agent may still be on signup form: {pattern}")
                break

        # 5. Network errors
        if network_errors:
            server_errors = [e for e in network_errors if e.get("status", 0) >= 500]
            if server_errors:
                scores[CompletionState.ERROR] += 2.0
                evidence.append(f"{len(server_errors)} server errors (5xx) during session")

        # 6. URL repetition (stuck detection)
        if len(action_history) >= 5:
            last_urls = [a.get("url", "") for a in action_history[-5:]]
            if last_urls and all(u == last_urls[0] for u in last_urls):
                scores[CompletionState.BLOCKED] += 2.0
                evidence.append(f"Stuck on same URL for last 5 actions: {last_urls[0][:60]}")

        # 7. Action "done" with positive sentiment
        if action_history:
            last_action = action_history[-1].get("action", "").lower()
            if "done" in last_action:
                last_thought = action_history[-1].get("thought", "").lower()
                if any(w in last_thought for w in ["complete", "success", "finish", "done"]):
                    scores[CompletionState.SUCCESS] += 1.5
                    evidence.append("Agent called 'done' with positive sentiment")

        # Determine final state
        sorted_states = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        primary = sorted_states[0]
        final_state = primary[0]

        # Calculate confidence
        max_score = primary[1]
        total_score = sum(s for _, s in sorted_states if s > 0)
        if total_score > 0:
            confidence = min(1.0, max_score / max(total_score, 1.0))
        else:
            # No signals at all → low confidence PARTIAL
            final_state = CompletionState.PARTIAL
            confidence = 0.3
            evidence.append("No clear completion signals detected")

        # Estimate progress percentage
        progress = self._estimate_progress(
            final_state, pages_visited, len(thought_history), scores
        )

        completed = final_state == CompletionState.SUCCESS

        return CompletionResult(
            completed=completed,
            final_state=final_state,
            confidence=round(confidence, 2),
            evidence=evidence,
            final_url=final_url,
            pages_visited=pages_visited,
            progress_percentage=progress,
        )

    def _estimate_progress(
        self,
        state: CompletionState,
        pages_visited: int,
        total_steps: int,
        scores: Dict[CompletionState, float],
    ) -> float:
        """Estimate completion progress as a percentage."""
        if state == CompletionState.SUCCESS:
            return 100.0
        elif state == CompletionState.ERROR:
            # Crashed — estimate based on how far we got
            return min(80.0, pages_visited * 20.0)
        elif state == CompletionState.PARTIAL:
            # Progressed but didn't finish
            return min(80.0, max(20.0, pages_visited * 25.0))
        else:
            # BLOCKED — didn't move much
            return min(30.0, pages_visited * 10.0)
