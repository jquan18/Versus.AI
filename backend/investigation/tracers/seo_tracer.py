"""SEO specialist tracer — locates SEO and metadata issues in source."""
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

HTML_GLOBS = [
    "**/*.html",
]

LAYOUT_GLOBS = [
    "**/layout.*",
    "**/head.*",
    "**/document.*",
    "**/_document.*",
    "**/_app.*",
    "**/app.*",
]

CONFIG_GLOBS = [
    "**/next.config.*",
    "**/nuxt.config.*",
    "**/next-sitemap.*",
    "**/robots.txt",
]

ALL_SEO_GLOBS = COMPONENT_GLOBS + HTML_GLOBS + LAYOUT_GLOBS + CONFIG_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for an SEO issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# SEOTracer
# ---------------------------------------------------------------------------
class SEOTracer(BaseTracer):
    """Finds SEO-related source issues such as missing meta tags,
    Open Graph data, structured data, canonical URLs, and sitemaps.

    Strategies (executed in order):
    1. Meta tag definitions — <meta>, <title>, Head components
    2. Open Graph / Twitter Card — og:title, og:description, twitter:card
    3. Structured data — JSON-LD, schema.org, microdata
    4. Canonical URLs — <link rel="canonical">, alternate hreflang
    5. Sitemap / robots — sitemap references, robots.txt, meta robots
    """

    name: str = "seo_tracer"
    description: str = "Locates SEO and metadata issues in source"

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

        # Strategy 1 — meta tag definitions
        candidates.extend(self._search_meta_tags())

        # Strategy 2 — Open Graph / social cards
        candidates.extend(self._search_open_graph())

        # Strategy 3 — structured data
        candidates.extend(self._search_structured_data())

        # Strategy 4 — canonical URLs
        candidates.extend(self._search_canonical_urls())

        # Strategy 5 — sitemap / robots
        candidates.extend(self._search_sitemap_robots())

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No SEO source locations found for the reported issue.",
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

    def _search_meta_tags(self) -> list[_Candidate]:
        """Strategy 1: Find <meta>, <title>, and Head component definitions."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"<meta\s+", 0.70, "meta_tag"),
            (r"<title[>\s]", 0.75, "title_tag"),
            (r"<Head[\s>]", 0.70, "Head_component"),
            (r"metadata\s*[:=]", 0.65, "metadata_export"),
            (r"generateMetadata", 0.75, "generateMetadata"),
            (r"export\s+(?:const|function)\s+metadata", 0.75, "metadata_const"),
        ]

        search_globs = COMPONENT_GLOBS + HTML_GLOBS + LAYOUT_GLOBS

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
                            strategy=f"meta_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_open_graph(self) -> list[_Candidate]:
        """Strategy 2: Find Open Graph and Twitter Card meta tags."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"og:title", 0.75, "og_title"),
            (r"og:description", 0.75, "og_description"),
            (r"og:image", 0.75, "og_image"),
            (r"og:url", 0.70, "og_url"),
            (r"og:type", 0.65, "og_type"),
            (r"twitter:card", 0.70, "twitter_card"),
            (r"twitter:title", 0.65, "twitter_title"),
            (r"twitter:image", 0.65, "twitter_image"),
            (r"openGraph\s*[:=]", 0.70, "openGraph_config"),
        ]

        search_globs = COMPONENT_GLOBS + HTML_GLOBS + LAYOUT_GLOBS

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
                            strategy=f"og_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_structured_data(self) -> list[_Candidate]:
        """Strategy 3: Find structured data (JSON-LD, schema.org, microdata)."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"application/ld\+json", 0.80, "json_ld"),
            (r"schema\.org", 0.75, "schema_org"),
            (r"itemscope", 0.65, "microdata_itemscope"),
            (r"itemprop\s*=", 0.65, "microdata_itemprop"),
            (r"itemtype\s*=", 0.65, "microdata_itemtype"),
            (r"JsonLd", 0.70, "json_ld_component"),
        ]

        search_globs = COMPONENT_GLOBS + HTML_GLOBS + LAYOUT_GLOBS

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
                            strategy=f"structured_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_canonical_urls(self) -> list[_Candidate]:
        """Strategy 4: Find canonical URLs and hreflang alternate links."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"rel=['\"]canonical['\"]", 0.80, "canonical_link"),
            (r"hreflang\s*=", 0.70, "hreflang"),
            (r"rel=['\"]alternate['\"]", 0.65, "alternate_link"),
            (r"canonical\s*[:=]", 0.60, "canonical_config"),
        ]

        search_globs = COMPONENT_GLOBS + HTML_GLOBS + LAYOUT_GLOBS + CONFIG_GLOBS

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
                            strategy=f"canonical_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_sitemap_robots(self) -> list[_Candidate]:
        """Strategy 5: Find sitemap and robots configuration."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"sitemap", 0.55, "sitemap_ref"),
            (r"robots\s*[:=]", 0.60, "robots_config"),
            (r"noindex", 0.70, "noindex"),
            (r"nofollow", 0.65, "nofollow"),
            (r"meta\s+.*robots", 0.65, "meta_robots"),
            (r"generateSitemap", 0.60, "generate_sitemap"),
        ]

        search_globs = COMPONENT_GLOBS + HTML_GLOBS + CONFIG_GLOBS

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
                            strategy=f"sitemap_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates
