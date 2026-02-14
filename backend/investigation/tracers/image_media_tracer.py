"""Image/media specialist tracer — locates image and media issues."""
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

CSS_GLOBS = [
    "**/*.css",
]

CONFIG_GLOBS = [
    "**/next.config.*",
]

ALL_MEDIA_GLOBS = COMPONENT_GLOBS + HTML_GLOBS + CSS_GLOBS + CONFIG_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for an image/media issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# ImageMediaTracer
# ---------------------------------------------------------------------------
class ImageMediaTracer(BaseTracer):
    """Finds image and media issues such as missing dimensions, lazy loading,
    responsive images, and CLS-causing patterns.

    Strategies (executed in order):
    1. Image components — next/image, <img>, <picture>, srcset usage
    2. Lazy loading — loading="lazy", Intersection Observer, placeholder
    3. Responsive images — srcSet, sizes, media queries for images
    4. Video / audio — <video>, <audio>, media source elements
    5. CLS-causing patterns — missing width/height, aspect-ratio, object-fit
    """

    name: str = "image_media_tracer"
    description: str = "Locates image and media issues in source"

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

        # Strategy 1 — image components
        candidates.extend(self._search_image_components())

        # Strategy 2 — lazy loading
        candidates.extend(self._search_lazy_loading())

        # Strategy 3 — responsive images
        candidates.extend(self._search_responsive_images())

        # Strategy 4 — video / audio elements
        candidates.extend(self._search_video_audio())

        # Strategy 5 — CLS-causing patterns
        candidates.extend(self._search_cls_patterns())

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No image/media source locations found for the reported issue.",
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

    def _search_image_components(self) -> list[_Candidate]:
        """Strategy 1: Find image component usage."""
        candidates: list[_Candidate] = []

        patterns = [
            # Next.js Image
            (r"from\s+['\"]next/image['\"]", 0.75, "next_image_import"),
            (r"<Image[\s\n]", 0.70, "Image_component"),
            # Standard HTML img
            (r"<img\s+", 0.65, "img_element"),
            # Picture element
            (r"<picture[\s>]", 0.70, "picture_element"),
            (r"<source\s+.*(?:srcSet|srcset)", 0.65, "source_srcset"),
            # SVG
            (r"<svg[\s>]", 0.45, "svg_element"),
            # Background images in JSX
            (r"backgroundImage\s*:\s*['\"`]url\(", 0.60, "bg_image_jsx"),
        ]

        search_globs = COMPONENT_GLOBS + HTML_GLOBS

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
                            strategy=f"image_{label}",
                            match=hit["match"],
                        )
                    )

        # CSS background images
        css_patterns = [
            (r"background(?:-image)?\s*:.*url\(", 0.55, "bg_image_css"),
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
                            strategy=f"image_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_lazy_loading(self) -> list[_Candidate]:
        """Strategy 2: Find lazy loading configuration for images."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"loading\s*=\s*['\"]lazy['\"]", 0.70, "loading_lazy"),
            (r"loading\s*=\s*['\"]eager['\"]", 0.65, "loading_eager"),
            (r"priority\s*[=\{]", 0.65, "priority_prop"),
            (r"placeholder\s*=\s*['\"]blur['\"]", 0.60, "placeholder_blur"),
            (r"blurDataURL\s*=", 0.60, "blurDataURL"),
            (r"IntersectionObserver\(", 0.55, "intersection_observer"),
            (r"lazyload", 0.55, "lazyload_class"),
            (r"data-src\s*=", 0.60, "data_src_lazy"),
        ]

        search_globs = COMPONENT_GLOBS + HTML_GLOBS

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
                            strategy=f"lazy_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_responsive_images(self) -> list[_Candidate]:
        """Strategy 3: Find responsive image patterns."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"srcSet\s*=", 0.70, "srcSet_attr"),
            (r"srcset\s*=", 0.70, "srcset_html"),
            (r"sizes\s*=\s*['\"]", 0.65, "sizes_attr"),
            (r"deviceSizes\s*:", 0.60, "deviceSizes_config"),
            (r"imageSizes\s*:", 0.60, "imageSizes_config"),
            (r"fill\s*[=\{]", 0.50, "fill_prop"),
            (r"object-fit\s*:", 0.55, "object_fit_css"),
            (r"objectFit\s*[:=]", 0.55, "objectFit_jsx"),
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
                            strategy=f"responsive_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_video_audio(self) -> list[_Candidate]:
        """Strategy 4: Find video and audio elements."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"<video[\s>]", 0.70, "video_element"),
            (r"<audio[\s>]", 0.65, "audio_element"),
            (r"<source\s+.*type\s*=\s*['\"]video/", 0.65, "video_source"),
            (r"<source\s+.*type\s*=\s*['\"]audio/", 0.60, "audio_source"),
            (r"<iframe\s+.*(?:youtube|vimeo)", 0.65, "video_iframe"),
            (r"<ReactPlayer", 0.70, "react_player"),
            (r"from\s+['\"]react-player['\"]", 0.65, "react_player_import"),
            (r"autoPlay\b", 0.55, "autoplay_attr"),
            (r"muted\b.*<video", 0.50, "muted_video"),
            (r"playsInline\b", 0.50, "playsInline"),
            (r"poster\s*=", 0.55, "video_poster"),
        ]

        search_globs = COMPONENT_GLOBS + HTML_GLOBS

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
                            strategy=f"media_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_cls_patterns(self) -> list[_Candidate]:
        """Strategy 5: Find patterns that may cause CLS (missing width/height, etc.)."""
        candidates: list[_Candidate] = []

        # Look for img tags that might be missing width/height
        # We find img tags and flag them as potential CLS sources
        img_patterns = [
            (r"<img\s+(?!.*(?:width|height))", 0.75, "img_no_dimensions"),
            (r"aspect-ratio\s*:", 0.55, "aspect_ratio_css"),
            (r"aspectRatio\s*[:=]", 0.55, "aspect_ratio_jsx"),
            (r"object-fit\s*:\s*(?:cover|contain)", 0.50, "object_fit_cover"),
        ]

        for pattern, conf, label in img_patterns:
            for glob_pattern in COMPONENT_GLOBS + HTML_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"cls_{label}",
                            match=hit["match"],
                        )
                    )

        # Next.js image config
        config_patterns = [
            (r"images\s*:", 0.50, "next_images_config"),
            (r"remotePatterns\s*:", 0.55, "remote_patterns"),
            (r"domains\s*:", 0.50, "image_domains"),
            (r"unoptimized\s*[:=]", 0.60, "unoptimized"),
        ]

        for pattern, conf, label in config_patterns:
            for glob_pattern in CONFIG_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=5)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"cls_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates
