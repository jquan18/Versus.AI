"""Typography specialist tracer — locates typography and font-related issues."""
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

ALL_TYPOGRAPHY_GLOBS = CSS_GLOBS + COMPONENT_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a typography issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# TypographyTracer
# ---------------------------------------------------------------------------
class TypographyTracer(BaseTracer):
    """Finds typography and font-related issues in source.

    Strategies (executed in order):
    1. Font declarations — font-family, @font-face, font-weight
    2. Font loading — FontFace API, font-display, preload fonts
    3. Text rendering — text-rendering, -webkit-font-smoothing, font-feature-settings
    4. Line height and spacing — line-height, letter-spacing, word-spacing, text-indent
    5. Text overflow and truncation — text-overflow, white-space, word-break, overflow-wrap
    """

    name: str = "typography_tracer"
    description: str = "Locates typography and font-related issues in source"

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

        # Strategy 1 — font declarations
        candidates.extend(self._search_font_declarations())

        # Strategy 2 — font loading
        candidates.extend(self._search_font_loading())

        # Strategy 3 — text rendering
        candidates.extend(self._search_text_rendering())

        # Strategy 4 — line height and spacing
        candidates.extend(self._search_line_height_spacing())

        # Strategy 5 — text overflow and truncation
        candidates.extend(self._search_text_overflow())

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No typography source locations found for the reported issue.",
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

    def _search_font_declarations(self) -> list[_Candidate]:
        """Strategy 1: Find font-family, @font-face, font-weight declarations."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"@font-face\s*\{", 0.90, "font_face_rule"),
            (r"font-family\s*:", 0.85, "font_family"),
            (r"font-weight\s*:", 0.75, "font_weight"),
            (r"font-style\s*:", 0.70, "font_style"),
            (r"font-size\s*:", 0.70, "font_size"),
            (r"font-variant\s*:", 0.65, "font_variant"),
            (r"font\s*:\s*(?!inherit|unset)", 0.70, "font_shorthand"),
            (r"fontFamily\s*:", 0.80, "font_family_js"),
            (r"fontWeight\s*:", 0.70, "font_weight_js"),
            (r"fontSize\s*:", 0.65, "font_size_js"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_TYPOGRAPHY_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=15)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"font_decl_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_font_loading(self) -> list[_Candidate]:
        """Strategy 2: Find font loading mechanisms."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"new\s+FontFace\s*\(", 0.85, "fontface_api"),
            (r"font-display\s*:", 0.80, "font_display"),
            (r"document\.fonts", 0.80, "document_fonts"),
            (r"fonts\.load\s*\(", 0.75, "fonts_load"),
            (r"fonts\.ready", 0.75, "fonts_ready"),
            (r"rel\s*=\s*['\"]preload['\"].*font", 0.75, "preload_font"),
            (r"fontfaceobserver", 0.70, "fontfaceobserver_lib"),
            (r"@import\s+url\(.*fonts", 0.65, "import_fonts"),
            (r"src\s*:\s*url\(.*\.\s*(?:woff2?|ttf|otf|eot)", 0.80, "font_src_url"),
            (r"unicode-range\s*:", 0.60, "unicode_range"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_TYPOGRAPHY_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"font_loading_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_text_rendering(self) -> list[_Candidate]:
        """Strategy 3: Find text rendering and smoothing properties."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"text-rendering\s*:", 0.80, "text_rendering"),
            (r"-webkit-font-smoothing\s*:", 0.80, "webkit_font_smoothing"),
            (r"-moz-osx-font-smoothing\s*:", 0.80, "moz_font_smoothing"),
            (r"font-feature-settings\s*:", 0.75, "font_feature_settings"),
            (r"font-variation-settings\s*:", 0.75, "font_variation_settings"),
            (r"font-optical-sizing\s*:", 0.65, "font_optical_sizing"),
            (r"text-size-adjust\s*:", 0.65, "text_size_adjust"),
            (r"-webkit-text-size-adjust\s*:", 0.65, "webkit_text_size_adjust"),
            (r"font-kerning\s*:", 0.60, "font_kerning"),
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
                            strategy=f"text_render_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_line_height_spacing(self) -> list[_Candidate]:
        """Strategy 4: Find line-height, letter-spacing, word-spacing, text-indent."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"line-height\s*:", 0.80, "line_height"),
            (r"letter-spacing\s*:", 0.75, "letter_spacing"),
            (r"word-spacing\s*:", 0.70, "word_spacing"),
            (r"text-indent\s*:", 0.65, "text_indent"),
            (r"lineHeight\s*:", 0.75, "line_height_js"),
            (r"letterSpacing\s*:", 0.70, "letter_spacing_js"),
            (r"wordSpacing\s*:", 0.65, "word_spacing_js"),
            (r"textIndent\s*:", 0.60, "text_indent_js"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_TYPOGRAPHY_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=15)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"spacing_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_text_overflow(self) -> list[_Candidate]:
        """Strategy 5: Find text overflow, truncation, and wrapping properties."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"text-overflow\s*:\s*ellipsis", 0.85, "text_overflow_ellipsis"),
            (r"text-overflow\s*:", 0.75, "text_overflow"),
            (r"white-space\s*:\s*nowrap", 0.80, "white_space_nowrap"),
            (r"white-space\s*:", 0.65, "white_space"),
            (r"word-break\s*:", 0.70, "word_break"),
            (r"overflow-wrap\s*:", 0.70, "overflow_wrap"),
            (r"word-wrap\s*:", 0.65, "word_wrap"),
            (r"hyphens\s*:", 0.60, "hyphens"),
            (r"-webkit-line-clamp\s*:", 0.80, "line_clamp"),
            (r"line-clamp\s*:", 0.80, "line_clamp_standard"),
            (r"textOverflow\s*:", 0.70, "text_overflow_js"),
            (r"whiteSpace\s*:", 0.60, "white_space_js"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_TYPOGRAPHY_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"text_overflow_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates
