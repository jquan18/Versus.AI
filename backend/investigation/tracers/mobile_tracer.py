"""Mobile specialist tracer — locates responsive/mobile issues in source."""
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
STYLE_GLOBS = [
    "**/*.css",
    "**/*.scss",
    "**/*.sass",
    "**/*.less",
]

COMPONENT_GLOBS = [
    "**/*.tsx",
    "**/*.jsx",
]

ALL_GLOBS = STYLE_GLOBS + COMPONENT_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a mobile/responsive issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# MobileTracer
# ---------------------------------------------------------------------------
class MobileTracer(BaseTracer):
    """Finds mobile and responsive design issues in source code.

    Strategies (executed in order, highest confidence first):
    1. Media query search (@media max-width/min-width)
    2. Viewport meta tag search
    3. Touch target sizing (min-height/min-width/padding)
    4. Safe area insets (env(safe-area-inset-*))
    5. Overflow and scroll behavior
    """

    name: str = "mobile_tracer"
    description: str = "Locates mobile and responsive design issues"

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

        element_selector: str = cdp_evidence.get("element_selector", "")
        element_classes: list[str] = cdp_evidence.get("element_classes", [])
        viewport: dict = cdp_evidence.get("viewport", {})
        computed_styles: dict[str, str] = cdp_evidence.get("computed_styles", {})

        # Strategy 1 — media query search
        candidates.extend(self._search_media_queries(viewport, element_classes))

        # Strategy 2 — viewport meta tag
        candidates.extend(self._search_viewport_meta())

        # Strategy 3 — touch target sizing
        candidates.extend(self._search_touch_targets(element_classes, element_selector))

        # Strategy 4 — safe area insets
        candidates.extend(self._search_safe_area_insets())

        # Strategy 5 — overflow and scroll behavior
        candidates.extend(self._search_overflow_issues(element_classes, element_selector))

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No mobile/responsive source locations found for the reported issue.",
            )

        # Pick the best candidate
        best = max(candidates, key=lambda c: c.confidence)

        # Build alternative locations from remaining candidates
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

        # Read a snippet around the best hit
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

    def _search_media_queries(
        self,
        viewport: dict,
        element_classes: list[str],
    ) -> list[_Candidate]:
        """Strategy 1: Search for @media queries with breakpoint rules."""
        candidates: list[_Candidate] = []

        viewport_width = viewport.get("width", 0)

        # Search for all media query definitions
        media_patterns = [
            r"@media\s*\([^)]*max-width\s*:",
            r"@media\s*\([^)]*min-width\s*:",
            r"@media\s*\([^)]*orientation\s*:",
            r"@media\s*screen\s+and",
        ]

        for pattern in media_patterns:
            for glob_pattern in STYLE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=15)
                for hit in hits:
                    # Higher confidence if the breakpoint matches the viewport
                    conf = 0.70
                    if viewport_width:
                        bp_match = re.search(r"(\d+)px", hit["line_content"])
                        if bp_match:
                            breakpoint = int(bp_match.group(1))
                            # Check if viewport width is near this breakpoint
                            if abs(viewport_width - breakpoint) < 100:
                                conf = 0.85

                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy="media_query_search",
                            match=hit["match"],
                        )
                    )

        # Search for CSS-in-JS media queries
        js_media_pattern = r"['\"]@media\s*\("
        for glob_pattern in COMPONENT_GLOBS:
            hits = self.grep(js_media_pattern, glob=glob_pattern, max_results=10)
            for hit in hits:
                candidates.append(
                    _Candidate(
                        file=hit["file"],
                        line_number=hit["line_number"],
                        line_content=hit["line_content"],
                        confidence=0.65,
                        strategy="css_in_js_media_query",
                        match=hit["match"],
                    )
                )

        return candidates

    def _search_viewport_meta(self) -> list[_Candidate]:
        """Strategy 2: Search for viewport meta tag configuration."""
        candidates: list[_Candidate] = []

        viewport_patterns = [
            r"<meta\s[^>]*viewport",
            r"viewport.*content\s*=",
            r"initial-scale",
            r"user-scalable",
        ]

        search_globs = ["**/*.html", "**/*.tsx", "**/*.jsx", "**/index.*"]

        for pattern in viewport_patterns:
            for glob_pattern in search_globs:
                hits = self.grep(pattern, glob=glob_pattern, max_results=5)
                for hit in hits:
                    # Flag if user-scalable=no (bad for accessibility)
                    conf = 0.60
                    if "user-scalable" in hit["line_content"] and "no" in hit["line_content"]:
                        conf = 0.80

                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy="viewport_meta_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_touch_targets(
        self,
        element_classes: list[str],
        element_selector: str,
    ) -> list[_Candidate]:
        """Strategy 3: Search for small touch targets."""
        candidates: list[_Candidate] = []

        # Search for small sizing values that would create small touch targets
        size_patterns = [
            r"min-height\s*:\s*([12]\d|[1-9])px",
            r"min-width\s*:\s*([12]\d|[1-9])px",
            r"height\s*:\s*([12]\d|[1-9])px",
            r"width\s*:\s*([12]\d|[1-9])px",
            r"padding\s*:\s*[0-4]px",
        ]

        for pattern in size_patterns:
            for glob_pattern in STYLE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.65,
                            strategy="touch_target_search",
                            match=hit["match"],
                        )
                    )

        # Search class-specific sizing
        for class_name in element_classes:
            pattern = rf"\.{re.escape(class_name)}\s*\{{"
            for glob_pattern in STYLE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=5)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.60,
                            strategy="touch_target_class_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_safe_area_insets(self) -> list[_Candidate]:
        """Strategy 4: Search for safe area inset handling (notch/dynamic island)."""
        candidates: list[_Candidate] = []

        safe_area_patterns = [
            r"env\(safe-area-inset",
            r"safe-area-inset",
            r"padding-top\s*:\s*env\(",
            r"padding-bottom\s*:\s*env\(",
            r"viewport-fit\s*=\s*cover",
        ]

        for pattern in safe_area_patterns:
            for glob_pattern in ALL_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.70,
                            strategy="safe_area_inset_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_overflow_issues(
        self,
        element_classes: list[str],
        element_selector: str,
    ) -> list[_Candidate]:
        """Strategy 5: Search for overflow and horizontal scroll issues."""
        candidates: list[_Candidate] = []

        overflow_patterns = [
            r"overflow(-x)?\s*:\s*(hidden|scroll|auto)",
            r"overflow-x\s*:\s*hidden",
            r"white-space\s*:\s*nowrap",
            r"position\s*:\s*fixed",
            r"width\s*:\s*100vw",
        ]

        for pattern in overflow_patterns:
            for glob_pattern in STYLE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.55,
                            strategy="overflow_search",
                            match=hit["match"],
                        )
                    )

        return candidates
