"""Component specialist tracer — locates component source for UI issues."""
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
    "**/*.svelte",
    "**/*.html",
]


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a component issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# ComponentTracer
# ---------------------------------------------------------------------------
class ComponentTracer(BaseTracer):
    """Finds the component source responsible for a UI issue.

    Strategies (executed in order, highest confidence first):
    1. Component name search (from CDP evidence)
    2. Class name search (className= in JSX/TSX)
    3. Data-testid search (data-testid attributes)
    4. Element text content search (literal text in component)
    """

    name: str = "component_tracer"
    description: str = "Locates component source files responsible for UI issues"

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

        component_name: str = cdp_evidence.get("component_name", "")
        element_classes: list[str] = cdp_evidence.get("element_classes", [])
        element_selector: str = cdp_evidence.get("element_selector", "")
        element_text: str = cdp_evidence.get("element_text", "")
        data_testid: str = cdp_evidence.get("data_testid", "")

        # Strategy 1 — search by component name from CDP
        if component_name:
            candidates.extend(self._search_by_component_name(component_name))

        # Strategy 2 — search by class names in JSX (className=)
        candidates.extend(self._search_by_class_names(element_classes))

        # Strategy 3 — search by data-testid
        if data_testid:
            candidates.extend(self._search_by_data_testid(data_testid))

        # Strategy 4 — search by element text content
        if element_text:
            candidates.extend(self._search_by_text_content(element_text))

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No component source locations found for the reported issue.",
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

    def _search_by_component_name(self, component_name: str) -> list[_Candidate]:
        """Strategy 1: Search for component definition by name."""
        candidates: list[_Candidate] = []

        # Search for function/class component definitions
        patterns = [
            rf"(function|const|class)\s+{re.escape(component_name)}\b",
            rf"export\s+(default\s+)?(function|const|class)\s+{re.escape(component_name)}\b",
            rf"<{re.escape(component_name)}[\s/>]",
        ]

        for pattern in patterns:
            for glob_pattern in COMPONENT_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    # Higher confidence for definitions vs usages
                    is_definition = "function" in hit["line_content"] or \
                                    "const" in hit["line_content"] or \
                                    "class" in hit["line_content"]
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.85 if is_definition else 0.70,
                            strategy="component_name_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_by_class_names(self, class_names: list[str]) -> list[_Candidate]:
        """Strategy 2: Search for className= references in JSX/TSX."""
        candidates: list[_Candidate] = []

        for class_name in class_names:
            # JSX className attribute containing the class
            pattern = rf'className\s*=\s*["\{{][^"]*{re.escape(class_name)}'
            for glob_pattern in ["**/*.tsx", "**/*.jsx"]:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.70,
                            strategy="class_name_jsx_search",
                            match=hit["match"],
                        )
                    )

            # Vue class binding
            vue_pattern = rf'class\s*=\s*["\{{][^"]*{re.escape(class_name)}'
            hits = self.grep(vue_pattern, glob="**/*.vue", max_results=10)
            for hit in hits:
                candidates.append(
                    _Candidate(
                        file=hit["file"],
                        line_number=hit["line_number"],
                        line_content=hit["line_content"],
                        confidence=0.70,
                        strategy="class_name_vue_search",
                        match=hit["match"],
                    )
                )

        return candidates

    def _search_by_data_testid(self, data_testid: str) -> list[_Candidate]:
        """Strategy 3: Search by data-testid attribute."""
        candidates: list[_Candidate] = []

        pattern = rf'data-testid\s*=\s*["\']?{re.escape(data_testid)}'
        for glob_pattern in COMPONENT_GLOBS:
            hits = self.grep(pattern, glob=glob_pattern, max_results=10)
            for hit in hits:
                candidates.append(
                    _Candidate(
                        file=hit["file"],
                        line_number=hit["line_number"],
                        line_content=hit["line_content"],
                        confidence=0.80,
                        strategy="data_testid_search",
                        match=hit["match"],
                    )
                )

        return candidates

    def _search_by_text_content(self, text: str) -> list[_Candidate]:
        """Strategy 4: Search for literal text content in component files."""
        candidates: list[_Candidate] = []

        # Truncate long text to first meaningful chunk
        search_text = text.strip()[:60]
        if not search_text:
            return candidates

        pattern = re.escape(search_text)
        for glob_pattern in COMPONENT_GLOBS:
            hits = self.grep(pattern, glob=glob_pattern, max_results=10)
            for hit in hits:
                candidates.append(
                    _Candidate(
                        file=hit["file"],
                        line_number=hit["line_number"],
                        line_content=hit["line_content"],
                        confidence=0.50,
                        strategy="text_content_search",
                        match=hit["match"],
                    )
                )

        return candidates
