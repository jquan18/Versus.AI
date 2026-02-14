"""API specialist tracer — locates API/endpoint issues in source."""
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
    "**/*.py",
    "**/*.js",
]

ROUTE_GLOBS = [
    "**/routes/**",
    "**/api/**",
    "**/controllers/**",
    "**/handlers/**",
    "**/endpoints/**",
]

CONFIG_GLOBS = [
    "**/nginx.conf",
    "**/.env*",
    "**/config/**",
]

ALL_GLOBS = CODE_GLOBS + ROUTE_GLOBS + CONFIG_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for an API issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# APITracer
# ---------------------------------------------------------------------------
class APITracer(BaseTracer):
    """Finds API and endpoint issues in source code.

    Strategies (executed in order, highest confidence first):
    1. Endpoint path matching (failed URL path to route handler)
    2. Auth configuration search (Authorization/Bearer/jwt)
    3. CORS headers configuration
    4. Fetch/axios client configuration
    5. Error handling in API routes
    """

    name: str = "api_tracer"
    description: str = "Locates API endpoint and request issues in source"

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

        network_errors: list[dict] = cdp_evidence.get("network_errors", [])
        console_errors: list[str] = cdp_evidence.get("console_errors", [])
        failed_urls: list[str] = cdp_evidence.get("failed_urls", [])
        network_requests: list[dict] = cdp_evidence.get("network_requests", [])

        # Strategy 1 — match failed endpoint path to route handlers
        candidates.extend(self._search_endpoint_handlers(network_errors, failed_urls))

        # Strategy 2 — auth configuration search
        candidates.extend(self._search_auth_config(network_errors, console_errors))

        # Strategy 3 — CORS headers configuration
        candidates.extend(self._search_cors_headers(console_errors))

        # Strategy 4 — fetch/axios client configuration
        candidates.extend(self._search_http_client_config(network_errors))

        # Strategy 5 — error handling in API routes
        candidates.extend(self._search_api_error_handling(network_errors))

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No API source locations found for the reported issue.",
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

    def _search_endpoint_handlers(
        self,
        network_errors: list[dict],
        failed_urls: list[str],
    ) -> list[_Candidate]:
        """Strategy 1: Match failed endpoint paths to route handler definitions."""
        candidates: list[_Candidate] = []

        # Extract URL paths from network errors and failed URLs
        paths: list[str] = []
        for error in network_errors:
            url = error.get("url", "")
            if url:
                path = re.sub(r"^https?://[^/]+", "", url)
                if path:
                    paths.append(path)

        for url in failed_urls:
            path = re.sub(r"^https?://[^/]+", "", url)
            if path:
                paths.append(path)

        for path in paths:
            # Normalize: remove IDs from path segments
            normalized = re.sub(r"/[0-9a-f-]{8,}", "", path)
            normalized = re.sub(r"/\d+", "", normalized)
            segments = [s for s in normalized.split("/") if s]

            if not segments:
                continue

            last_segment = segments[-1]

            # Search for route definitions
            route_patterns = [
                # Express/Fastify/Koa style
                rf"\.(get|post|put|delete|patch)\s*\(\s*['\"].*{re.escape(last_segment)}",
                # Next.js API route files
                rf"export\s+(async\s+)?function\s+(GET|POST|PUT|DELETE|PATCH)",
                # Python (Flask/FastAPI/Django)
                rf"@(app|router)\.(get|post|put|delete|patch)\s*\(\s*['\"].*{re.escape(last_segment)}",
                rf"path\s*\(\s*['\"].*{re.escape(last_segment)}",
                # Generic path string
                rf"['\"]/?{re.escape('/'.join(segments))}['\"]",
            ]

            for pattern in route_patterns:
                for glob_pattern in CODE_GLOBS + ROUTE_GLOBS:
                    hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                    for hit in hits:
                        candidates.append(
                            _Candidate(
                                file=hit["file"],
                                line_number=hit["line_number"],
                                line_content=hit["line_content"],
                                confidence=0.85,
                                strategy="endpoint_handler_match",
                                match=hit["match"],
                            )
                        )

        return candidates

    def _search_auth_config(
        self,
        network_errors: list[dict],
        console_errors: list[str],
    ) -> list[_Candidate]:
        """Strategy 2: Search for auth configuration (JWT, Bearer, etc.)."""
        candidates: list[_Candidate] = []

        # Check if auth-related errors are present
        has_auth_error = any(
            any(kw in str(e).lower() for kw in ("401", "403", "unauthorized", "forbidden", "auth", "token"))
            for e in console_errors
        ) or any(
            error.get("status_code") in (401, 403) for error in network_errors
        )

        if not has_auth_error:
            return candidates

        auth_patterns = [
            r"(Authorization|Bearer)\s*[:\s]",
            r"(jwt|jsonwebtoken|jose)\b",
            r"(getToken|setToken|refreshToken|accessToken)",
            r"(authenticate|isAuthenticated|requireAuth)",
            r"(passport|auth0|supabase\.auth)",
        ]

        for pattern in auth_patterns:
            for glob_pattern in CODE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.80,
                            strategy="auth_config_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_cors_headers(self, console_errors: list[str]) -> list[_Candidate]:
        """Strategy 3: Search for CORS headers configuration."""
        candidates: list[_Candidate] = []

        has_cors_error = any(
            "cors" in str(e).lower() or "cross-origin" in str(e).lower()
            for e in console_errors
        )

        if not has_cors_error:
            return candidates

        cors_patterns = [
            r"Access-Control-Allow-(Origin|Headers|Methods)",
            r"(cors|CORS)\s*[\(\{:]",
            r"(allow_origins|allowedOrigins|corsOptions|corsMiddleware)",
        ]

        for pattern in cors_patterns:
            for glob_pattern in ALL_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.75,
                            strategy="cors_header_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_http_client_config(
        self,
        network_errors: list[dict],
    ) -> list[_Candidate]:
        """Strategy 4: Search for fetch/axios client configuration."""
        candidates: list[_Candidate] = []

        client_patterns = [
            r"(axios\.create|axios\.defaults)",
            r"(fetch\s*\(|useFetch|useSWR|useQuery)",
            r"(baseURL|baseUrl)\s*[=:]",
            r"(interceptors\.(request|response))",
            r"headers\s*:\s*\{",
        ]

        for pattern in client_patterns:
            for glob_pattern in CODE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.65,
                            strategy="http_client_config_search",
                            match=hit["match"],
                        )
                    )

        # Search for specific failing URLs in client code
        for error in network_errors:
            url = error.get("url", "")
            if url:
                # Extract domain/base URL
                domain_match = re.search(r"https?://[^/]+", url)
                if domain_match:
                    domain = re.escape(domain_match.group(0))
                    for glob_pattern in CODE_GLOBS:
                        hits = self.grep(domain, glob=glob_pattern, max_results=5)
                        for hit in hits:
                            candidates.append(
                                _Candidate(
                                    file=hit["file"],
                                    line_number=hit["line_number"],
                                    line_content=hit["line_content"],
                                    confidence=0.70,
                                    strategy="api_url_search",
                                    match=hit["match"],
                                )
                            )

        return candidates

    def _search_api_error_handling(
        self,
        network_errors: list[dict],
    ) -> list[_Candidate]:
        """Strategy 5: Search for error handling patterns in API routes."""
        candidates: list[_Candidate] = []

        # Search for try/catch blocks and error responses in API handlers
        error_patterns = [
            r"(catch\s*\(\s*\w+\s*\)\s*\{)",
            r"(res\.status\s*\(\s*[45]\d{2}\s*\))",
            r"(raise\s+HTTP|HTTPException|HttpException)",
            r"(next\s*\(\s*err|next\s*\(\s*new\s+Error)",
        ]

        for pattern in error_patterns:
            for glob_pattern in ROUTE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.55,
                            strategy="api_error_handling_search",
                            match=hit["match"],
                        )
                    )

        # Also check for missing error handling
        for error in network_errors:
            status = error.get("status_code", 0)
            if status >= 500:
                # Search for the handler that might lack error handling
                url = error.get("url", "")
                path = re.sub(r"^https?://[^/]+", "", url)
                segments = [s for s in path.split("/") if s and not s.isdigit()]
                if segments:
                    last = segments[-1]
                    pattern = re.escape(last)
                    for glob_pattern in ROUTE_GLOBS:
                        hits = self.grep(pattern, glob=glob_pattern, max_results=5)
                        for hit in hits:
                            candidates.append(
                                _Candidate(
                                    file=hit["file"],
                                    line_number=hit["line_number"],
                                    line_content=hit["line_content"],
                                    confidence=0.60,
                                    strategy="missing_error_handling",
                                    match=hit["match"],
                                )
                            )

        return candidates
