"""Accessibility specialist tracer — locates a11y issues in source."""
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
COMPONENT_GLOBS = [
    "**/*.tsx",
    "**/*.jsx",
    "**/*.vue",
]

STYLE_GLOBS = [
    "**/*.css",
    "**/*.scss",
    "**/*.sass",
    "**/*.less",
]

ALL_GLOBS = COMPONENT_GLOBS + STYLE_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for an accessibility issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# AccessibilityTracer
# ---------------------------------------------------------------------------
class AccessibilityTracer(BaseTracer):
    """Finds accessibility violations in source code.

    Strategies (executed in order, highest confidence first):
    1. Element-specific a11y check (match element_selector to ARIA violations)
    2. Missing ARIA attributes (img without alt, input without label)
    3. Focus management issues (:focus, tabindex, outline)
    4. Touch target sizing (padding/min-height in CSS)
    5. Color contrast and visibility patterns
    """

    name: str = "accessibility_tracer"
    description: str = "Locates accessibility violations in source files"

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
        element_tag: str = cdp_evidence.get("element_tag", "")
        element_attributes: dict[str, str] = cdp_evidence.get("element_attributes", {})
        accessibility_tree: dict = cdp_evidence.get("accessibility_tree", {})

        # Strategy 1 — element-specific ARIA check
        if element_selector:
            candidates.extend(
                self._search_element_aria(element_selector, element_tag, element_attributes)
            )

        # Strategy 2 — missing ARIA attributes (img without alt, input without label)
        candidates.extend(self._search_missing_aria(element_tag))

        # Strategy 3 — focus management issues
        candidates.extend(self._search_focus_management(element_selector, element_classes))

        # Strategy 4 — touch target sizing
        candidates.extend(self._search_touch_targets(element_classes, element_selector))

        # Strategy 5 — color contrast and visibility
        candidates.extend(self._search_contrast_issues(element_classes))

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No accessibility source locations found for the reported issue.",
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

    def _search_element_aria(
        self,
        element_selector: str,
        element_tag: str,
        element_attributes: dict[str, str],
    ) -> list[_Candidate]:
        """Strategy 1: Cross-reference element_selector with WCAG rules."""
        candidates: list[_Candidate] = []

        # Search for the element in component files to check ARIA attributes
        if element_selector:
            pattern = re.escape(element_selector)
            for glob_pattern in COMPONENT_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    # Check if the line has ARIA attributes
                    has_aria = bool(re.search(r'aria-|role\s*=', hit["line_content"]))
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.85 if not has_aria else 0.60,
                            strategy="element_aria_check",
                            match=hit["match"],
                        )
                    )

        # Search for elements missing role attribute on interactive elements
        if element_tag in ("div", "span") and not element_attributes.get("role"):
            # Likely a div/span being used as an interactive element
            click_pattern = rf"<{re.escape(element_tag)}[^>]*onClick"
            for glob_pattern in COMPONENT_GLOBS:
                hits = self.grep(click_pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    if "role=" not in hit["line_content"]:
                        candidates.append(
                            _Candidate(
                                file=hit["file"],
                                line_number=hit["line_number"],
                                line_content=hit["line_content"],
                                confidence=0.80,
                                strategy="missing_role_on_interactive",
                                match=hit["match"],
                            )
                        )

        return candidates

    def _search_missing_aria(self, element_tag: str) -> list[_Candidate]:
        """Strategy 2: Search for img without alt, input without label."""
        candidates: list[_Candidate] = []

        if element_tag == "img" or not element_tag:
            # Search for img tags missing alt attribute
            img_pattern = r"<img\s[^>]*(?!alt\s*=)[^>]*/?>"
            for glob_pattern in COMPONENT_GLOBS:
                hits = self.grep(img_pattern, glob=glob_pattern, max_results=15)
                for hit in hits:
                    if "alt=" not in hit["line_content"]:
                        candidates.append(
                            _Candidate(
                                file=hit["file"],
                                line_number=hit["line_number"],
                                line_content=hit["line_content"],
                                confidence=0.85,
                                strategy="img_missing_alt",
                                match=hit["match"],
                            )
                        )

        if element_tag == "input" or not element_tag:
            # Search for input tags missing associated labels
            input_pattern = r"<input\s[^>]*(?!aria-label)"
            for glob_pattern in COMPONENT_GLOBS:
                hits = self.grep(input_pattern, glob=glob_pattern, max_results=15)
                for hit in hits:
                    if "aria-label" not in hit["line_content"] and \
                       "aria-labelledby" not in hit["line_content"] and \
                       "id=" not in hit["line_content"]:
                        candidates.append(
                            _Candidate(
                                file=hit["file"],
                                line_number=hit["line_number"],
                                line_content=hit["line_content"],
                                confidence=0.80,
                                strategy="input_missing_label",
                                match=hit["match"],
                            )
                        )

        return candidates

    def _search_focus_management(
        self,
        element_selector: str,
        element_classes: list[str],
    ) -> list[_Candidate]:
        """Strategy 3: Search for focus management issues."""
        candidates: list[_Candidate] = []

        # Search for outline:none or outline:0 (suppressed focus indicators)
        outline_pattern = r"outline\s*:\s*(none|0)\b"
        for glob_pattern in STYLE_GLOBS:
            hits = self.grep(outline_pattern, glob=glob_pattern, max_results=10)
            for hit in hits:
                candidates.append(
                    _Candidate(
                        file=hit["file"],
                        line_number=hit["line_number"],
                        line_content=hit["line_content"],
                        confidence=0.75,
                        strategy="focus_outline_suppressed",
                        match=hit["match"],
                    )
                )

        # Search for tabindex usage (tabindex > 0 is bad practice)
        tabindex_pattern = r'tabindex\s*=\s*["\']?(-?\d+)'
        for glob_pattern in COMPONENT_GLOBS:
            hits = self.grep(tabindex_pattern, glob=glob_pattern, max_results=10)
            for hit in hits:
                # Check for positive tabindex (bad for a11y)
                tab_match = re.search(r'tabindex\s*=\s*["\']?(\d+)', hit["line_content"])
                if tab_match and int(tab_match.group(1)) > 0:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.70,
                            strategy="positive_tabindex",
                            match=hit["match"],
                        )
                    )

        # Search for :focus-visible or :focus pseudo-class definitions
        focus_pattern = r":focus(-visible)?\s*\{"
        for glob_pattern in STYLE_GLOBS:
            hits = self.grep(focus_pattern, glob=glob_pattern, max_results=10)
            for hit in hits:
                candidates.append(
                    _Candidate(
                        file=hit["file"],
                        line_number=hit["line_number"],
                        line_content=hit["line_content"],
                        confidence=0.50,
                        strategy="focus_style_definition",
                        match=hit["match"],
                    )
                )

        return candidates

    def _search_touch_targets(
        self,
        element_classes: list[str],
        element_selector: str,
    ) -> list[_Candidate]:
        """Strategy 4: Search for small touch targets in CSS."""
        candidates: list[_Candidate] = []

        # Search for small min-height/min-width values (< 44px recommended)
        size_patterns = [
            r"min-height\s*:\s*\d{1,2}px",
            r"min-width\s*:\s*\d{1,2}px",
            r"padding\s*:\s*[0-3]px",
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
                            confidence=0.60,
                            strategy="touch_target_size",
                            match=hit["match"],
                        )
                    )

        # Search for class-specific touch target issues
        for class_name in element_classes:
            escaped = re.escape(f".{class_name}")
            pattern = rf"\.{re.escape(class_name)}\s*\{{"
            for glob_pattern in STYLE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=5)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.55,
                            strategy="touch_target_class",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_contrast_issues(self, element_classes: list[str]) -> list[_Candidate]:
        """Strategy 5: Search for color contrast and visibility patterns."""
        candidates: list[_Candidate] = []

        # Search for low-contrast color patterns (light gray on white, etc.)
        contrast_patterns = [
            r"color\s*:\s*(#[a-fA-F0-9]{3,8}|rgba?\([^)]+\))",
            r"opacity\s*:\s*0\.[0-4]\b",
            r"visibility\s*:\s*hidden",
        ]

        for pattern in contrast_patterns:
            for glob_pattern in STYLE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.45,
                            strategy="contrast_check",
                            match=hit["match"],
                        )
                    )

        return candidates
