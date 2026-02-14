"""Navigation specialist tracer — locates routing and navigation issues."""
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
    "**/*.ts",
]

CONFIG_GLOBS = [
    "**/next.config.*",
    "**/vercel.json",
    "**/nginx.conf",
    "**/nuxt.config.*",
    "**/vite.config.*",
    "**/remix.config.*",
]

ROUTE_GLOBS = [
    "**/routes.*",
    "**/router.*",
    "**/routing.*",
    "**/app/**/page.*",
    "**/pages/**/*",
]

ALL_NAV_GLOBS = COMPONENT_GLOBS + CONFIG_GLOBS + ROUTE_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a navigation issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# NavigationTracer
# ---------------------------------------------------------------------------
class NavigationTracer(BaseTracer):
    """Finds navigation and routing issues in source code.

    Strategies (executed in order):
    1. Router configuration — route definitions, dynamic routes, catch-all
    2. Navigation components — Link, NavLink, router.push, useNavigate
    3. Redirects and rewrites — next.config redirects, vercel.json, middleware
    4. Loading and scroll — loading states, scroll restoration, Suspense boundaries
    5. 404 matching — match 404 URLs from network errors against defined routes
    """

    name: str = "navigation_tracer"
    description: str = "Locates routing and navigation issues in source"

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

        # Strategy 1 — router configuration
        candidates.extend(self._search_router_config())

        # Strategy 2 — navigation components
        candidates.extend(self._search_navigation_components())

        # Strategy 3 — redirects and rewrites
        candidates.extend(self._search_redirects_rewrites())

        # Strategy 4 — loading and scroll behavior
        candidates.extend(self._search_loading_scroll())

        # Strategy 5 — 404 URL matching
        candidates.extend(self._search_404_routes(network_errors))

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No navigation source locations found for the reported issue.",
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

    def _search_router_config(self) -> list[_Candidate]:
        """Strategy 1: Find router and route definitions."""
        candidates: list[_Candidate] = []

        patterns = [
            # React Router
            (r"<Route\s+", 0.75, "Route_component"),
            (r"<Routes[\s>]", 0.70, "Routes_wrapper"),
            (r"createBrowserRouter\(", 0.80, "createBrowserRouter"),
            (r"createHashRouter\(", 0.75, "createHashRouter"),
            (r"path\s*:\s*['\"]\/", 0.65, "route_path_def"),
            # Next.js file-based routing
            (r"export\s+default\s+function\s+\w+Page", 0.60, "next_page"),
            (r"export\s+default\s+function\s+\w+Layout", 0.60, "next_layout"),
            (r"generateStaticParams", 0.70, "generateStaticParams"),
            # Catch-all / dynamic segments
            (r"\[\.{3}\w+\]", 0.65, "catch_all_route"),
            (r"\[\w+\]", 0.55, "dynamic_segment"),
        ]

        search_globs = COMPONENT_GLOBS + ROUTE_GLOBS

        for pattern, conf, label in patterns:
            for glob_pattern in search_globs:
                hits = self.grep(pattern, glob=glob_pattern, max_results=15)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"router_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_navigation_components(self) -> list[_Candidate]:
        """Strategy 2: Find navigation-related components and hooks."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"<Link\s+", 0.65, "Link_component"),
            (r"<NavLink\s+", 0.70, "NavLink_component"),
            (r"router\.push\(", 0.75, "router_push"),
            (r"router\.replace\(", 0.70, "router_replace"),
            (r"router\.back\(", 0.60, "router_back"),
            (r"useNavigate\(", 0.70, "useNavigate"),
            (r"useRouter\(", 0.65, "useRouter"),
            (r"usePathname\(", 0.60, "usePathname"),
            (r"useSearchParams\(", 0.60, "useSearchParams"),
            (r"useParams\(", 0.60, "useParams"),
            (r"navigate\(\s*['\"]", 0.65, "navigate_call"),
            (r"window\.location\s*=", 0.55, "window_location_assign"),
            (r"window\.location\.href\s*=", 0.60, "window_location_href"),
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
                            strategy=f"nav_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_redirects_rewrites(self) -> list[_Candidate]:
        """Strategy 3: Find redirect and rewrite configuration."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"redirects\s*[\(:]", 0.75, "redirects_config"),
            (r"rewrites\s*[\(:]", 0.75, "rewrites_config"),
            (r"redirect\s*\(\s*['\"]", 0.70, "redirect_call"),
            (r"permanentRedirect\s*\(", 0.70, "permanentRedirect"),
            (r"source\s*:\s*['\"]\/.*['\"]", 0.60, "redirect_source"),
            (r"destination\s*:\s*['\"]\/.*['\"]", 0.60, "redirect_dest"),
            # Middleware-based redirects
            (r"NextResponse\.redirect\(", 0.80, "middleware_redirect"),
            (r"NextResponse\.rewrite\(", 0.75, "middleware_rewrite"),
            (r"export\s+(?:async\s+)?function\s+middleware\(", 0.70, "middleware_fn"),
        ]

        search_globs = CONFIG_GLOBS + COMPONENT_GLOBS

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
                            strategy=f"redirect_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_loading_scroll(self) -> list[_Candidate]:
        """Strategy 4: Find loading states and scroll restoration."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"<Suspense[\s>]", 0.60, "Suspense_boundary"),
            (r"loading\.\w+x", 0.55, "loading_file"),
            (r"scrollRestoration\s*[:=]", 0.70, "scrollRestoration"),
            (r"scroll\s*[:=]\s*\{?\s*(?:top|false|true)", 0.60, "scroll_config"),
            (r"scrollTo\(\s*\{?\s*top", 0.55, "scrollTo"),
            (r"useLoadingCallback\(", 0.50, "loading_callback"),
            (r"nprogress", 0.55, "nprogress"),
            (r"NProgress", 0.55, "NProgress"),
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
                            strategy=f"loading_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_404_routes(self, network_errors: list[dict]) -> list[_Candidate]:
        """Strategy 5: Match 404 URLs from network errors to route definitions."""
        candidates: list[_Candidate] = []

        # Extract paths from 404 errors
        not_found_paths: list[str] = []
        for error in network_errors:
            status = error.get("status", 0)
            url = error.get("url", "")
            if status == 404 and url:
                # Extract path from URL
                path = re.sub(r"https?://[^/]+", "", url)
                if path:
                    not_found_paths.append(path)

        # Search for route definitions that might match
        for path in not_found_paths[:5]:
            # Normalize: /blog/my-post -> blog
            segments = [s for s in path.split("/") if s and not s.startswith("_")]
            if not segments:
                continue

            first_segment = re.escape(segments[0])

            # Search for route definitions containing this path segment
            route_pattern = rf"(?:path|href|to)\s*[:=]\s*['\"]/?{first_segment}"
            for glob_pattern in COMPONENT_GLOBS + ROUTE_GLOBS:
                hits = self.grep(route_pattern, glob=glob_pattern, max_results=5)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.85,
                            strategy="404_route_match",
                            match=hit["match"],
                        )
                    )

            # Also look for file-based routes (Next.js pages dir)
            for glob_pattern in [f"**/{segments[0]}/**", f"**/pages/{segments[0]}*"]:
                dir_hits = self.grep(
                    r"export\s+default", glob=glob_pattern, max_results=5
                )
                for hit in dir_hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.70,
                            strategy="404_file_route_match",
                            match=hit["match"],
                        )
                    )

        return candidates
