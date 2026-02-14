"""Marketing specialist tracer — locates marketing/campaign logic issues."""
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

CODE_GLOBS = [
    "**/*.ts",
    "**/*.tsx",
    "**/*.js",
    "**/*.jsx",
]

CONFIG_GLOBS = [
    "**/*.json",
    "**/config/**",
    "**/constants/**",
    "**/data/**",
]

ALL_GLOBS = CODE_GLOBS + CONFIG_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a marketing/campaign issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# MarketingTracer
# ---------------------------------------------------------------------------
class MarketingTracer(BaseTracer):
    """Finds marketing and campaign logic issues in source code.

    Strategies (executed in order, highest confidence first):
    1. Date/calendar logic (new Date, getMonth, dayjs, moment)
    2. Festival/holiday configuration
    3. Locale-based content and i18n
    4. Seasonal themes and conditional banners
    5. A/B testing and feature flag configuration
    """

    name: str = "marketing_tracer"
    description: str = "Locates marketing and campaign logic issues in source"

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

        element_text: str = cdp_evidence.get("element_text", "")
        element_selector: str = cdp_evidence.get("element_selector", "")
        component_name: str = cdp_evidence.get("component_name", "")
        console_errors: list[str] = cdp_evidence.get("console_errors", [])

        # Strategy 1 — date/calendar logic
        candidates.extend(self._search_date_logic(issue_text, component_name))

        # Strategy 2 — festival/holiday configuration
        candidates.extend(self._search_holiday_config(issue_text, element_text))

        # Strategy 3 — locale-based content and i18n
        candidates.extend(self._search_locale_content(issue_text, element_text))

        # Strategy 4 — seasonal themes and conditional banners
        candidates.extend(self._search_seasonal_themes(component_name, element_text))

        # Strategy 5 — A/B testing and feature flags
        candidates.extend(self._search_feature_flags(component_name))

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No marketing/campaign source locations found for the reported issue.",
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

    def _search_date_logic(
        self,
        issue_text: str,
        component_name: str,
    ) -> list[_Candidate]:
        """Strategy 1: Search for date/calendar logic."""
        candidates: list[_Candidate] = []

        date_patterns = [
            r"new\s+Date\s*\(",
            r"\.(getMonth|getDate|getFullYear|getDay)\s*\(",
            r"(dayjs|moment|luxon|date-fns)\s*[\(\.]",
            r"(startDate|endDate|expiryDate|validUntil|activeFrom)",
            r"(isExpired|isActive|isValid)\s*[\(=]",
            r"Date\.(now|parse)\s*\(",
        ]

        # Scope to component if known
        search_glob = f"**/*{component_name}*" if component_name else None

        for pattern in date_patterns:
            globs = [search_glob] if search_glob else CODE_GLOBS
            for glob_pattern in globs:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.80,
                            strategy="date_logic_search",
                            match=hit["match"],
                        )
                    )

        # Search for date comparison logic
        comparison_pattern = r"(>|<|>=|<=|===?)\s*new\s+Date"
        for glob_pattern in CODE_GLOBS:
            hits = self.grep(comparison_pattern, glob=glob_pattern, max_results=10)
            for hit in hits:
                candidates.append(
                    _Candidate(
                        file=hit["file"],
                        line_number=hit["line_number"],
                        line_content=hit["line_content"],
                        confidence=0.75,
                        strategy="date_comparison_search",
                        match=hit["match"],
                    )
                )

        return candidates

    def _search_holiday_config(
        self,
        issue_text: str,
        element_text: str,
    ) -> list[_Candidate]:
        """Strategy 2: Search for festival/holiday configuration."""
        candidates: list[_Candidate] = []

        holiday_patterns = [
            r"(holiday|festival|christmas|halloween|easter|diwali|lunar|newyear)",
            r"(black.?friday|cyber.?monday|prime.?day|singles.?day)",
            r"(promotion|campaign|sale|discount|coupon|promo)",
            r"(seasonal|season|winter|summer|spring|autumn|fall)",
        ]

        for pattern in holiday_patterns:
            for glob_pattern in ALL_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.70,
                            strategy="holiday_config_search",
                            match=hit["match"],
                        )
                    )

        # Search for specific text from the element
        if element_text:
            search_text = element_text.strip()[:40]
            if search_text:
                pattern = re.escape(search_text)
                for glob_pattern in ALL_GLOBS:
                    hits = self.grep(pattern, glob=glob_pattern, max_results=5)
                    for hit in hits:
                        candidates.append(
                            _Candidate(
                                file=hit["file"],
                                line_number=hit["line_number"],
                                line_content=hit["line_content"],
                                confidence=0.75,
                                strategy="element_text_config_search",
                                match=hit["match"],
                            )
                        )

        return candidates

    def _search_locale_content(
        self,
        issue_text: str,
        element_text: str,
    ) -> list[_Candidate]:
        """Strategy 3: Search for locale-based content and i18n."""
        candidates: list[_Candidate] = []

        locale_patterns = [
            r"(locale|i18n|intl|t\(|useTranslation)",
            r"(getLocale|setLocale|currentLocale)",
            r"(en-US|en-GB|zh-CN|ja-JP|ko-KR|fr-FR|de-DE)",
            r"(navigator\.language|Accept-Language)",
            r"(messages|translations|locales)\s*[\[\/\.]",
        ]

        for pattern in locale_patterns:
            for glob_pattern in CODE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.65,
                            strategy="locale_content_search",
                            match=hit["match"],
                        )
                    )

        # Search for locale JSON files
        locale_file_patterns = [
            r"\"[a-z]{2,3}\":\s*\{",
        ]
        for pattern in locale_file_patterns:
            for glob_pattern in CONFIG_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.55,
                            strategy="locale_file_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_seasonal_themes(
        self,
        component_name: str,
        element_text: str,
    ) -> list[_Candidate]:
        """Strategy 4: Search for seasonal themes and conditional banners."""
        candidates: list[_Candidate] = []

        theme_patterns = [
            r"(banner|hero|popup|modal|toast|notification)\s*[\(\{=]",
            r"(theme|darkMode|lightMode|colorScheme)\s*[=:]",
            r"(showBanner|hideBanner|isVisible|shouldShow)",
            r"(countdown|timer|expires|endTime)",
        ]

        search_glob = f"**/*{component_name}*" if component_name else None

        for pattern in theme_patterns:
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
                            strategy="seasonal_theme_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_feature_flags(self, component_name: str) -> list[_Candidate]:
        """Strategy 5: Search for A/B testing and feature flag configuration."""
        candidates: list[_Candidate] = []

        flag_patterns = [
            r"(featureFlag|feature_flag|isEnabled|isFeatureEnabled)",
            r"(experiment|variant|abTest|ab_test)",
            r"(launchdarkly|split\.io|optimizely|growthbook)",
            r"(useFeature|getFeatureValue|toggleFeature)",
        ]

        for pattern in flag_patterns:
            for glob_pattern in CODE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.55,
                            strategy="feature_flag_search",
                            match=hit["match"],
                        )
                    )

        return candidates
