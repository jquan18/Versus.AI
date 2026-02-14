"""Performance specialist tracer — locates performance bottlenecks in source."""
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
    "**/*.tsx",
    "**/*.js",
    "**/*.jsx",
]

CONFIG_GLOBS = [
    "**/next.config.*",
    "**/webpack.config.*",
    "**/vite.config.*",
    "**/rollup.config.*",
    "**/tsconfig.*",
    "**/package.json",
]

ENTRY_GLOBS = [
    "**/index.ts",
    "**/index.tsx",
    "**/index.js",
    "**/main.ts",
    "**/main.tsx",
    "**/main.js",
    "**/App.tsx",
    "**/App.jsx",
    "**/app.ts",
    "**/app.js",
    "**/layout.tsx",
    "**/page.tsx",
]


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a performance issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# PerformanceTracer
# ---------------------------------------------------------------------------
class PerformanceTracer(BaseTracer):
    """Finds performance bottlenecks in source code.

    Strategies (executed in order, highest confidence first):
    1. Large imports in entry files (barrel imports, heavy libs)
    2. Missing lazy loading (React.lazy, dynamic import)
    3. Image optimization (unoptimized images, missing next/image)
    4. Bundle configuration issues (missing code splitting, tree shaking)
    5. Render-blocking scripts and resources
    """

    name: str = "performance_tracer"
    description: str = "Locates performance bottlenecks in source files"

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

        performance_metrics: dict = cdp_evidence.get("performance_metrics", {})
        large_resources: list[dict] = cdp_evidence.get("large_resources", [])
        console_errors: list[str] = cdp_evidence.get("console_errors", [])
        network_requests: list[dict] = cdp_evidence.get("network_requests", [])

        # Strategy 1 — large imports in entry files
        candidates.extend(self._search_large_imports())

        # Strategy 2 — missing lazy loading
        candidates.extend(self._search_missing_lazy_loading())

        # Strategy 3 — image optimization
        candidates.extend(self._search_image_optimization())

        # Strategy 4 — bundle configuration issues
        candidates.extend(self._search_bundle_config())

        # Strategy 5 — render-blocking scripts
        candidates.extend(self._search_render_blocking())

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No performance source locations found for the reported issue.",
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

    def _search_large_imports(self) -> list[_Candidate]:
        """Strategy 1: Find large/barrel imports in entry files."""
        candidates: list[_Candidate] = []

        # Heavy libraries that should be lazy-loaded or tree-shaken
        heavy_libs = [
            r"import\s+.*\s+from\s+['\"]lodash['\"]",
            r"import\s+.*\s+from\s+['\"]moment['\"]",
            r"import\s+\*\s+as\s+\w+\s+from",
            r"require\s*\(\s*['\"](?:lodash|moment|dayjs|luxon)['\"]",
            r"import\s+\{[^}]{100,}\}\s+from",  # large destructured imports
        ]

        for pattern in heavy_libs:
            for glob_pattern in ENTRY_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.80,
                            strategy="large_import_search",
                            match=hit["match"],
                        )
                    )

        # Also check all code files for barrel imports
        barrel_pattern = r"from\s+['\"]\.\.?/(index|barrel)['\"]"
        for glob_pattern in CODE_GLOBS:
            hits = self.grep(barrel_pattern, glob=glob_pattern, max_results=10)
            for hit in hits:
                candidates.append(
                    _Candidate(
                        file=hit["file"],
                        line_number=hit["line_number"],
                        line_content=hit["line_content"],
                        confidence=0.60,
                        strategy="barrel_import_search",
                        match=hit["match"],
                    )
                )

        return candidates

    def _search_missing_lazy_loading(self) -> list[_Candidate]:
        """Strategy 2: Search for components that should be lazily loaded."""
        candidates: list[_Candidate] = []

        # Search for direct imports that could be lazy
        direct_import_pattern = r"import\s+\w+\s+from\s+['\"]\.\.?/"
        for glob_pattern in ENTRY_GLOBS:
            hits = self.grep(direct_import_pattern, glob=glob_pattern, max_results=15)
            for hit in hits:
                # Check if this is already a dynamic import
                if "lazy(" in hit["line_content"] or "dynamic(" in hit["line_content"]:
                    continue
                candidates.append(
                    _Candidate(
                        file=hit["file"],
                        line_number=hit["line_number"],
                        line_content=hit["line_content"],
                        confidence=0.55,
                        strategy="missing_lazy_loading",
                        match=hit["match"],
                    )
                )

        # Check for existing lazy/dynamic usage (positive signal)
        lazy_patterns = [
            r"React\.lazy\s*\(",
            r"lazy\s*\(\s*\(\)\s*=>\s*import\s*\(",
            r"dynamic\s*\(\s*\(\)\s*=>\s*import\s*\(",
            r"import\s*\(\s*['\"]",
        ]

        for pattern in lazy_patterns:
            for glob_pattern in CODE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.45,
                            strategy="lazy_loading_exists",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_image_optimization(self) -> list[_Candidate]:
        """Strategy 3: Search for unoptimized image usage."""
        candidates: list[_Candidate] = []

        # Search for raw <img> tags instead of optimized components
        img_patterns = [
            r"<img\s",
            r"background-image\s*:\s*url\(",
        ]

        for pattern in img_patterns:
            for glob_pattern in CODE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=15)
                for hit in hits:
                    # Higher confidence if missing width/height attributes
                    has_dimensions = "width" in hit["line_content"] and "height" in hit["line_content"]
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.65 if not has_dimensions else 0.40,
                            strategy="image_optimization_search",
                            match=hit["match"],
                        )
                    )

        # Check for missing next/image or other optimization imports
        next_image_pattern = r"from\s+['\"]next/image['\"]"
        for glob_pattern in CODE_GLOBS:
            hits = self.grep(next_image_pattern, glob=glob_pattern, max_results=5)
            for hit in hits:
                candidates.append(
                    _Candidate(
                        file=hit["file"],
                        line_number=hit["line_number"],
                        line_content=hit["line_content"],
                        confidence=0.35,
                        strategy="optimized_image_import",
                        match=hit["match"],
                    )
                )

        return candidates

    def _search_bundle_config(self) -> list[_Candidate]:
        """Strategy 4: Search for bundle configuration issues."""
        candidates: list[_Candidate] = []

        # Search for missing or misconfigured code splitting
        config_patterns = [
            r"(splitChunks|optimization)",
            r"(treeshake|sideEffects)",
            r"(externals|resolve\.alias)",
            r"(output\.filename|chunkFilename)",
        ]

        for pattern in config_patterns:
            for glob_pattern in CONFIG_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.60,
                            strategy="bundle_config_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_render_blocking(self) -> list[_Candidate]:
        """Strategy 5: Search for render-blocking scripts and resources."""
        candidates: list[_Candidate] = []

        blocking_patterns = [
            r"<script\s+(?!.*(?:async|defer))[^>]*src\s*=",
            r"<link\s+[^>]*rel\s*=\s*['\"]stylesheet['\"][^>]*>",
            r"document\.write\s*\(",
        ]

        search_globs = ["**/*.html", "**/*.tsx", "**/*.jsx", "**/index.*"]

        for pattern in blocking_patterns:
            for glob_pattern in search_globs:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    # Check if async/defer is present
                    has_async = "async" in hit["line_content"] or "defer" in hit["line_content"]
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.70 if not has_async else 0.30,
                            strategy="render_blocking_search",
                            match=hit["match"],
                        )
                    )

        # Search for synchronous XHR
        sync_xhr_pattern = r"\.open\s*\(\s*['\"][A-Z]+['\"],\s*[^,]+,\s*false\s*\)"
        for glob_pattern in CODE_GLOBS:
            hits = self.grep(sync_xhr_pattern, glob=glob_pattern, max_results=5)
            for hit in hits:
                candidates.append(
                    _Candidate(
                        file=hit["file"],
                        line_number=hit["line_number"],
                        line_content=hit["line_content"],
                        confidence=0.75,
                        strategy="sync_xhr_search",
                        match=hit["match"],
                    )
                )

        return candidates
