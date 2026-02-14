"""Form validation specialist tracer — locates form and validation issues."""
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

TS_GLOBS = [
    "**/*.ts",
]

CSS_GLOBS = [
    "**/*.css",
]

ALL_FORM_GLOBS = COMPONENT_GLOBS + TS_GLOBS + CSS_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a form validation issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# FormValidationTracer
# ---------------------------------------------------------------------------
class FormValidationTracer(BaseTracer):
    """Finds form validation issues in source code.

    Strategies (executed in order):
    1. HTML5 validation — required, pattern, minlength, maxlength, type attrs
    2. Validation libraries — react-hook-form, formik, yup, zod schemas
    3. Custom validation logic — manual validation functions and handlers
    4. Error display — error message elements, field error state
    5. Validation timing — onBlur, onChange, onSubmit validation triggers
    """

    name: str = "form_validation_tracer"
    description: str = "Locates form validation issues in source"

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

        # Strategy 1 — HTML5 validation attributes
        candidates.extend(self._search_html5_validation())

        # Strategy 2 — validation libraries
        candidates.extend(self._search_validation_libs())

        # Strategy 3 — custom validation logic
        candidates.extend(self._search_custom_validation())

        # Strategy 4 — error display elements
        candidates.extend(self._search_error_display())

        # Strategy 5 — validation timing
        candidates.extend(self._search_validation_timing())

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No form validation source locations found for the reported issue.",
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

    def _search_html5_validation(self) -> list[_Candidate]:
        """Strategy 1: Find HTML5 validation attributes on form elements."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"\brequired\b", 0.60, "required_attr"),
            (r"pattern\s*=\s*['\"]", 0.70, "pattern_attr"),
            (r"minlength\s*=", 0.55, "minlength_attr"),
            (r"maxlength\s*=", 0.55, "maxlength_attr"),
            (r"min\s*=\s*['\"\{]", 0.50, "min_attr"),
            (r"max\s*=\s*['\"\{]", 0.50, "max_attr"),
            (r"type\s*=\s*['\"]email['\"]", 0.60, "type_email"),
            (r"type\s*=\s*['\"]url['\"]", 0.55, "type_url"),
            (r"type\s*=\s*['\"]tel['\"]", 0.55, "type_tel"),
            (r"type\s*=\s*['\"]number['\"]", 0.55, "type_number"),
            (r"<form[\s>]", 0.50, "form_element"),
            (r"noValidate", 0.65, "noValidate"),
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
                            strategy=f"html5_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_validation_libs(self) -> list[_Candidate]:
        """Strategy 2: Find usage of validation libraries (react-hook-form, formik, yup, zod)."""
        candidates: list[_Candidate] = []

        patterns = [
            # react-hook-form
            (r"useForm\(", 0.80, "useForm"),
            (r"from\s+['\"]react-hook-form['\"]", 0.80, "rhf_import"),
            (r"register\s*\(\s*['\"]", 0.70, "rhf_register"),
            (r"handleSubmit\s*\(", 0.70, "rhf_handleSubmit"),
            (r"formState\s*[.:]", 0.65, "rhf_formState"),
            (r"Controller\s", 0.65, "rhf_Controller"),
            # Formik
            (r"from\s+['\"]formik['\"]", 0.80, "formik_import"),
            (r"useFormik\(", 0.80, "useFormik"),
            (r"<Formik[\s>]", 0.75, "Formik_component"),
            (r"<Field[\s>]", 0.60, "Field_component"),
            (r"<ErrorMessage[\s>]", 0.70, "ErrorMessage_component"),
            (r"validationSchema\s*[:=]", 0.75, "validationSchema"),
            # Yup
            (r"from\s+['\"]yup['\"]", 0.75, "yup_import"),
            (r"yup\.(?:object|string|number|boolean|array|mixed)\(", 0.75, "yup_schema"),
            (r"\.required\(\s*['\"]", 0.65, "yup_required"),
            # Zod
            (r"from\s+['\"]zod['\"]", 0.75, "zod_import"),
            (r"z\.(?:object|string|number|boolean|array|enum)\(", 0.75, "zod_schema"),
            (r"\.parse\(", 0.55, "zod_parse"),
            (r"\.safeParse\(", 0.60, "zod_safeParse"),
            (r"zodResolver\(", 0.75, "zodResolver"),
        ]

        search_globs = COMPONENT_GLOBS + TS_GLOBS

        for pattern, conf, label in patterns:
            for glob_pattern in search_globs:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"lib_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_custom_validation(self) -> list[_Candidate]:
        """Strategy 3: Find custom validation functions and handlers."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"(?:validate|validation)\w*\s*[:=]\s*(?:\(|function)", 0.70, "validate_fn"),
            (r"(?:is|has)Valid\w*\s*[:=]\s*(?:\(|function)", 0.65, "isValid_fn"),
            (r"setError\s*\(", 0.70, "setError_call"),
            (r"clearErrors?\s*\(", 0.60, "clearErrors_call"),
            (r"\.test\(\s*['\"]", 0.55, "regex_test"),
            (r"checkValidity\(\)", 0.65, "checkValidity"),
            (r"reportValidity\(\)", 0.65, "reportValidity"),
            (r"setCustomValidity\(", 0.70, "setCustomValidity"),
        ]

        search_globs = COMPONENT_GLOBS + TS_GLOBS

        for pattern, conf, label in patterns:
            for glob_pattern in search_globs:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"custom_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_error_display(self) -> list[_Candidate]:
        """Strategy 4: Find form error display elements and styling."""
        candidates: list[_Candidate] = []

        patterns_jsx = [
            (r"error(?:Message|Text|Label|Msg)\b", 0.70, "error_element"),
            (r"(?:field|input|form)-?error", 0.65, "field_error_class"),
            (r"errors?\[", 0.60, "errors_access"),
            (r"errors?\.\w+\s*&&", 0.65, "error_conditional"),
            (r"helperText\s*=", 0.55, "helperText_prop"),
            (r"aria-invalid\s*=", 0.60, "aria_invalid"),
            (r"aria-errormessage\s*=", 0.65, "aria_errormessage"),
            (r"aria-describedby\s*=", 0.50, "aria_describedby"),
        ]

        for pattern, conf, label in patterns_jsx:
            for glob_pattern in COMPONENT_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"error_display_{label}",
                            match=hit["match"],
                        )
                    )

        # CSS error styling
        css_patterns = [
            (r":invalid\b", 0.55, "pseudo_invalid"),
            (r"\.error\b", 0.45, "error_class_css"),
            (r"border-color\s*:.*red", 0.40, "error_border"),
        ]

        for pattern, conf, label in css_patterns:
            for glob_pattern in CSS_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"error_css_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_validation_timing(self) -> list[_Candidate]:
        """Strategy 5: Find validation timing configuration (onBlur, onChange, onSubmit)."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"mode\s*:\s*['\"](?:onBlur|onChange|onSubmit|onTouched|all)['\"]", 0.75, "rhf_mode"),
            (r"validateOnBlur\b", 0.65, "validateOnBlur"),
            (r"validateOnChange\b", 0.65, "validateOnChange"),
            (r"validateOnMount\b", 0.60, "validateOnMount"),
            (r"onBlur\s*=\s*\{.*valid", 0.60, "onBlur_validate"),
            (r"onChange\s*=\s*\{.*valid", 0.55, "onChange_validate"),
            (r"onSubmit\s*=", 0.65, "onSubmit_handler"),
            (r"reValidateMode\s*:", 0.65, "reValidateMode"),
        ]

        search_globs = COMPONENT_GLOBS + TS_GLOBS

        for pattern, conf, label in patterns:
            for glob_pattern in search_globs:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"timing_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates
