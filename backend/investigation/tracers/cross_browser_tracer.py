"""Cross-browser specialist tracer — locates cross-browser compatibility issues."""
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

JS_GLOBS = [
    "**/*.ts",
    "**/*.tsx",
    "**/*.js",
    "**/*.jsx",
]

ALL_BROWSER_GLOBS = CSS_GLOBS + JS_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a cross-browser issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# CrossBrowserTracer
# ---------------------------------------------------------------------------
class CrossBrowserTracer(BaseTracer):
    """Finds cross-browser compatibility issues in source.

    Strategies (executed in order):
    1. Vendor prefixes — -webkit-, -moz-, -ms-, -o-
    2. Feature detection — CSS.supports, @supports, Modernizr
    3. Browser-specific CSS hacks — _:-ms-input-placeholder, etc.
    4. Polyfills and shims — core-js, babel, polyfill imports
    5. Can I Use feature usage — backdrop-filter, gap, aspect-ratio, etc.
    """

    name: str = "cross_browser_tracer"
    description: str = "Locates cross-browser compatibility issues in source"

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

        # Strategy 1 — vendor prefixes
        candidates.extend(self._search_vendor_prefixes())

        # Strategy 2 — feature detection
        candidates.extend(self._search_feature_detection())

        # Strategy 3 — browser-specific CSS hacks
        candidates.extend(self._search_browser_hacks())

        # Strategy 4 — polyfills and shims
        candidates.extend(self._search_polyfills())

        # Strategy 5 — Can I Use feature usage
        candidates.extend(self._search_modern_features())

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No cross-browser compatibility source locations found for the reported issue.",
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

    def _search_vendor_prefixes(self) -> list[_Candidate]:
        """Strategy 1: Find vendor-prefixed CSS properties."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"-webkit-[\w-]+\s*:", 0.75, "webkit_prefix"),
            (r"-moz-[\w-]+\s*:", 0.75, "moz_prefix"),
            (r"-ms-[\w-]+\s*:", 0.75, "ms_prefix"),
            (r"-o-[\w-]+\s*:", 0.70, "o_prefix"),
            (r"-webkit-appearance\s*:", 0.80, "webkit_appearance"),
            (r"-webkit-overflow-scrolling\s*:", 0.80, "webkit_overflow_scrolling"),
            (r"-webkit-tap-highlight-color\s*:", 0.75, "webkit_tap_highlight"),
            (r"-ms-overflow-style\s*:", 0.75, "ms_overflow_style"),
            (r"-moz-appearance\s*:", 0.75, "moz_appearance"),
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
                            strategy=f"vendor_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_feature_detection(self) -> list[_Candidate]:
        """Strategy 2: Find feature detection mechanisms."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"@supports\s*\(", 0.85, "supports_query"),
            (r"@supports\s+not\s*\(", 0.85, "supports_not_query"),
            (r"CSS\.supports\s*\(", 0.85, "css_supports_api"),
            (r"Modernizr", 0.80, "modernizr"),
            (r"window\.navigator\.userAgent", 0.70, "user_agent_sniff"),
            (r"navigator\.userAgent", 0.70, "navigator_user_agent"),
            (r"'ontouchstart'\s+in\s+window", 0.65, "touch_detect"),
            (r"window\.matchMedia\s*\(", 0.60, "matchmedia"),
            (r"typeof\s+document\s*!==?\s*['\"]undefined['\"]", 0.55, "document_check"),
            (r"typeof\s+window\s*!==?\s*['\"]undefined['\"]", 0.55, "window_check"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_BROWSER_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"feature_detect_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_browser_hacks(self) -> list[_Candidate]:
        """Strategy 3: Find browser-specific CSS hacks."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"_:-ms-input-placeholder", 0.85, "ms_input_placeholder_hack"),
            (r"_:-ms-fullscreen", 0.85, "ms_fullscreen_hack"),
            (r"@-moz-document", 0.80, "moz_document"),
            (r"::-ms-[\w-]+", 0.75, "ms_pseudo_element"),
            (r"::-webkit-[\w-]+", 0.70, "webkit_pseudo_element"),
            (r"::-moz-[\w-]+", 0.70, "moz_pseudo_element"),
            (r"\\0\s*;", 0.65, "ie_backslash_hack"),
            (r"@media\s+screen\s+and\s*\(-ms-high-contrast", 0.80, "ms_high_contrast"),
            (r"@media\s+all\s+and\s*\(-webkit-min-device-pixel-ratio", 0.70, "webkit_dpr"),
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
                            strategy=f"browser_hack_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_polyfills(self) -> list[_Candidate]:
        """Strategy 4: Find polyfill and shim imports."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"from\s+['\"]core-js", 0.80, "core_js_import"),
            (r"require\s*\(\s*['\"]core-js", 0.80, "core_js_require"),
            (r"from\s+['\"]@babel/polyfill['\"]", 0.80, "babel_polyfill"),
            (r"polyfill", 0.60, "polyfill_generic"),
            (r"from\s+['\"]whatwg-fetch['\"]", 0.70, "whatwg_fetch"),
            (r"from\s+['\"]intersection-observer['\"]", 0.70, "intersection_observer_polyfill"),
            (r"from\s+['\"]resize-observer-polyfill['\"]", 0.70, "resize_observer_polyfill"),
            (r"from\s+['\"]smoothscroll-polyfill['\"]", 0.65, "smoothscroll_polyfill"),
            (r"from\s+['\"]unfetch['\"]", 0.65, "unfetch_polyfill"),
            (r"browserslist|\.browserslistrc", 0.60, "browserslist_config"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in JS_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"polyfill_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_modern_features(self) -> list[_Candidate]:
        """Strategy 5: Find usage of modern CSS features with limited browser support."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"backdrop-filter\s*:", 0.80, "backdrop_filter"),
            (r"aspect-ratio\s*:", 0.75, "aspect_ratio"),
            (r"gap\s*:\s*\d", 0.60, "flexbox_gap"),
            (r"container-type\s*:", 0.80, "container_queries"),
            (r"@container\s", 0.80, "container_query_rule"),
            (r":has\s*\(", 0.75, "has_selector"),
            (r"subgrid", 0.75, "subgrid"),
            (r"color-mix\s*\(", 0.70, "color_mix"),
            (r"@layer\s", 0.70, "cascade_layers"),
            (r"@scope\s", 0.70, "scope_rule"),
            (r"text-wrap\s*:\s*balance", 0.70, "text_wrap_balance"),
            (r":where\s*\(", 0.60, "where_pseudo"),
            (r":is\s*\(", 0.60, "is_pseudo"),
            (r"accent-color\s*:", 0.65, "accent_color"),
            (r"overscroll-behavior\s*:", 0.65, "overscroll_behavior"),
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
                            strategy=f"modern_css_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates
