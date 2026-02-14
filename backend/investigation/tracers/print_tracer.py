"""Print specialist tracer — locates print stylesheet and print layout issues."""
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
    "**/*.ts",
]

ALL_PRINT_GLOBS = CSS_GLOBS + COMPONENT_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a print layout issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# PrintTracer
# ---------------------------------------------------------------------------
class PrintTracer(BaseTracer):
    """Finds print stylesheet and print layout issues in source.

    Strategies (executed in order):
    1. Print media queries — @media print
    2. Print-specific CSS — page-break, break-before/after, orphans, widows
    3. Print visibility — display:none in @media print, .no-print
    4. Page setup — @page rules, size, margins
    5. Print JS triggers — window.print, onbeforeprint, onafterprint
    """

    name: str = "print_tracer"
    description: str = "Locates print stylesheet and print layout issues in source"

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

        # Strategy 1 — print media queries
        candidates.extend(self._search_print_media_queries())

        # Strategy 2 — print-specific CSS properties
        candidates.extend(self._search_print_css_properties())

        # Strategy 3 — print visibility
        candidates.extend(self._search_print_visibility())

        # Strategy 4 — page setup
        candidates.extend(self._search_page_setup())

        # Strategy 5 — print JS triggers
        candidates.extend(self._search_print_js_triggers())

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No print layout source locations found for the reported issue.",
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

    def _search_print_media_queries(self) -> list[_Candidate]:
        """Strategy 1: Find @media print queries."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"@media\s+print", 0.90, "media_print"),
            (r"@media\s+(?:only\s+)?print", 0.90, "media_only_print"),
            (r"@media\s+not\s+print", 0.80, "media_not_print"),
            (r"media\s*=\s*['\"]print['\"]", 0.85, "link_media_print"),
            (r"@import.*print", 0.75, "import_print"),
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
                            strategy=f"print_media_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_print_css_properties(self) -> list[_Candidate]:
        """Strategy 2: Find print-specific CSS properties."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"page-break-before\s*:", 0.80, "page_break_before"),
            (r"page-break-after\s*:", 0.80, "page_break_after"),
            (r"page-break-inside\s*:", 0.80, "page_break_inside"),
            (r"break-before\s*:", 0.80, "break_before"),
            (r"break-after\s*:", 0.80, "break_after"),
            (r"break-inside\s*:", 0.80, "break_inside"),
            (r"orphans\s*:", 0.75, "orphans"),
            (r"widows\s*:", 0.75, "widows"),
            (r"print-color-adjust\s*:", 0.75, "print_color_adjust"),
            (r"-webkit-print-color-adjust\s*:", 0.75, "webkit_print_color_adjust"),
            (r"color-adjust\s*:", 0.70, "color_adjust"),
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
                            strategy=f"print_css_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_print_visibility(self) -> list[_Candidate]:
        """Strategy 3: Find print visibility rules."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"\.no-print", 0.85, "no_print_class"),
            (r"\.print-only", 0.85, "print_only_class"),
            (r"\.hide-print", 0.80, "hide_print_class"),
            (r"\.print-hide", 0.80, "print_hide_class"),
            (r"\.visible-print", 0.80, "visible_print_class"),
            (r"\.hidden-print", 0.80, "hidden_print_class"),
            (r"display\s*:\s*none.*print", 0.70, "display_none_print"),
            (r"visibility\s*:\s*hidden.*print", 0.65, "visibility_hidden_print"),
            (r"noPrint|no-print", 0.70, "no_print_generic"),
            (r"printHidden|print-hidden", 0.70, "print_hidden_generic"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_PRINT_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"print_visibility_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_page_setup(self) -> list[_Candidate]:
        """Strategy 4: Find @page rules and page setup."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"@page\s*\{", 0.90, "page_rule"),
            (r"@page\s+:first", 0.85, "page_first"),
            (r"@page\s+:left", 0.85, "page_left"),
            (r"@page\s+:right", 0.85, "page_right"),
            (r"@page\s+:blank", 0.80, "page_blank"),
            (r"size\s*:\s*(?:A[0-5]|letter|legal|portrait|landscape)", 0.85, "page_size"),
            (r"margin\s*:.*(?:cm|mm|in|pt)", 0.65, "page_margin_units"),
            (r"marks\s*:", 0.70, "page_marks"),
            (r"bleed\s*:", 0.70, "page_bleed"),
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
                            strategy=f"page_setup_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_print_js_triggers(self) -> list[_Candidate]:
        """Strategy 5: Find JavaScript print triggers and handlers."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"window\.print\s*\(", 0.90, "window_print"),
            (r"onbeforeprint", 0.85, "onbeforeprint"),
            (r"onafterprint", 0.85, "onafterprint"),
            (r"addEventListener\s*\(\s*['\"]beforeprint['\"]", 0.85, "add_beforeprint"),
            (r"addEventListener\s*\(\s*['\"]afterprint['\"]", 0.85, "add_afterprint"),
            (r"matchMedia\s*\(\s*['\"]print['\"]", 0.80, "matchmedia_print"),
            (r"react-to-print", 0.80, "react_to_print"),
            (r"useReactToPrint", 0.80, "use_react_to_print"),
            (r"printJS|print-js", 0.75, "print_js_lib"),
            (r"printPage|printDocument|handlePrint", 0.70, "print_handler"),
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
                            strategy=f"print_js_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates
