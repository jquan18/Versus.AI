"""CSS specialist tracer — locates CSS source for visual issues."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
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
    "**/*.sass",
    "**/*.less",
    "**/*.module.css",
    "**/*.module.scss",
]

CSS_IN_JS_GLOBS = [
    "**/*.tsx",
    "**/*.jsx",
    "**/*.ts",
    "**/*.js",
]

CONFIG_GLOBS = [
    "**/tailwind.config.*",
    "**/theme.*",
    "**/tokens.*",
    "**/_variables.*",
]

# Merge for convenience
ALL_CSS_GLOBS = CSS_GLOBS + CSS_IN_JS_GLOBS
ALL_SEARCH_GLOBS = CSS_GLOBS + CSS_IN_JS_GLOBS + CONFIG_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a CSS issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# CSSTracer
# ---------------------------------------------------------------------------
class CSSTracer(BaseTracer):
    """Finds the CSS source responsible for a visual issue.

    Strategies (executed in order, highest confidence first):
    1. CDP source-location hints (stylesheet_url + source_line)
    2. CSS class-name search (``.class-name`` in stylesheets)
    3. Selector search (full selector string)
    4. Property:value search (CSS native + camelCase CSS-in-JS)
    5. Design-token search (CSS variables, Tailwind config, theme files)
    """

    name: str = "css_tracer"
    description: str = "Locates CSS source files responsible for styling issues"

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

        matched_rules: list[dict] = cdp_evidence.get("matched_css_rules", [])
        element_classes: list[str] = cdp_evidence.get("element_classes", [])
        element_selector: str = cdp_evidence.get("element_selector", "")
        computed_styles: dict[str, str] = cdp_evidence.get("computed_styles", {})

        # Strategy 1 — CDP source-location hints
        candidates.extend(self._search_cdp_hints(matched_rules))

        # Strategy 2 — search by class name
        candidates.extend(self._search_by_class_names(element_classes))

        # Strategy 3 — search by full selector
        if element_selector:
            candidates.extend(self._search_by_selector(element_selector))

        # Strategy 4 — search by property:value
        candidates.extend(
            self._search_by_property_value(matched_rules, computed_styles)
        )

        # Strategy 5 — design tokens
        candidates.extend(self._search_design_tokens(computed_styles))

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No CSS source locations found for the reported issue.",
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

    def _search_cdp_hints(self, matched_rules: list[dict]) -> list[_Candidate]:
        """Strategy 1: Use stylesheet URL + source line from CDP."""
        candidates: list[_Candidate] = []

        for rule in matched_rules:
            stylesheet_url: str = rule.get("stylesheet_url", "")
            source_line: int | None = rule.get("source_line")

            if not stylesheet_url or source_line is None:
                continue

            # Extract filename from URL (strip query params, take basename)
            filename = stylesheet_url.split("?")[0].split("#")[0]
            # Could be a full URL or just a filename
            filename = filename.rsplit("/", 1)[-1] if "/" in filename else filename

            # Search for files matching the name
            hits = self.grep(
                re.escape(rule.get("property_name", "")),
                glob=f"**/{filename}",
                max_results=20,
            )

            # Try to find the exact line first
            for hit in hits:
                if hit["line_number"] == source_line:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.95,
                            strategy="cdp_source_location",
                            match=hit["match"],
                        )
                    )
                    break
            else:
                # Fallback: just use the first hit in that file
                for hit in hits:
                    if filename in hit["file"]:
                        candidates.append(
                            _Candidate(
                                file=hit["file"],
                                line_number=hit["line_number"],
                                line_content=hit["line_content"],
                                confidence=0.80,
                                strategy="cdp_source_location_fuzzy",
                                match=hit["match"],
                            )
                        )
                        break

        return candidates

    def _search_by_class_names(self, class_names: list[str]) -> list[_Candidate]:
        """Strategy 2: Search for ``.class-name`` definitions in CSS files."""
        candidates: list[_Candidate] = []

        for class_name in class_names:
            # Search in CSS / SCSS / LESS files for the class definition
            escaped = re.escape(f".{class_name}")
            pattern = rf"\.{re.escape(class_name)}\s*[\{{,:]"

            for glob_pattern in CSS_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.75,
                            strategy="class_name_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_by_selector(self, selector: str) -> list[_Candidate]:
        """Strategy 3: Search by the full element selector."""
        candidates: list[_Candidate] = []

        # Escape for regex but keep the selector recognizable
        pattern = re.escape(selector)

        for glob_pattern in CSS_GLOBS:
            hits = self.grep(pattern, glob=glob_pattern, max_results=10)
            for hit in hits:
                candidates.append(
                    _Candidate(
                        file=hit["file"],
                        line_number=hit["line_number"],
                        line_content=hit["line_content"],
                        confidence=0.60,
                        strategy="selector_search",
                        match=hit["match"],
                    )
                )

        return candidates

    def _search_by_property_value(
        self,
        matched_rules: list[dict],
        computed_styles: dict[str, str],
    ) -> list[_Candidate]:
        """Strategy 4: Search by property:value pairs in CSS and CSS-in-JS."""
        candidates: list[_Candidate] = []

        # Collect property:value pairs to search
        pairs: list[tuple[str, str]] = []

        for rule in matched_rules:
            prop = rule.get("property_name", "")
            val = rule.get("property_value", "")
            if prop and val:
                pairs.append((prop, val))

        # Also use computed styles if no matched rules
        if not pairs and computed_styles:
            for prop, val in computed_styles.items():
                pairs.append((prop, val))

        for prop, val in pairs:
            # CSS native: ``property: value``
            css_pattern = rf"{re.escape(prop)}\s*:\s*{re.escape(val)}"
            for glob_pattern in CSS_GLOBS:
                hits = self.grep(css_pattern, glob=glob_pattern, max_results=5)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.55,
                            strategy="property_value_search",
                            match=hit["match"],
                        )
                    )

            # CSS-in-JS camelCase: e.g. ``fontSize: '12px'``
            camel = self._to_camel_case(prop)
            if camel != prop:
                js_pattern = rf"{re.escape(camel)}\s*:\s*['\"]?{re.escape(val)}"
                for glob_pattern in CSS_IN_JS_GLOBS:
                    hits = self.grep(js_pattern, glob=glob_pattern, max_results=5)
                    for hit in hits:
                        candidates.append(
                            _Candidate(
                                file=hit["file"],
                                line_number=hit["line_number"],
                                line_content=hit["line_content"],
                                confidence=0.50,
                                strategy="css_in_js_search",
                                match=hit["match"],
                            )
                        )

        return candidates

    def _search_design_tokens(
        self,
        computed_styles: dict[str, str],
    ) -> list[_Candidate]:
        """Strategy 5: Search design tokens / CSS variables / Tailwind config."""
        candidates: list[_Candidate] = []

        for val in computed_styles.values():
            if not val:
                continue

            # Search for the literal value in config/token files
            pattern = re.escape(val)
            for glob_pattern in CONFIG_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=5)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.35,
                            strategy="design_token_search",
                            match=hit["match"],
                        )
                    )

            # Search for CSS custom properties containing this value
            var_pattern = rf"--[\w-]+\s*:\s*{re.escape(val)}"
            for glob_pattern in CSS_GLOBS:
                hits = self.grep(var_pattern, glob=glob_pattern, max_results=5)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.40,
                            strategy="css_variable_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    # ------------------------------------------------------------------
    # Utilities
    # ------------------------------------------------------------------

    @staticmethod
    def _to_camel_case(css_property: str) -> str:
        """Convert a CSS property name to camelCase.

        ``font-size`` -> ``fontSize``
        """
        parts = css_property.split("-")
        return parts[0] + "".join(word.capitalize() for word in parts[1:])
