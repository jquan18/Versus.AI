"""Third-party script specialist tracer — locates external script issues."""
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

HTML_GLOBS = [
    "**/*.html",
]

LAYOUT_GLOBS = [
    "**/layout.*",
]

PACKAGE_GLOBS = [
    "**/package.json",
]

ALL_THIRD_PARTY_GLOBS = COMPONENT_GLOBS + HTML_GLOBS + LAYOUT_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a third-party script issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# ThirdPartyTracer
# ---------------------------------------------------------------------------
class ThirdPartyTracer(BaseTracer):
    """Finds third-party script issues such as analytics, chat widgets,
    consent managers, CSP configuration, and dynamic script loading.

    Strategies (executed in order):
    1. Analytics scripts — GTM, Google Analytics, Segment, Hotjar, Mixpanel
    2. Chat / support widgets — Intercom, Zendesk, Drift, Crisp
    3. Consent managers — CookieBot, OneTrust, cookie consent banners
    4. CSP configuration — Content Security Policy headers and meta tags
    5. Dynamic script loading — Script components, dynamic imports, async/defer
    """

    name: str = "third_party_tracer"
    description: str = "Locates third-party script and integration issues"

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

        # Strategy 1 — analytics scripts
        candidates.extend(self._search_analytics())

        # Strategy 2 — chat / support widgets
        candidates.extend(self._search_chat_widgets())

        # Strategy 3 — consent managers
        candidates.extend(self._search_consent_managers())

        # Strategy 4 — CSP configuration
        candidates.extend(self._search_csp_config())

        # Strategy 5 — dynamic script loading
        candidates.extend(self._search_dynamic_scripts())

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No third-party script locations found for the reported issue.",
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

    def _search_analytics(self) -> list[_Candidate]:
        """Strategy 1: Find analytics scripts (GTM, GA, Segment, Hotjar, etc.)."""
        candidates: list[_Candidate] = []

        patterns = [
            # Google Tag Manager
            (r"googletagmanager\.com", 0.85, "gtm_url"),
            (r"GTM-\w+", 0.80, "gtm_id"),
            (r"GoogleTagManager", 0.75, "gtm_component"),
            # Google Analytics
            (r"google-analytics\.com", 0.80, "ga_url"),
            (r"gtag\s*\(", 0.75, "gtag_call"),
            (r"G-\w{10}", 0.70, "ga4_measurement_id"),
            (r"UA-\d+-\d+", 0.70, "ua_tracking_id"),
            # Segment
            (r"analytics\.(?:track|identify|page)\(", 0.80, "segment_call"),
            (r"cdn\.segment\.com", 0.80, "segment_cdn"),
            (r"from\s+['\"]@segment/", 0.75, "segment_import"),
            # Hotjar
            (r"hotjar\.com", 0.80, "hotjar_url"),
            (r"hj\s*\(\s*['\"]", 0.70, "hotjar_call"),
            (r"_hjSettings", 0.70, "hotjar_settings"),
            # Mixpanel
            (r"mixpanel\.(?:track|identify)\(", 0.75, "mixpanel_call"),
            (r"cdn\.mxpnl\.com", 0.75, "mixpanel_cdn"),
            # Amplitude
            (r"amplitude\.(?:track|identify)\(", 0.70, "amplitude_call"),
            # PostHog
            (r"posthog\.(?:capture|identify)\(", 0.70, "posthog_call"),
            (r"from\s+['\"]posthog", 0.70, "posthog_import"),
            # Facebook Pixel
            (r"fbq\s*\(", 0.75, "fb_pixel"),
            (r"connect\.facebook\.net", 0.75, "fb_cdn"),
        ]

        search_globs = ALL_THIRD_PARTY_GLOBS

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
                            strategy=f"analytics_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_chat_widgets(self) -> list[_Candidate]:
        """Strategy 2: Find chat and support widget integrations."""
        candidates: list[_Candidate] = []

        patterns = [
            # Intercom
            (r"intercom(?:Settings|\.boot|\.update)\b", 0.80, "intercom"),
            (r"widget\.intercom\.io", 0.80, "intercom_cdn"),
            (r"from\s+['\"]react-intercom", 0.75, "intercom_import"),
            # Zendesk
            (r"zE\s*\(", 0.75, "zendesk_api"),
            (r"static\.zdassets\.com", 0.80, "zendesk_cdn"),
            (r"zendesk", 0.60, "zendesk_ref"),
            # Drift
            (r"drift\.(?:load|identify|track)\(", 0.75, "drift_call"),
            (r"js\.driftt\.com", 0.80, "drift_cdn"),
            # Crisp
            (r"\$crisp", 0.75, "crisp_api"),
            (r"client\.crisp\.chat", 0.80, "crisp_cdn"),
            # LiveChat
            (r"__lc\s*=", 0.70, "livechat_init"),
            (r"cdn\.livechatinc\.com", 0.75, "livechat_cdn"),
            # Freshdesk / Freshchat
            (r"fcWidget\.", 0.70, "freshchat_api"),
        ]

        search_globs = ALL_THIRD_PARTY_GLOBS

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
                            strategy=f"chat_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_consent_managers(self) -> list[_Candidate]:
        """Strategy 3: Find cookie consent managers and GDPR tooling."""
        candidates: list[_Candidate] = []

        patterns = [
            # CookieBot
            (r"cookiebot\.com", 0.80, "cookiebot_cdn"),
            (r"Cookiebot\.consent", 0.75, "cookiebot_api"),
            # OneTrust
            (r"onetrust\.com", 0.80, "onetrust_cdn"),
            (r"OneTrust", 0.70, "onetrust_ref"),
            (r"optanon", 0.70, "optanon"),
            # Cookie consent libraries
            (r"cookie-?consent", 0.65, "cookie_consent_ref"),
            (r"CookieConsent", 0.65, "CookieConsent_component"),
            (r"from\s+['\"]react-cookie-consent", 0.70, "rcc_import"),
            # GDPR / privacy
            (r"gdpr", 0.50, "gdpr_ref"),
            (r"consentMode", 0.65, "consent_mode"),
            (r"consent_granted", 0.60, "consent_granted"),
        ]

        search_globs = ALL_THIRD_PARTY_GLOBS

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
                            strategy=f"consent_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_csp_config(self) -> list[_Candidate]:
        """Strategy 4: Find Content Security Policy configuration."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"Content-Security-Policy", 0.80, "csp_header"),
            (r"content-security-policy", 0.80, "csp_meta"),
            (r"script-src\b", 0.75, "script_src"),
            (r"connect-src\b", 0.70, "connect_src"),
            (r"frame-src\b", 0.65, "frame_src"),
            (r"img-src\b", 0.60, "img_src"),
            (r"style-src\b", 0.60, "style_src"),
            (r"(?:nonce|unsafe-inline|unsafe-eval)", 0.70, "csp_directive"),
            (r"contentSecurityPolicy\s*[:=]", 0.75, "csp_config"),
        ]

        search_globs = ALL_THIRD_PARTY_GLOBS + [
            "**/next.config.*",
            "**/middleware.*",
            "**/vercel.json",
        ]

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
                            strategy=f"csp_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_dynamic_scripts(self) -> list[_Candidate]:
        """Strategy 5: Find dynamic script loading patterns."""
        candidates: list[_Candidate] = []

        patterns = [
            # Next.js Script component
            (r"<Script[\s>]", 0.70, "next_Script"),
            (r"from\s+['\"]next/script['\"]", 0.70, "next_script_import"),
            (r"strategy\s*=\s*['\"](?:afterInteractive|beforeInteractive|lazyOnload|worker)['\"]",
             0.75, "script_strategy"),
            # Dynamic script injection
            (r"document\.createElement\s*\(\s*['\"]script['\"]", 0.75, "create_script"),
            (r"\.appendChild\s*\(.*script", 0.65, "append_script"),
            (r"\.insertBefore\s*\(.*script", 0.65, "insert_script"),
            # Script tags in HTML/JSX
            (r"<script\s+(?:async|defer)", 0.70, "async_defer_script"),
            (r"<script\s+src\s*=", 0.65, "external_script"),
            # Import meta
            (r"import\(\s*['\"]https?://", 0.70, "dynamic_url_import"),
            (r"importScripts\(", 0.60, "importScripts"),
        ]

        search_globs = ALL_THIRD_PARTY_GLOBS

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
                            strategy=f"script_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates
