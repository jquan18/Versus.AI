"""Animation specialist tracer — locates animation and transition issues."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any

from backend.investigation.state import TracerResult
from backend.investigation.tracers.base import BaseTracer

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# File glob groups
# ---------------------------------------------------------------------------
CSS_GLOBS = [
    "**/*.css",
    "**/*.scss",
]

COMPONENT_GLOBS = [
    "**/*.tsx",
    "**/*.jsx",
]

ALL_ANIMATION_GLOBS = CSS_GLOBS + COMPONENT_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for an animation issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# AnimationTracer
# ---------------------------------------------------------------------------
class AnimationTracer(BaseTracer):
    """Finds animation and transition issues in CSS and JavaScript.

    Strategies (executed in order):
    1. CSS animations — @keyframes, animation properties
    2. CSS transitions — transition shorthand and individual properties
    3. JS animation libraries — framer-motion, gsap, react-spring
    4. Performance hints — will-change, transform, GPU compositing
    5. Accessibility — prefers-reduced-motion, requestAnimationFrame usage
    """

    name: str = "animation_tracer"
    description: str = "Locates animation and transition issues in source"

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    async def trace(
        self,
        issue_text: str,
        issue_category: str,
        cdp_evidence: dict[str, Any],
        search_plan: dict[str, Any],
    ) -> TracerResult:
        candidates: list[_Candidate] = []

        # Strategy 1 — CSS animations
        candidates.extend(self._search_css_animations())

        # Strategy 2 — CSS transitions
        candidates.extend(self._search_css_transitions())

        # Strategy 3 — JS animation libraries
        candidates.extend(self._search_js_animation_libs())

        # Strategy 4 — performance hints
        candidates.extend(self._search_performance_hints())

        # Strategy 5 — accessibility / reduced motion
        candidates.extend(self._search_accessibility())

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No animation source locations found for the reported issue.",
            )

        best = max(candidates, key=lambda c: c.confidence)

        alternatives = [
            {
                "file": c.file,
                "line_number": c.line_number,
                "confidence": c.confidence,
                "strategy": c.strategy,
            }
            for c in sorted(candidates, key=lambda c: -c.confidence)
            if c is not best
        ][:10]

        snippet = self.read_file(
            best.file,
            start_line=max(1, best.line_number - 2),
            end_line=best.line_number + 2,
        )

        return self._make_result(
            file_path=best.file,
            line_number=best.line_number,
            code_snippet=snippet,
            confidence=best.confidence,
            explanation=(
                f"Found via {best.strategy}: "
                f"{best.file}:{best.line_number} — {best.line_content.strip()}"
            ),
            alternative_locations=alternatives,
        )

    # ------------------------------------------------------------------
    # Strategy helpers
    # ------------------------------------------------------------------

    def _search_css_animations(self) -> list[_Candidate]:
        """Strategy 1: Find @keyframes definitions and animation properties."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"@keyframes\s+\w+", 0.80, "keyframes_def"),
            (r"animation\s*:", 0.75, "animation_shorthand"),
            (r"animation-name\s*:", 0.75, "animation_name"),
            (r"animation-duration\s*:", 0.70, "animation_duration"),
            (r"animation-timing-function\s*:", 0.65, "animation_timing"),
            (r"animation-delay\s*:", 0.65, "animation_delay"),
            (r"animation-iteration-count\s*:", 0.65, "animation_iteration"),
            (r"animation-fill-mode\s*:", 0.65, "animation_fill"),
            (r"animation-direction\s*:", 0.60, "animation_direction"),
            (r"animation-play-state\s*:", 0.60, "animation_play_state"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in CSS_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=15)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"css_animation_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_css_transitions(self) -> list[_Candidate]:
        """Strategy 2: Find CSS transition properties."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"transition\s*:", 0.70, "transition_shorthand"),
            (r"transition-property\s*:", 0.65, "transition_property"),
            (r"transition-duration\s*:", 0.65, "transition_duration"),
            (r"transition-timing-function\s*:", 0.60, "transition_timing"),
            (r"transition-delay\s*:", 0.60, "transition_delay"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in CSS_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=15)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"css_transition_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_js_animation_libs(self) -> list[_Candidate]:
        """Strategy 3: Find usage of JS animation libraries."""
        candidates: list[_Candidate] = []

        patterns = [
            # framer-motion
            (r"from\s+['\"]framer-motion['\"]", 0.80, "framer_motion_import"),
            (r"<motion\.\w+", 0.75, "motion_component"),
            (r"useAnimation\(", 0.70, "useAnimation"),
            (r"animate\s*[:=]", 0.65, "animate_prop"),
            (r"variants\s*[:=]", 0.55, "variants_prop"),
            (r"AnimatePresence", 0.70, "AnimatePresence"),
            # GSAP
            (r"from\s+['\"]gsap['\"]", 0.80, "gsap_import"),
            (r"gsap\.to\(", 0.75, "gsap_to"),
            (r"gsap\.from\(", 0.75, "gsap_from"),
            (r"gsap\.timeline\(", 0.75, "gsap_timeline"),
            (r"ScrollTrigger", 0.70, "gsap_scrolltrigger"),
            # react-spring
            (r"from\s+['\"]@?react-spring", 0.80, "react_spring_import"),
            (r"useSpring\(", 0.75, "useSpring"),
            (r"useSprings\(", 0.70, "useSprings"),
            (r"useTrail\(", 0.70, "useTrail"),
            (r"useTransition\(", 0.70, "useTransition_spring"),
            # Lottie
            (r"from\s+['\"]lottie", 0.70, "lottie_import"),
            (r"<Lottie", 0.65, "Lottie_component"),
            # Web Animations API
            (r"\.animate\(\[", 0.60, "web_animations_api"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in COMPONENT_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"js_animation_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_performance_hints(self) -> list[_Candidate]:
        """Strategy 4: Find animation performance-related properties."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"will-change\s*:", 0.60, "will_change"),
            (r"transform\s*:\s*translate(?:3d|Z)", 0.55, "gpu_transform"),
            (r"backface-visibility\s*:", 0.50, "backface_visibility"),
            (r"contain\s*:\s*(?:layout|paint|strict)", 0.50, "contain"),
            (r"transform\s*:", 0.45, "transform_generic"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_ANIMATION_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"perf_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_accessibility(self) -> list[_Candidate]:
        """Strategy 5: Find reduced-motion preferences and rAF usage."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"prefers-reduced-motion", 0.75, "prefers_reduced_motion"),
            (r"requestAnimationFrame\(", 0.60, "requestAnimationFrame"),
            (r"cancelAnimationFrame\(", 0.55, "cancelAnimationFrame"),
            (r"useReducedMotion\(", 0.70, "useReducedMotion_hook"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_ANIMATION_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"a11y_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates
