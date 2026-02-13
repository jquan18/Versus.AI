import re
import logging
from typing import Optional
from .models import CaptchaType, CaptchaChallenge


class CaptchaDetector:
    """Detects CAPTCHA type from page content/HTML."""

    # Cloudflare interstitial markers (the "checking your browser" page)
    CF_INTERSTITIAL_MARKERS = [
        "just a moment", "checking your browser",
        "performing security verification", "verify you are human",
    ]

    # Cloudflare technical markers — only markers that appear
    # on ACTUAL challenge pages, not normal CF-protected pages.
    # Removed: "challenge-platform", "cdn-cgi/challenge-platform"
    # (these appear in script URLs on ALL Cloudflare-protected sites)
    CF_TECHNICAL_MARKERS = [
        "cf-chl-widget", "_cf_chl_opt",
        "id=\"challenge-form\"", "id=\"challenge-running\"",
    ]

    # Turnstile-specific markers
    TURNSTILE_MARKERS = [
        "cf-turnstile", "turnstile/v0/api.js",
        "challenges.cloudflare.com/turnstile",
        "data-turnstile", "cturnstilekey",
    ]

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    @staticmethod
    def _is_valid_recaptcha_site_key(site_key: str) -> bool:
        """Basic sanity check for reCAPTCHA site keys."""
        if not site_key:
            return False
        key = site_key.strip()
        # reCAPTCHA site keys typically begin with 6L and are long tokens
        return key.startswith("6L") and 30 <= len(key) <= 120

    def detect_from_html(self, html: str, url: str) -> Optional[CaptchaChallenge]:
        """Detect CAPTCHA type from page HTML."""
        captcha_type = self._identify_type(html, url)
        if captcha_type == CaptchaType.UNKNOWN:
            return None

        site_key = self._extract_site_key(html, captcha_type)

        return CaptchaChallenge(
            captcha_type=captcha_type,
            site_url=url,
            site_key=site_key,
        )

    def _identify_type(self, html: str, url: str) -> CaptchaType:
        """Identify CAPTCHA type from HTML markers."""
        html_lower = html.lower()

        # Check explicit CAPTCHA widgets FIRST before generic text markers
        # This prevents false positives when sites use generic security text

        # hCaptcha (check early - has specific widget markers)
        if any(m in html_lower for m in [
            "h-captcha", "hcaptcha.com/1/api.js", "data-hcaptcha", "window.hcaptcha"
        ]):
            return CaptchaType.HCAPTCHA

        # reCAPTCHA v3 (invisible)
        if "recaptcha/api.js?render=" in html and "render=explicit" not in html:
            return CaptchaType.RECAPTCHA_V3

        # reCAPTCHA v2 (tightened markers to avoid script-only false positives)
        if any(m in html_lower for m in [
            "g-recaptcha", "grecaptcha.render", "g-recaptcha-response", "recaptcha-anchor"
        ]):
            return CaptchaType.RECAPTCHA_V2

        # Cloudflare detection (check Turnstile first, then general CF)
        # Only after explicit widgets checked to avoid false positives
        has_turnstile = any(m in html_lower for m in self.TURNSTILE_MARKERS)
        has_cf_technical = any(m in html_lower for m in self.CF_TECHNICAL_MARKERS)
        has_cf_interstitial = any(m in html_lower for m in self.CF_INTERSTITIAL_MARKERS)

        if has_turnstile:
            return CaptchaType.CLOUDFLARE_TURNSTILE
        # Require BOTH technical + interstitial markers to avoid false positives
        # on normal pages that happen to include Cloudflare scripts
        if has_cf_technical and has_cf_interstitial:
            if "challenges.cloudflare.com" in html_lower:
                return CaptchaType.CLOUDFLARE_TURNSTILE
            return CaptchaType.CLOUDFLARE_CHALLENGE
        # Interstitial markers alone (e.g. "verify you are human" in visible text)
        # are a strong enough signal on their own
        if has_cf_interstitial:
            return CaptchaType.CLOUDFLARE_CHALLENGE

        return CaptchaType.UNKNOWN

    def _extract_site_key(self, html: str, captcha_type: CaptchaType) -> Optional[str]:
        """Extract site key from HTML for token-based CAPTCHAs."""
        if captcha_type in {CaptchaType.RECAPTCHA_V2, CaptchaType.RECAPTCHA_V3}:
            match = re.search(r'data-sitekey=["\']([^"\']+)', html)
            if match:
                candidate = match.group(1)
                if self._is_valid_recaptcha_site_key(candidate):
                    return candidate
            match = re.search(r'render=([a-zA-Z0-9_-]{30,120})', html)
            if match:
                candidate = match.group(1)
                if self._is_valid_recaptcha_site_key(candidate):
                    return candidate

        elif captcha_type == CaptchaType.HCAPTCHA:
            match = re.search(r'data-sitekey=["\']([^"\']+)', html)
            if match:
                candidate = match.group(1)
                if 20 <= len(candidate) <= 200:
                    return candidate

        elif captcha_type in {CaptchaType.CLOUDFLARE_TURNSTILE, CaptchaType.CLOUDFLARE_CHALLENGE}:
            # Method 1: data-sitekey attribute
            match = re.search(r'data-sitekey=["\']([^"\']+)', html)
            if match:
                return match.group(1)

            # Method 2: cTurnstileKey in CF challenge options
            match = re.search(r'cTurnstileKey["\'\s:]+["\']([0-9a-zA-Z_-]+)["\']', html)
            if match:
                return match.group(1)

            # Method 3: sitekey in turnstile.render() calls
            match = re.search(r'turnstile\.render\([^)]*sitekey["\'\s:]+["\']([0-9a-zA-Z_-]+)["\']', html)
            if match:
                return match.group(1)

            # Method 4: k= parameter in CF iframe URL
            match = re.search(r'challenges\.cloudflare\.com[^"\']*[?&]k=([^&"\']+)', html)
            if match:
                return match.group(1)

            # Method 5: Generic sitekey in any script/config
            match = re.search(r'["\']sitekey["\']\s*:\s*["\']([0-9a-zA-Z_-]{20,})["\']', html)
            if match:
                return match.group(1)

        return None
