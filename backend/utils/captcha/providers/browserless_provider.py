import time
from typing import Optional
from playwright.async_api import async_playwright, Browser, BrowserContext
from ..base_provider import BaseCaptchaProvider
from ..models import (
    CaptchaChallenge, CaptchaSolution, CaptchaType, CaptchaProviderName
)


class BrowserlessStealthProvider(BaseCaptchaProvider):
    """
    Browserless OSS stealth provider.

    Connects Playwright to a remote Browserless instance via WebSocket.
    Uses puppeteer-extra-plugin-stealth for anti-detection.
    Best for: Preventing CAPTCHA triggers (stealth mode), reCAPTCHA v3 score boost.
    """

    SUPPORTED_TYPES = {
        CaptchaType.CLOUDFLARE_TURNSTILE,
        CaptchaType.CLOUDFLARE_CHALLENGE,
        CaptchaType.RECAPTCHA_V3,
    }

    def __init__(
        self,
        ws_endpoint: str = "ws://localhost:3000",
        token: str = "chrome_token",
        stealth: bool = True,
    ):
        super().__init__(CaptchaProviderName.BROWSERLESS_STEALTH)
        self.ws_endpoint = ws_endpoint
        self.token = token
        self.stealth = stealth

    def _build_ws_url(self) -> str:
        """Build Browserless WebSocket URL with stealth params."""
        url = f"{self.ws_endpoint}?token={self.token}"
        if self.stealth:
            url += "&stealth=true"
        return url

    async def solve(self, challenge: CaptchaChallenge, timeout: int = 120) -> CaptchaSolution:
        """Navigate to URL via stealth browser, wait for challenge to auto-resolve."""
        start_time = time.time()
        try:
            async with async_playwright() as pw:
                browser = await pw.chromium.connect_over_cdp(self._build_ws_url())
                context = await browser.new_context(
                    viewport={"width": 1280, "height": 720},
                    user_agent=(
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/131.0.0.0 Safari/537.36"
                    ),
                )
                page = await context.new_page()

                # Navigate and wait for network idle
                await page.goto(challenge.site_url, wait_until="networkidle", timeout=timeout * 1000)

                # Wait for Cloudflare challenge to resolve (if present)
                # Check for Turnstile iframe or challenge page
                await page.wait_for_timeout(5000)  # Give challenge 5s to load

                # Check if still on challenge page
                content = await page.content()
                still_challenged = any(marker in content for marker in [
                    "cf-challenge", "challenge-platform", "turnstile",
                    "Just a moment", "Checking your browser"
                ])

                if still_challenged:
                    # Wait longer for auto-solve
                    await page.wait_for_timeout(15000)
                    content = await page.content()
                    still_challenged = any(marker in content for marker in [
                        "cf-challenge", "challenge-platform"
                    ])

                # Harvest cookies
                cookies = await context.cookies()
                cookies_list = [
                    {
                        "name": c["name"],
                        "value": c["value"],
                        "domain": c["domain"],
                        "path": c["path"],
                        "secure": c.get("secure", False),
                        "httpOnly": c.get("httpOnly", False),
                    }
                    for c in cookies
                ]

                solve_time = time.time() - start_time
                await browser.close()

                if not still_challenged:
                    result = CaptchaSolution(
                        success=True,
                        provider_used=self.name,
                        captcha_type=challenge.captcha_type,
                        cookies=cookies_list,
                        solve_time_seconds=solve_time,
                        cost_usd=0.0,  # Self-hosted
                    )
                else:
                    result = CaptchaSolution(
                        success=False,
                        provider_used=self.name,
                        captcha_type=challenge.captcha_type,
                        error="Challenge still present after stealth attempt",
                        solve_time_seconds=solve_time,
                        cost_usd=0.0,
                    )

                self.record_attempt(result)
                return result

        except Exception as e:
            solve_time = time.time() - start_time
            result = CaptchaSolution(
                success=False,
                provider_used=self.name,
                captcha_type=challenge.captcha_type,
                error=str(e),
                solve_time_seconds=solve_time,
                cost_usd=0.0,
            )
            self.record_attempt(result)
            return result

    async def check_health(self) -> bool:
        """Check if Browserless instance is reachable."""
        try:
            import httpx
            # Browserless has a /json/version endpoint
            http_url = self.ws_endpoint.replace("ws://", "http://").replace("wss://", "https://")
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(f"{http_url}/json/version")
                return resp.status_code == 200
        except Exception:
            return False

    def supports(self, captcha_type: CaptchaType) -> bool:
        return captcha_type in self.SUPPORTED_TYPES
