"""Infrastructure specialist tracer — locates infra/config issues."""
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
    "**/*.py",
    "**/*.js",
    "**/*.ts",
]

CONFIG_GLOBS = [
    "**/Dockerfile",
    "**/docker-compose.*",
    "**/nginx.conf",
    "**/.env*",
    "**/config/**",
]

ROUTE_GLOBS = [
    "**/*.py",
    "**/*.js",
    "**/*.ts",
    "**/routes/**",
    "**/api/**",
]

ALL_GLOBS = CODE_GLOBS + CONFIG_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for an infrastructure issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# InfraTracer
# ---------------------------------------------------------------------------
class InfraTracer(BaseTracer):
    """Finds infrastructure and configuration issues in source code.

    Strategies (executed in order, highest confidence first):
    1. URL path matching (match network_errors URL to route handlers)
    2. CORS configuration search
    3. Environment variable issues
    4. Database connection configuration
    5. Docker/nginx configuration
    """

    name: str = "infra_tracer"
    description: str = "Locates infrastructure and configuration issues"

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

        # Strategy 1 — match URL path from network_errors to route handlers
        candidates.extend(self._search_route_handlers(network_errors, failed_urls))

        # Strategy 2 — search CORS configuration
        candidates.extend(self._search_cors_config(network_errors, console_errors))

        # Strategy 3 — environment variable issues
        candidates.extend(self._search_env_vars(console_errors))

        # Strategy 4 — database connection configuration
        candidates.extend(self._search_db_config(console_errors))

        # Strategy 5 — Docker/nginx configuration
        candidates.extend(self._search_container_config(network_errors))

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No infrastructure source locations found for the reported issue.",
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

    def _search_route_handlers(
        self,
        network_errors: list[dict],
        failed_urls: list[str],
    ) -> list[_Candidate]:
        """Strategy 1: Match failed URL paths to route handler definitions."""
        candidates: list[_Candidate] = []

        # Extract URL paths from network errors
        paths: list[str] = []
        for error in network_errors:
            url = error.get("url", "")
            if url:
                # Extract the path part of the URL
                path = re.sub(r"^https?://[^/]+", "", url)
                if path:
                    paths.append(path)

        for url in failed_urls:
            path = re.sub(r"^https?://[^/]+", "", url)
            if path:
                paths.append(path)

        for path in paths:
            # Normalize: /api/users/123 -> /api/users
            normalized = re.sub(r"/\d+", "", path)
            # Extract meaningful path segments
            segments = [s for s in normalized.split("/") if s]

            if not segments:
                continue

            # Search for route definitions matching the path
            last_segment = segments[-1]
            route_patterns = [
                rf"['\"]/?{re.escape('/'.join(segments))}['\"]",
                rf"@(app|router)\.(get|post|put|delete|patch)\s*\(\s*['\"].*{re.escape(last_segment)}",
                rf"(route|path)\s*\(\s*['\"].*{re.escape(last_segment)}",
            ]

            for pattern in route_patterns:
                for glob_pattern in ROUTE_GLOBS:
                    hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                    for hit in hits:
                        candidates.append(
                            _Candidate(
                                file=hit["file"],
                                line_number=hit["line_number"],
                                line_content=hit["line_content"],
                                confidence=0.85,
                                strategy="route_handler_match",
                                match=hit["match"],
                            )
                        )

        return candidates

    def _search_cors_config(
        self,
        network_errors: list[dict],
        console_errors: list[str],
    ) -> list[_Candidate]:
        """Strategy 2: Search for CORS configuration."""
        candidates: list[_Candidate] = []

        # Check if CORS is mentioned in errors
        has_cors_error = any(
            "cors" in str(e).lower() or "cross-origin" in str(e).lower()
            for e in console_errors
        ) or any(
            "cors" in str(e).lower() for e in network_errors
        )

        if not has_cors_error:
            return candidates

        cors_patterns = [
            r"(Access-Control-Allow-Origin|CORS|cors)",
            r"(allow_origins|allowedOrigins|corsOptions)",
            r"(CorsMiddleware|cors\(\))",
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
                            confidence=0.80,
                            strategy="cors_config_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_env_vars(self, console_errors: list[str]) -> list[_Candidate]:
        """Strategy 3: Search for environment variable references."""
        candidates: list[_Candidate] = []

        # Extract env var names from errors
        env_vars: list[str] = []
        for error in console_errors:
            # Match patterns like process.env.VAR_NAME or os.environ["VAR_NAME"]
            matches = re.findall(r"(?:process\.env\.|os\.environ\[?['\"]?)(\w+)", str(error))
            env_vars.extend(matches)
            # Also look for "missing" or "undefined" env var patterns
            matches = re.findall(r"(?:missing|undefined|not set)[:\s]+(\w+)", str(error), re.IGNORECASE)
            env_vars.extend(matches)

        # Always search for .env files to check configuration
        env_patterns = [
            r"process\.env\.\w+",
            r"os\.environ",
            r"os\.getenv",
        ]

        for pattern in env_patterns:
            for glob_pattern in CODE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.65,
                            strategy="env_var_search",
                            match=hit["match"],
                        )
                    )

        # Search for specific env vars found in errors
        for env_var in env_vars:
            pattern = re.escape(env_var)
            for glob_pattern in CONFIG_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=5)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.75,
                            strategy="env_var_in_config",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_db_config(self, console_errors: list[str]) -> list[_Candidate]:
        """Strategy 4: Search for database connection configuration."""
        candidates: list[_Candidate] = []

        # Check if DB errors are present
        has_db_error = any(
            any(kw in str(e).lower() for kw in ("database", "connection", "postgres", "mysql", "mongo", "redis", "sqlite"))
            for e in console_errors
        )

        if not has_db_error:
            return candidates

        db_patterns = [
            r"(DATABASE_URL|DB_HOST|DB_PORT|MONGO_URI|REDIS_URL)",
            r"(createConnection|createPool|connect\()",
            r"(sqlalchemy|mongoose|prisma|sequelize|typeorm)",
        ]

        for pattern in db_patterns:
            for glob_pattern in ALL_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.70,
                            strategy="db_config_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_container_config(self, network_errors: list[dict]) -> list[_Candidate]:
        """Strategy 5: Search Docker/nginx configuration."""
        candidates: list[_Candidate] = []

        # Search Dockerfile for potential issues
        docker_patterns = [
            r"(EXPOSE|PORT)\s+\d+",
            r"(ENV|ARG)\s+\w+",
            r"(proxy_pass|upstream|server_name)",
        ]

        for pattern in docker_patterns:
            for glob_pattern in CONFIG_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.55,
                            strategy="container_config_search",
                            match=hit["match"],
                        )
                    )

        # Search for port mismatches if we have network errors with specific ports
        for error in network_errors:
            url = error.get("url", "")
            port_match = re.search(r":(\d+)", url)
            if port_match:
                port = port_match.group(1)
                port_pattern = re.escape(port)
                for glob_pattern in CONFIG_GLOBS:
                    hits = self.grep(port_pattern, glob=glob_pattern, max_results=5)
                    for hit in hits:
                        candidates.append(
                            _Candidate(
                                file=hit["file"],
                                line_number=hit["line_number"],
                                line_content=hit["line_content"],
                                confidence=0.60,
                                strategy="port_config_search",
                                match=hit["match"],
                            )
                        )

        return candidates
