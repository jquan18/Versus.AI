"""Error boundary specialist tracer — locates error handling issues."""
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
    "**/*.js",
]

ALL_ERROR_GLOBS = COMPONENT_GLOBS + TS_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for an error handling issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# ErrorBoundaryTracer
# ---------------------------------------------------------------------------
class ErrorBoundaryTracer(BaseTracer):
    """Finds error boundary and error handling issues in source code.

    Strategies (executed in order):
    1. React error boundaries — ErrorBoundary, componentDidCatch, getDerivedStateFromError
    2. Global error handlers — window.onerror, unhandledrejection, process.on
    3. Error monitoring — Sentry, Bugsnag, DataDog, LogRocket integrations
    4. Fallback UI — error fallback components, error.tsx/jsx pages
    5. Recovery mechanisms — retry logic, error reset, state recovery
    """

    name: str = "error_boundary_tracer"
    description: str = "Locates error boundary and error handling issues"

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

        # Strategy 1 — React error boundaries
        candidates.extend(self._search_error_boundaries())

        # Strategy 2 — global error handlers
        candidates.extend(self._search_global_handlers())

        # Strategy 3 — error monitoring services
        candidates.extend(self._search_error_monitoring())

        # Strategy 4 — fallback UI
        candidates.extend(self._search_fallback_ui())

        # Strategy 5 — recovery mechanisms
        candidates.extend(self._search_recovery_mechanisms())

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No error handling source locations found for the reported issue.",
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

    def _search_error_boundaries(self) -> list[_Candidate]:
        """Strategy 1: Find React error boundary implementations."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"componentDidCatch\s*\(", 0.90, "componentDidCatch"),
            (r"getDerivedStateFromError\s*\(", 0.90, "getDerivedStateFromError"),
            (r"ErrorBoundary", 0.80, "ErrorBoundary_ref"),
            (r"<ErrorBoundary[\s>]", 0.85, "ErrorBoundary_component"),
            (r"from\s+['\"]react-error-boundary['\"]", 0.85, "react_error_boundary_import"),
            (r"useErrorBoundary\(", 0.80, "useErrorBoundary_hook"),
            (r"withErrorBoundary\(", 0.80, "withErrorBoundary_hoc"),
            (r"FallbackComponent\s*=", 0.75, "FallbackComponent_prop"),
            (r"fallbackRender\s*=", 0.75, "fallbackRender_prop"),
            (r"onError\s*=\s*\{", 0.60, "onError_prop"),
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
                            strategy=f"boundary_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_global_handlers(self) -> list[_Candidate]:
        """Strategy 2: Find global error handlers."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"window\.onerror\s*=", 0.80, "window_onerror"),
            (r"window\.addEventListener\s*\(\s*['\"]error['\"]", 0.80, "window_error_listener"),
            (r"window\.addEventListener\s*\(\s*['\"]unhandledrejection['\"]", 0.85, "unhandledrejection"),
            (r"addEventListener\s*\(\s*['\"]rejectionhandled['\"]", 0.70, "rejectionhandled"),
            (r"process\.on\s*\(\s*['\"]uncaughtException['\"]", 0.75, "uncaughtException"),
            (r"process\.on\s*\(\s*['\"]unhandledRejection['\"]", 0.75, "unhandledRejection_node"),
            # Try-catch patterns
            (r"\bcatch\s*\(\s*\w+\s*\)\s*\{", 0.40, "try_catch"),
            (r"\.catch\s*\(\s*(?:\w+|\()", 0.40, "promise_catch"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_ERROR_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"global_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_error_monitoring(self) -> list[_Candidate]:
        """Strategy 3: Find error monitoring service integrations."""
        candidates: list[_Candidate] = []

        patterns = [
            # Sentry
            (r"from\s+['\"]@sentry/", 0.80, "sentry_import"),
            (r"Sentry\.init\(", 0.85, "sentry_init"),
            (r"Sentry\.captureException\(", 0.80, "sentry_capture"),
            (r"Sentry\.captureMessage\(", 0.70, "sentry_message"),
            (r"Sentry\.withScope\(", 0.70, "sentry_scope"),
            (r"dsn\s*:\s*['\"]https?://.*@.*sentry", 0.75, "sentry_dsn"),
            # Bugsnag
            (r"from\s+['\"]@bugsnag/", 0.80, "bugsnag_import"),
            (r"Bugsnag\.start\(", 0.80, "bugsnag_start"),
            (r"Bugsnag\.notify\(", 0.75, "bugsnag_notify"),
            # DataDog
            (r"from\s+['\"]@datadog/", 0.75, "datadog_import"),
            (r"datadogRum\.init\(", 0.80, "datadog_rum"),
            (r"datadogLogs\.init\(", 0.75, "datadog_logs"),
            # LogRocket
            (r"from\s+['\"]logrocket['\"]", 0.70, "logrocket_import"),
            (r"LogRocket\.init\(", 0.75, "logrocket_init"),
            # Rollbar
            (r"from\s+['\"]rollbar['\"]", 0.70, "rollbar_import"),
            (r"Rollbar\.error\(", 0.70, "rollbar_error"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_ERROR_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"monitoring_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_fallback_ui(self) -> list[_Candidate]:
        """Strategy 4: Find error fallback UI components and error pages."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"fallback\s*=\s*\{?\s*<", 0.70, "fallback_jsx"),
            (r"fallback\s*[:=]\s*\(\s*\{?\s*error", 0.75, "fallback_render"),
            (r"(?:error|Error)(?:Page|Screen|View|Fallback)\b", 0.70, "error_page_component"),
            (r"hasError\s*&&", 0.60, "hasError_conditional"),
            (r"isError\s*&&", 0.60, "isError_conditional"),
            (r"state\.hasError", 0.65, "state_hasError"),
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
                            strategy=f"fallback_{label}",
                            match=hit["match"],
                        )
                    )

        # Next.js / Remix error files
        error_file_patterns = [
            (r"export\s+default", "error_file_export"),
        ]

        error_file_globs = [
            "**/error.tsx",
            "**/error.jsx",
            "**/error.ts",
            "**/error.js",
            "**/not-found.tsx",
            "**/not-found.jsx",
            "**/global-error.tsx",
            "**/global-error.jsx",
        ]

        for pattern, label in error_file_patterns:
            for glob_pattern in error_file_globs:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.80,
                            strategy=f"fallback_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_recovery_mechanisms(self) -> list[_Candidate]:
        """Strategy 5: Find error recovery and retry mechanisms."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"reset\s*\(\s*\)", 0.65, "error_reset"),
            (r"resetErrorBoundary\s*\(", 0.75, "resetErrorBoundary"),
            (r"onReset\s*=", 0.70, "onReset_prop"),
            (r"retry(?:Count|Delay|Limit)\s*[:=]", 0.60, "retry_config"),
            (r"(?:retryFn|retryCallback|retryAction)\s*[:=]", 0.65, "retry_fn"),
            (r"maxRetries\s*[:=]", 0.55, "maxRetries"),
            # React Query / SWR error retry
            (r"retry\s*:\s*\d+", 0.60, "query_retry"),
            (r"onErrorRetry\s*[:=]", 0.65, "swr_onErrorRetry"),
            (r"shouldRetryOnError\s*[:=]", 0.60, "swr_shouldRetry"),
            # Manual recovery patterns
            (r"window\.location\.reload\(\)", 0.55, "reload_recovery"),
            (r"router\.refresh\(\)", 0.60, "router_refresh"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_ERROR_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"recovery_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates
