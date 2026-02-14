"""Content specialist tracer — locates content-related issues (text, copy, placeholders, empty states)."""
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
]

JS_GLOBS = [
    "**/*.ts",
    "**/*.js",
]

ALL_CONTENT_GLOBS = COMPONENT_GLOBS + JS_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a content issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# ContentTracer
# ---------------------------------------------------------------------------
class ContentTracer(BaseTracer):
    """Finds content-related issues (text, copy, placeholders, empty states).

    Strategies (executed in order):
    1. Static text/copy — hardcoded strings in components, placeholder text
    2. Empty state components — EmptyState, NoData, no results found
    3. Error message content — error messages, validation messages
    4. Loading state content — loading text, skeleton, placeholder
    5. Dynamic content — dangerouslySetInnerHTML, v-html, innerHTML
    """

    name: str = "content_tracer"
    description: str = "Locates content-related issues (text, copy, placeholders, empty states)"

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

        # Strategy 1 — static text / copy
        candidates.extend(self._search_static_text())

        # Strategy 2 — empty state components
        candidates.extend(self._search_empty_states())

        # Strategy 3 — error message content
        candidates.extend(self._search_error_messages())

        # Strategy 4 — loading state content
        candidates.extend(self._search_loading_states())

        # Strategy 5 — dynamic content injection
        candidates.extend(self._search_dynamic_content())

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No content source locations found for the reported issue.",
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

    def _search_static_text(self) -> list[_Candidate]:
        """Strategy 1: Find hardcoded text strings and placeholder copy."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"placeholder\s*=\s*['\"]", 0.80, "placeholder_attr"),
            (r"placeholder\s*:\s*['\"]", 0.75, "placeholder_prop"),
            (r"title\s*=\s*['\"][^'\"]+['\"]", 0.60, "title_attr"),
            (r"alt\s*=\s*['\"][^'\"]+['\"]", 0.65, "alt_text"),
            (r"aria-label\s*=\s*['\"]", 0.65, "aria_label"),
            (r"lorem\s+ipsum", 0.90, "lorem_ipsum"),
            (r"TODO.*text|FIXME.*text|HACK.*text", 0.85, "todo_text"),
            (r"label\s*=\s*['\"][^'\"]+['\"]", 0.60, "label_attr"),
            (r"helperText\s*=\s*['\"]", 0.65, "helper_text"),
            (r"description\s*=\s*['\"]", 0.55, "description_attr"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in COMPONENT_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=15)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"static_text_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_empty_states(self) -> list[_Candidate]:
        """Strategy 2: Find empty state and no-data components."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"EmptyState|empty-state|emptyState", 0.85, "empty_state_component"),
            (r"NoData|no-data|noData", 0.85, "no_data_component"),
            (r"NoResults|no-results|noResults", 0.85, "no_results_component"),
            (r"['\"]no\s+results?\s+found['\"]", 0.80, "no_results_text"),
            (r"['\"]no\s+data['\"]", 0.80, "no_data_text"),
            (r"['\"]nothing\s+(?:here|found|to\s+show)['\"]", 0.80, "nothing_found_text"),
            (r"['\"]empty['\"]", 0.50, "empty_string"),
            (r"ZeroState|zero-state", 0.80, "zero_state"),
            (r"Placeholder|placeholder.*component", 0.60, "placeholder_component"),
            (r"BlankSlate|blank-slate|blankSlate", 0.80, "blank_slate"),
            (r"\.length\s*===?\s*0", 0.55, "length_zero_check"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_CONTENT_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"empty_state_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_error_messages(self) -> list[_Candidate]:
        """Strategy 3: Find error and validation message content."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"errorMessage|error-message|error_message", 0.80, "error_message_var"),
            (r"validationMessage|validation-message", 0.80, "validation_message"),
            (r"ErrorMessage|FormError|FieldError", 0.80, "error_message_component"),
            (r"['\"](?:Something went wrong|An error occurred|Please try again)['\"]", 0.85, "generic_error_text"),
            (r"['\"](?:required|invalid|must be)['\"]", 0.70, "validation_text"),
            (r"errors?\.\w+\s*&&", 0.65, "error_conditional"),
            (r"formErrors|fieldErrors|validationErrors", 0.75, "form_errors"),
            (r"errorText\s*=|errorLabel\s*=", 0.75, "error_text_prop"),
            (r"toast\.error\s*\(|notify\.error\s*\(", 0.80, "toast_error"),
            (r"Alert|alert.*error|error.*alert", 0.60, "alert_error"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_CONTENT_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"error_msg_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_loading_states(self) -> list[_Candidate]:
        """Strategy 4: Find loading state text and placeholder content."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"['\"]Loading\.{0,3}['\"]", 0.80, "loading_text"),
            (r"['\"]Please wait['\"]", 0.80, "please_wait_text"),
            (r"['\"]Fetching['\"]", 0.70, "fetching_text"),
            (r"LoadingState|loading-state", 0.80, "loading_state_component"),
            (r"Skeleton|skeleton", 0.70, "skeleton_component"),
            (r"Shimmer|shimmer", 0.70, "shimmer_component"),
            (r"isLoading\s*\?", 0.75, "is_loading_ternary"),
            (r"loading\s*&&", 0.70, "loading_conditional"),
            (r"loadingText|loading-text", 0.75, "loading_text_prop"),
            (r"fallback\s*=", 0.55, "fallback_prop"),
            (r"Suspense", 0.60, "suspense_boundary"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_CONTENT_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"loading_state_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_dynamic_content(self) -> list[_Candidate]:
        """Strategy 5: Find dynamic content injection (potentially unsafe)."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"dangerouslySetInnerHTML\s*=", 0.90, "dangerously_set_inner_html"),
            (r"v-html\s*=", 0.85, "v_html_directive"),
            (r"\.innerHTML\s*=", 0.85, "inner_html_assign"),
            (r"\.outerHTML\s*=", 0.80, "outer_html_assign"),
            (r"\.insertAdjacentHTML\s*\(", 0.80, "insert_adjacent_html"),
            (r"document\.write\s*\(", 0.75, "document_write"),
            (r"DOMParser", 0.65, "dom_parser"),
            (r"createMarkup|sanitizeHtml|sanitize", 0.70, "sanitize_html"),
            (r"dompurify|DOMPurify", 0.75, "dompurify"),
            (r"html-react-parser|parse\s*\(.*html", 0.70, "html_parser"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_CONTENT_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"dynamic_content_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates
