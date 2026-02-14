"""Business logic specialist tracer — locates logic/state bugs in source."""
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
CODE_GLOBS = [
    "**/*.ts",
    "**/*.tsx",
    "**/*.js",
    "**/*.jsx",
]


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a business logic issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# BusinessLogicTracer
# ---------------------------------------------------------------------------
class BusinessLogicTracer(BaseTracer):
    """Finds business logic bugs in source code.

    Strategies (executed in order, highest confidence first):
    1. Stack trace parsing (extract file:line from console_errors)
    2. Null/undefined checks (missing null guards)
    3. State management patterns (useState, Redux, Zustand, etc.)
    4. Event handler search (onClick, onChange, onSubmit)
    5. Conditional logic search (if/else, ternary, switch)
    """

    name: str = "business_logic_tracer"
    description: str = "Locates business logic bugs and state issues in source"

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

        console_errors: list[str] = cdp_evidence.get("console_errors", [])
        element_selector: str = cdp_evidence.get("element_selector", "")
        component_name: str = cdp_evidence.get("component_name", "")
        element_text: str = cdp_evidence.get("element_text", "")

        # Strategy 1 — parse stack traces from console_errors
        candidates.extend(self._search_stack_traces(console_errors))

        # Strategy 2 — null/undefined check patterns
        candidates.extend(self._search_null_checks(console_errors, component_name))

        # Strategy 3 — state management patterns
        candidates.extend(self._search_state_management(component_name, element_selector))

        # Strategy 4 — event handler search
        candidates.extend(self._search_event_handlers(element_selector, component_name))

        # Strategy 5 — conditional logic search
        candidates.extend(self._search_conditional_logic(issue_text, component_name))

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No business logic source locations found for the reported issue.",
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

    def _search_stack_traces(self, console_errors: list[str]) -> list[_Candidate]:
        """Strategy 1: Parse stack traces to extract file:line references."""
        candidates: list[_Candidate] = []

        for error in console_errors:
            error_str = str(error)

            # Match patterns like "at Component (file.tsx:42:10)"
            # or "file.tsx:42:10" or "file.js:42"
            stack_patterns = [
                r"at\s+\w+\s+\(([^:]+):(\d+):\d+\)",
                r"at\s+([^:]+):(\d+):\d+",
                r"([^\s(]+\.[jt]sx?):(\d+)",
            ]

            for pattern in stack_patterns:
                matches = re.findall(pattern, error_str)
                for file_ref, line_ref in matches:
                    # Clean up the file reference
                    filename = file_ref.rsplit("/", 1)[-1] if "/" in file_ref else file_ref
                    if not filename.endswith((".ts", ".tsx", ".js", ".jsx")):
                        continue

                    line_num = int(line_ref)

                    # Search for the file in the repo
                    hits = self.grep(
                        r".",  # match anything — we just want to find the file
                        glob=f"**/{filename}",
                        max_results=1,
                    )

                    if hits:
                        # Read the specific line
                        try:
                            content = self.read_file(
                                hits[0]["file"],
                                start_line=line_num,
                                end_line=line_num,
                            )
                            candidates.append(
                                _Candidate(
                                    file=hits[0]["file"],
                                    line_number=line_num,
                                    line_content=content.strip(),
                                    confidence=0.90,
                                    strategy="stack_trace_parse",
                                    match=filename,
                                )
                            )
                        except Exception:
                            candidates.append(
                                _Candidate(
                                    file=hits[0]["file"],
                                    line_number=line_num,
                                    line_content="(could not read line)",
                                    confidence=0.85,
                                    strategy="stack_trace_parse",
                                    match=filename,
                                )
                            )

        return candidates

    def _search_null_checks(
        self,
        console_errors: list[str],
        component_name: str,
    ) -> list[_Candidate]:
        """Strategy 2: Search for missing null/undefined guards."""
        candidates: list[_Candidate] = []

        # Check if errors mention null/undefined
        has_null_error = any(
            any(kw in str(e).lower() for kw in ("null", "undefined", "cannot read", "is not a function", "typeerror"))
            for e in console_errors
        )

        if not has_null_error and not component_name:
            return candidates

        # Extract property names from "Cannot read property 'X' of undefined"
        property_names: list[str] = []
        for error in console_errors:
            matches = re.findall(
                r"(?:Cannot read propert(?:y|ies) of|is not a function).*?['\"](\w+)['\"]",
                str(error),
            )
            property_names.extend(matches)

        # Search for usages of these properties without null checks
        for prop in property_names:
            pattern = rf"\.{re.escape(prop)}\b"
            for glob_pattern in CODE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    # Higher confidence if no optional chaining
                    has_guard = "?." in hit["line_content"] or \
                                "&&" in hit["line_content"] or \
                                "if (" in hit["line_content"]
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.75 if not has_guard else 0.45,
                            strategy="null_check_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_state_management(
        self,
        component_name: str,
        element_selector: str,
    ) -> list[_Candidate]:
        """Strategy 3: Search for state management patterns."""
        candidates: list[_Candidate] = []

        state_patterns = [
            r"useState\s*\(",
            r"useReducer\s*\(",
            r"useContext\s*\(",
            r"useSelector\s*\(",
            r"useStore\s*\(",
            r"createSlice\s*\(",
            r"createStore\s*\(",
        ]

        # If we have a component name, scope the search
        search_glob = f"**/*{component_name}*" if component_name else None

        for pattern in state_patterns:
            globs = [search_glob] if search_glob else CODE_GLOBS
            for glob_pattern in globs:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.60,
                            strategy="state_management_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_event_handlers(
        self,
        element_selector: str,
        component_name: str,
    ) -> list[_Candidate]:
        """Strategy 4: Search for event handler definitions."""
        candidates: list[_Candidate] = []

        handler_patterns = [
            r"on(Click|Change|Submit|Input|KeyDown|KeyUp|Focus|Blur)\s*=\s*\{",
            r"addEventListener\s*\(\s*['\"]",
            r"handle\w+\s*=\s*(async\s+)?\(",
        ]

        # Scope to component if known
        search_glob = f"**/*{component_name}*" if component_name else None

        for pattern in handler_patterns:
            globs = [search_glob] if search_glob else CODE_GLOBS
            for glob_pattern in globs:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.55,
                            strategy="event_handler_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_conditional_logic(
        self,
        issue_text: str,
        component_name: str,
    ) -> list[_Candidate]:
        """Strategy 5: Search for conditional logic that might cause bugs."""
        candidates: list[_Candidate] = []

        # Extract keywords from issue text for targeted search
        keywords = re.findall(r"\b[a-zA-Z]{4,}\b", issue_text)
        # Filter to unique, meaningful words
        stop_words = {"that", "this", "with", "from", "have", "been", "does", "should", "would", "could"}
        keywords = list(set(kw.lower() for kw in keywords if kw.lower() not in stop_words))[:5]

        # Search for conditional logic involving these keywords
        for keyword in keywords:
            pattern = rf"(if|switch|ternary|\?)\s*.*{re.escape(keyword)}"
            search_glob = f"**/*{component_name}*" if component_name else None
            globs = [search_glob] if search_glob else CODE_GLOBS

            for glob_pattern in globs:
                hits = self.grep(pattern, glob=glob_pattern, max_results=5)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.40,
                            strategy="conditional_logic_search",
                            match=hit["match"],
                        )
                    )

        return candidates
