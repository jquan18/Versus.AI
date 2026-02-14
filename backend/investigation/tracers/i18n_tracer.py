"""I18n specialist tracer — locates internationalization issues in source."""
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
I18N_CODE_GLOBS = [
    "**/*.ts",
    "**/*.tsx",
]

I18N_JSON_GLOBS = [
    "**/*.json",
]

I18N_LOCALE_GLOBS = [
    "**/locales/**",
    "**/translations/**",
    "**/i18n/**",
    "**/lang/**",
    "**/messages/**",
]

ALL_I18N_GLOBS = I18N_CODE_GLOBS + I18N_JSON_GLOBS + I18N_LOCALE_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for an i18n issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# I18nTracer
# ---------------------------------------------------------------------------
class I18nTracer(BaseTracer):
    """Finds i18n-related source issues such as missing translation keys,
    hardcoded strings, RTL problems, or formatting issues.

    Strategies (executed in order):
    1. Translation key usage — t()/i18n.t()/formatMessage/useTranslation calls
    2. Missing locale keys — keys used in code but absent from locale JSON
    3. Hardcoded user-facing strings — string literals in JSX that bypass i18n
    4. RTL / direction issues — missing dir attributes, logical property usage
    5. Number / date formatting — Intl.NumberFormat, date-fns, moment locale usage
    """

    name: str = "i18n_tracer"
    description: str = "Locates i18n and localisation issues in source"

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

        # Extract hints from evidence
        dom_text: str = cdp_evidence.get("element_text", "")
        console_errors: list[str] = cdp_evidence.get("console_errors", [])
        network_errors: list[dict] = cdp_evidence.get("network_errors", [])

        # Strategy 1 — translation key usage
        candidates.extend(self._search_translation_usage())

        # Strategy 2 — missing locale keys
        candidates.extend(self._search_missing_keys(console_errors))

        # Strategy 3 — hardcoded strings in JSX
        candidates.extend(self._search_hardcoded_strings())

        # Strategy 4 — RTL / direction issues
        candidates.extend(self._search_rtl_issues())

        # Strategy 5 — number / date formatting
        candidates.extend(self._search_formatting_issues())

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No i18n source locations found for the reported issue.",
            )

        # Pick the best candidate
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

    def _search_translation_usage(self) -> list[_Candidate]:
        """Strategy 1: Find t() / i18n.t() / formatMessage / useTranslation calls."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"\bt\(['\"][\w.\-:]+['\"]\)", "t_function"),
            (r"i18n\.t\(['\"][\w.\-:]+['\"]\)", "i18n_t"),
            (r"formatMessage\(\s*\{", "formatMessage"),
            (r"useTranslation\(", "useTranslation_hook"),
            (r"useIntl\(", "useIntl_hook"),
            (r"<FormattedMessage", "FormattedMessage_component"),
            (r"<Trans[\s>]", "Trans_component"),
        ]

        for pattern, label in patterns:
            for glob_pattern in I18N_CODE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=20)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.70,
                            strategy=f"translation_usage_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_missing_keys(self, console_errors: list[str]) -> list[_Candidate]:
        """Strategy 2: Look for missing translation key warnings in console errors,
        then locate the key usage in source and check locale files."""
        candidates: list[_Candidate] = []

        # Common i18n library warning patterns
        missing_key_patterns = [
            r"missing\s+(?:translation|key|message).*?['\"]([^'\"]+)['\"]",
            r"i18n.*?key\s+['\"]([^'\"]+)['\"].*?not\s+found",
            r"No\s+translation\s+found.*?['\"]([^'\"]+)['\"]",
        ]

        missing_keys: list[str] = []
        for error_msg in console_errors:
            for pattern in missing_key_patterns:
                m = re.search(pattern, error_msg, re.IGNORECASE)
                if m:
                    missing_keys.append(m.group(1))

        # Search for each missing key in locale files
        for key in missing_keys[:5]:
            escaped = re.escape(key)
            for glob_pattern in I18N_LOCALE_GLOBS + I18N_JSON_GLOBS:
                hits = self.grep(escaped, glob=glob_pattern, max_results=10)
                if not hits:
                    # Key is truly missing; find where it's used in code
                    code_hits = self.grep(
                        escaped, glob="**/*.tsx", max_results=5
                    )
                    for hit in code_hits:
                        candidates.append(
                            _Candidate(
                                file=hit["file"],
                                line_number=hit["line_number"],
                                line_content=hit["line_content"],
                                confidence=0.90,
                                strategy="missing_translation_key",
                                match=hit["match"],
                            )
                        )

        return candidates

    def _search_hardcoded_strings(self) -> list[_Candidate]:
        """Strategy 3: Find hardcoded user-facing strings in JSX that bypass i18n."""
        candidates: list[_Candidate] = []

        # Detect string literals inside JSX tags (common anti-pattern for i18n)
        # e.g. <button>Click here</button> instead of <button>{t('click_here')}</button>
        pattern = r">\s*[A-Z][a-z]+(?:\s+[a-z]+){2,}\s*</"
        for glob_pattern in I18N_CODE_GLOBS:
            hits = self.grep(pattern, glob=glob_pattern, max_results=15)
            for hit in hits:
                # Ignore test files and storybook
                if any(skip in hit["file"] for skip in [".test.", ".spec.", ".stories.", "__test__"]):
                    continue
                candidates.append(
                    _Candidate(
                        file=hit["file"],
                        line_number=hit["line_number"],
                        line_content=hit["line_content"],
                        confidence=0.45,
                        strategy="hardcoded_string",
                        match=hit["match"],
                    )
                )

        return candidates

    def _search_rtl_issues(self) -> list[_Candidate]:
        """Strategy 4: Search for RTL/direction-related issues."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"dir=['\"](?:ltr|rtl)['\"]", 0.55, "dir_attribute"),
            (r"direction\s*:\s*(?:ltr|rtl)", 0.55, "direction_css"),
            (r"(?:margin|padding)-(?:left|right)\s*:", 0.35, "physical_property"),
            (r"(?:text-align)\s*:\s*(?:left|right)", 0.40, "text_align_physical"),
            (r"\[dir=['\"]rtl['\"]\]", 0.60, "rtl_selector"),
        ]

        globs = I18N_CODE_GLOBS + ["**/*.css", "**/*.scss"]

        for pattern, conf, label in patterns:
            for glob_pattern in globs:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"rtl_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_formatting_issues(self) -> list[_Candidate]:
        """Strategy 5: Search for number/date formatting that may not be locale-aware."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"Intl\.NumberFormat", 0.50, "intl_number"),
            (r"Intl\.DateTimeFormat", 0.50, "intl_date"),
            (r"\.toLocaleDateString\(", 0.45, "toLocaleDateString"),
            (r"\.toLocaleString\(", 0.45, "toLocaleString"),
            (r"\.toFixed\(\d+\)", 0.35, "toFixed"),
            (r"(?:moment|dayjs|date-fns)\b", 0.40, "date_lib"),
            (r"new\s+Date\(.*?\)\.toISOString", 0.30, "iso_date_display"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in I18N_CODE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"formatting_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates
