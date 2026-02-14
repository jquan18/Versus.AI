"""Dark mode specialist tracer — locates dark mode and theme switching issues."""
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

ALL_THEME_GLOBS = CSS_GLOBS + COMPONENT_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a dark mode / theme issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# DarkModeTracer
# ---------------------------------------------------------------------------
class DarkModeTracer(BaseTracer):
    """Finds dark mode and theme switching issues in source.

    Strategies (executed in order):
    1. CSS media query — prefers-color-scheme
    2. Theme context/providers — ThemeProvider, ThemeContext, useTheme
    3. CSS custom properties for theming — --color-*, --bg-*, data-theme
    4. Class-based toggling — .dark, .light, classList.toggle
    5. Color scheme meta tag and system preferences
    """

    name: str = "dark_mode_tracer"
    description: str = "Locates dark mode and theme switching issues in source"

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

        # Strategy 1 — CSS media query for color scheme
        candidates.extend(self._search_color_scheme_media())

        # Strategy 2 — theme context and providers
        candidates.extend(self._search_theme_providers())

        # Strategy 3 — CSS custom properties for theming
        candidates.extend(self._search_css_theme_variables())

        # Strategy 4 — class-based toggling
        candidates.extend(self._search_class_toggling())

        # Strategy 5 — color scheme meta and system preferences
        candidates.extend(self._search_color_scheme_meta())

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No dark mode source locations found for the reported issue.",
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

    def _search_color_scheme_media(self) -> list[_Candidate]:
        """Strategy 1: Find prefers-color-scheme media queries."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"prefers-color-scheme\s*:\s*dark", 0.90, "prefers_dark"),
            (r"prefers-color-scheme\s*:\s*light", 0.85, "prefers_light"),
            (r"prefers-color-scheme", 0.80, "prefers_color_scheme"),
            (r"@media\s*\(.*color-scheme", 0.85, "media_color_scheme"),
            (r"matchMedia.*prefers-color-scheme", 0.85, "matchmedia_color_scheme"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_THEME_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"media_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_theme_providers(self) -> list[_Candidate]:
        """Strategy 2: Find theme context providers and hooks."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"ThemeProvider", 0.85, "theme_provider"),
            (r"ThemeContext", 0.85, "theme_context"),
            (r"useTheme\s*\(", 0.85, "use_theme_hook"),
            (r"useColorMode\s*\(", 0.85, "use_color_mode"),
            (r"useDarkMode\s*\(", 0.90, "use_dark_mode"),
            (r"createTheme\s*\(", 0.80, "create_theme"),
            (r"ThemeToggle|themeToggle", 0.80, "theme_toggle"),
            (r"DarkModeToggle|darkModeToggle", 0.85, "dark_mode_toggle"),
            (r"ColorModeProvider", 0.80, "color_mode_provider"),
            (r"next-themes", 0.85, "next_themes"),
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
                            strategy=f"theme_provider_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_css_theme_variables(self) -> list[_Candidate]:
        """Strategy 3: Find CSS custom properties used for theming."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"--color-[\w-]+\s*:", 0.80, "color_var"),
            (r"--bg-[\w-]+\s*:", 0.80, "bg_var"),
            (r"--theme-[\w-]+\s*:", 0.80, "theme_var"),
            (r"--foreground[\w-]*\s*:", 0.75, "foreground_var"),
            (r"--background[\w-]*\s*:", 0.75, "background_var"),
            (r"--primary[\w-]*\s*:", 0.70, "primary_var"),
            (r"--secondary[\w-]*\s*:", 0.65, "secondary_var"),
            (r"\[data-theme\s*=", 0.85, "data_theme_selector"),
            (r"data-theme\s*=", 0.80, "data_theme_attr"),
            (r"\[data-mode\s*=", 0.80, "data_mode_selector"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_THEME_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"css_theme_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_class_toggling(self) -> list[_Candidate]:
        """Strategy 4: Find class-based dark/light mode toggling."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"\.dark\s*\{", 0.80, "dark_class_css"),
            (r"\.light\s*\{", 0.75, "light_class_css"),
            (r"classList\.toggle\s*\(\s*['\"]dark['\"]", 0.85, "toggle_dark_class"),
            (r"classList\.add\s*\(\s*['\"]dark['\"]", 0.80, "add_dark_class"),
            (r"classList\.remove\s*\(\s*['\"]dark['\"]", 0.80, "remove_dark_class"),
            (r"\.dark\s+", 0.65, "dark_descendant"),
            (r":root\.dark", 0.80, "root_dark"),
            (r"html\.dark", 0.80, "html_dark"),
            (r"dark:\w+", 0.75, "tailwind_dark_prefix"),
            (r"className.*dark", 0.60, "classname_dark"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_THEME_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"class_toggle_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_color_scheme_meta(self) -> list[_Candidate]:
        """Strategy 5: Find color-scheme meta tags and system preference checks."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"color-scheme\s*:\s*(?:dark|light)", 0.80, "css_color_scheme"),
            (r"meta.*color-scheme", 0.80, "meta_color_scheme"),
            (r"name\s*=\s*['\"]color-scheme['\"]", 0.80, "meta_name_color_scheme"),
            (r"name\s*=\s*['\"]theme-color['\"]", 0.75, "meta_theme_color"),
            (r"localStorage.*theme", 0.75, "localstorage_theme"),
            (r"localStorage.*dark", 0.75, "localstorage_dark"),
            (r"localStorage.*mode", 0.65, "localstorage_mode"),
            (r"systemTheme|systemDark|systemPreference", 0.70, "system_preference"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_THEME_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"color_scheme_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates
