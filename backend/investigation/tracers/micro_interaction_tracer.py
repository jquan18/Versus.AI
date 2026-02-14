"""Micro-interaction specialist tracer — locates hover, click feedback, and scroll effect issues."""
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

ALL_INTERACTION_GLOBS = CSS_GLOBS + COMPONENT_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a micro-interaction issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# MicroInteractionTracer
# ---------------------------------------------------------------------------
class MicroInteractionTracer(BaseTracer):
    """Finds micro-interaction issues (hover states, click feedback, scroll effects).

    Strategies (executed in order):
    1. Hover/focus styles — :hover, :focus, :active pseudo-classes
    2. Cursor styles — cursor: pointer, cursor: not-allowed
    3. User feedback — loading spinners, skeleton screens, toast notifications
    4. Scroll effects — scroll-snap, scroll-behavior, IntersectionObserver
    5. Touch interactions — touch-action, -webkit-tap-highlight-color, :active on mobile
    """

    name: str = "micro_interaction_tracer"
    description: str = "Locates micro-interaction issues (hover, click feedback, scroll effects)"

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

        # Strategy 1 — hover/focus styles
        candidates.extend(self._search_hover_focus_styles())

        # Strategy 2 — cursor styles
        candidates.extend(self._search_cursor_styles())

        # Strategy 3 — user feedback
        candidates.extend(self._search_user_feedback())

        # Strategy 4 — scroll effects
        candidates.extend(self._search_scroll_effects())

        # Strategy 5 — touch interactions
        candidates.extend(self._search_touch_interactions())

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No micro-interaction source locations found for the reported issue.",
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

    def _search_hover_focus_styles(self) -> list[_Candidate]:
        """Strategy 1: Find :hover, :focus, :active pseudo-class styles."""
        candidates: list[_Candidate] = []

        patterns = [
            (r":hover\s*\{", 0.85, "hover_block"),
            (r":hover", 0.70, "hover_generic"),
            (r":focus\s*\{", 0.85, "focus_block"),
            (r":focus-visible\s*\{", 0.85, "focus_visible_block"),
            (r":focus-within\s*\{", 0.80, "focus_within_block"),
            (r":focus", 0.65, "focus_generic"),
            (r":active\s*\{", 0.80, "active_block"),
            (r":active", 0.60, "active_generic"),
            (r"onMouseEnter|onMouseLeave", 0.75, "mouse_enter_leave"),
            (r"onFocus\s*=|onBlur\s*=", 0.70, "focus_blur_handler"),
            (r"hover:\w+", 0.70, "tailwind_hover"),
            (r"focus:\w+", 0.70, "tailwind_focus"),
            (r"active:\w+", 0.65, "tailwind_active"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_INTERACTION_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"hover_focus_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_cursor_styles(self) -> list[_Candidate]:
        """Strategy 2: Find cursor style declarations."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"cursor\s*:\s*pointer", 0.80, "cursor_pointer"),
            (r"cursor\s*:\s*not-allowed", 0.80, "cursor_not_allowed"),
            (r"cursor\s*:\s*grab", 0.75, "cursor_grab"),
            (r"cursor\s*:\s*grabbing", 0.75, "cursor_grabbing"),
            (r"cursor\s*:\s*wait", 0.70, "cursor_wait"),
            (r"cursor\s*:\s*progress", 0.70, "cursor_progress"),
            (r"cursor\s*:\s*move", 0.70, "cursor_move"),
            (r"cursor\s*:\s*text", 0.60, "cursor_text"),
            (r"cursor\s*:\s*default", 0.55, "cursor_default"),
            (r"cursor\s*:\s*none", 0.65, "cursor_none"),
            (r"pointer-events\s*:\s*none", 0.75, "pointer_events_none"),
            (r"pointer-events\s*:", 0.60, "pointer_events"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in CSS_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"cursor_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_user_feedback(self) -> list[_Candidate]:
        """Strategy 3: Find loading spinners, skeletons, toast notifications."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"Spinner|spinner|LoadingSpinner", 0.80, "spinner"),
            (r"Skeleton|skeleton", 0.80, "skeleton"),
            (r"Toast|toast|Toaster|toaster", 0.75, "toast"),
            (r"Snackbar|snackbar", 0.75, "snackbar"),
            (r"isLoading|is_loading", 0.70, "is_loading"),
            (r"loading\s*&&|loading\s*\?", 0.65, "loading_conditional"),
            (r"Ripple|ripple", 0.70, "ripple_effect"),
            (r"Tooltip|tooltip", 0.65, "tooltip"),
            (r"Popover|popover", 0.60, "popover"),
            (r"progress-bar|ProgressBar|progressBar", 0.70, "progress_bar"),
            (r"aria-busy\s*=", 0.65, "aria_busy"),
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
                            strategy=f"feedback_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_scroll_effects(self) -> list[_Candidate]:
        """Strategy 4: Find scroll-snap, scroll-behavior, IntersectionObserver."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"scroll-snap-type\s*:", 0.85, "scroll_snap_type"),
            (r"scroll-snap-align\s*:", 0.80, "scroll_snap_align"),
            (r"scroll-snap-stop\s*:", 0.75, "scroll_snap_stop"),
            (r"scroll-behavior\s*:\s*smooth", 0.85, "scroll_behavior_smooth"),
            (r"scroll-behavior\s*:", 0.70, "scroll_behavior"),
            (r"scroll-padding\s*:", 0.65, "scroll_padding"),
            (r"scroll-margin\s*:", 0.65, "scroll_margin"),
            (r"IntersectionObserver", 0.80, "intersection_observer"),
            (r"useInView\s*\(", 0.80, "use_in_view"),
            (r"onScroll\s*=", 0.65, "on_scroll_handler"),
            (r"scrollIntoView\s*\(", 0.70, "scroll_into_view"),
            (r"scrollTo\s*\(", 0.65, "scroll_to"),
            (r"useScroll\s*\(", 0.75, "use_scroll_hook"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_INTERACTION_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"scroll_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_touch_interactions(self) -> list[_Candidate]:
        """Strategy 5: Find touch interaction styles and handlers."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"touch-action\s*:", 0.80, "touch_action"),
            (r"-webkit-tap-highlight-color\s*:", 0.80, "tap_highlight_color"),
            (r"touchstart|touchend|touchmove", 0.75, "touch_events"),
            (r"onTouchStart|onTouchEnd|onTouchMove", 0.75, "react_touch_events"),
            (r"user-select\s*:\s*none", 0.70, "user_select_none"),
            (r"-webkit-user-select\s*:", 0.65, "webkit_user_select"),
            (r"overscroll-behavior\s*:", 0.65, "overscroll_behavior"),
            (r"@media\s*\(hover\s*:", 0.75, "media_hover_query"),
            (r"@media\s*\(pointer\s*:", 0.75, "media_pointer_query"),
            (r"-webkit-touch-callout\s*:", 0.60, "touch_callout"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_INTERACTION_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"touch_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates
