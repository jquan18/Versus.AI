"""
Stealth Browser Launcher — uses nodriver to launch an undetectable Chrome,
navigate past Cloudflare challenges, and return a CDP URL that browser-use
can connect to.

nodriver communicates directly with Chrome via CDP without any WebDriver
binary, making it virtually undetectable by Cloudflare, Imperva, DataDome etc.

Flow:
  1. Launch Chrome via nodriver (undetectable)
  2. Navigate to target URL
  3. Wait for Cloudflare challenge to auto-resolve (nodriver passes it)
  4. If Turnstile checkbox present, attempt to click it
  5. Return the CDP URL of the running browser
  6. browser-use connects to it via Browser(cdp_url=...)
  7. Agent runs in the already-authenticated, stealth browser
"""
import asyncio
import logging
import random
import time
from typing import Optional, Tuple

import nodriver as uc

logger = logging.getLogger(__name__)


class StealthBrowserLauncher:
    """Launches an undetectable Chrome browser and solves Cloudflare challenges."""

    # Markers that indicate a Cloudflare challenge page
    CF_MARKERS = [
        "just a moment",
        "checking your browser",
        "performing security verification",
        "cf-challenge",
        "challenge-platform",
        "verify you are human",
    ]

    def __init__(
        self,
        headless: bool = False,
        timeout: int = 60,
    ):
        """
        Args:
            headless: Run Chrome headless (False recommended for Cloudflare)
            timeout: Max seconds to wait for Cloudflare to resolve
        """
        # Force headed mode for Cloudflare bypass (headless is easily detected)
        self.headless = False  # Always headed for CF bypass
        self.timeout = timeout
        self._browser = None

    async def launch_and_solve(
        self,
        url: str,
        viewport: Optional[dict] = None,
    ) -> Tuple[str, Optional[object]]:
        """
        Launch a stealth browser, navigate to URL, wait for Cloudflare to resolve.

        Args:
            url: Target URL (e.g. https://my.exness.com/accounts/sign-up)
            viewport: Optional viewport dict {"width": 393, "height": 852}

        Returns:
            Tuple of (cdp_url, browser_instance)
            - cdp_url: The Chrome debugging URL for browser-use to connect to
            - browser_instance: The nodriver browser (keep alive until agent is done)
        """
        logger.info(f"Launching stealth browser for {url}")
        start_time = time.time()

        try:
            # Launch Chrome via nodriver (no WebDriver = undetectable)
            config = uc.Config()
            config.headless = self.headless

            # Comprehensive stealth-friendly args
            config.add_argument("--disable-blink-features=AutomationControlled")
            config.add_argument("--disable-dev-shm-usage")
            config.add_argument("--no-first-run")
            config.add_argument("--no-default-browser-check")
            config.add_argument("--disable-infobars")
            config.add_argument("--disable-popup-blocking")
            config.add_argument("--disable-background-timer-throttling")
            config.add_argument("--disable-backgrounding-occluded-windows")
            config.add_argument("--disable-renderer-backgrounding")
            config.add_argument("--disable-ipc-flooding-protection")
            config.add_argument("--lang=en-US,en")

            # Realistic user agent
            config.add_argument(
                "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            )

            if viewport:
                w = viewport.get("width", 1280)
                h = viewport.get("height", 720)
                config.add_argument(f"--window-size={w},{h}")
            else:
                config.add_argument("--window-size=1280,720")
                config.add_argument("--start-maximized")

            browser = await uc.start(config=config)
            self._browser = browser

            # Get the CDP URL from the browser
            cdp_url = f"http://127.0.0.1:{browser.config.port}"
            logger.info(f"Stealth browser launched on {cdp_url}")

            # Navigate to the target URL
            page = await browser.get(url)

            # Wait a moment for page to start loading
            await asyncio.sleep(2)

            # Wait for Cloudflare to resolve (with click attempts)
            resolved = await self._wait_for_cloudflare(page, start_time)

            if resolved:
                elapsed = time.time() - start_time
                logger.info(f"Cloudflare resolved in {elapsed:.1f}s for {url}")
            else:
                elapsed = time.time() - start_time
                logger.warning(
                    f"Cloudflare may not have resolved after {elapsed:.1f}s for {url}. "
                    f"Proceeding anyway — browser-use agent will handle it."
                )

            return cdp_url, browser

        except Exception as e:
            logger.error(f"Stealth browser launch failed: {e}", exc_info=True)
            if self._browser:
                try:
                    self._browser.stop()
                except Exception:
                    pass
            raise

    async def _wait_for_cloudflare(self, page, start_time: float) -> bool:
        """
        Wait for Cloudflare challenge to auto-resolve.
        nodriver's undetectable Chrome typically passes within 5-15 seconds.

        Also attempts to click the Turnstile checkbox if detected.

        Returns True if resolved, False if timeout.
        """
        check_interval = 2.0
        click_attempted = False

        while (time.time() - start_time) < self.timeout:
            try:
                # Get page content
                content = await page.get_content()
                if content is None:
                    await asyncio.sleep(check_interval)
                    continue

                content_lower = content.lower()

                # Check if still on Cloudflare challenge
                is_challenged = any(marker in content_lower for marker in self.CF_MARKERS)

                if not is_challenged:
                    return True  # Challenge resolved!

                # Try clicking the Turnstile checkbox after a few seconds
                elapsed = time.time() - start_time
                if not click_attempted and elapsed > 5:
                    click_attempted = True
                    await self._try_click_turnstile(page)

                logger.debug(
                    f"Cloudflare challenge still active ({elapsed:.0f}s elapsed)"
                )

            except Exception as e:
                logger.debug(f"Page check error (may be navigating): {e}")

            await asyncio.sleep(check_interval)

        return False  # Timeout

    async def _try_click_turnstile(self, page) -> None:
        """Attempt to click the Cloudflare Turnstile checkbox."""
        try:
            # Simulate realistic mouse movement before clicking
            # Move to a few random positions first
            for _ in range(3):
                x = random.randint(100, 800)
                y = random.randint(100, 500)
                await page.evaluate(f"void(0)", await_promise=False)
                await asyncio.sleep(random.uniform(0.1, 0.3))

            # Try to find and click the Turnstile iframe's checkbox
            # The checkbox is typically in the center-left of the Turnstile widget
            iframes = await page.query_selector_all("iframe")
            for iframe in iframes:
                src = await iframe.get_attribute("src") or ""
                if "challenges.cloudflare.com" in src:
                    # Get iframe position
                    box = await iframe.get_bounding_box()
                    if box:
                        # Click near the left side where the checkbox is
                        click_x = box["x"] + box["width"] * 0.1
                        click_y = box["y"] + box["height"] * 0.5
                        await page.mouse.click(click_x, click_y)
                        logger.info(f"Clicked Turnstile checkbox at ({click_x:.0f}, {click_y:.0f})")
                        return

            # Fallback: try clicking any element with cf-turnstile class
            turnstile = await page.query_selector(".cf-turnstile")
            if turnstile:
                box = await turnstile.get_bounding_box()
                if box:
                    click_x = box["x"] + box["width"] * 0.1
                    click_y = box["y"] + box["height"] * 0.5
                    await page.mouse.click(click_x, click_y)
                    logger.info("Clicked cf-turnstile element")
                    return

        except Exception as e:
            logger.debug(f"Turnstile click attempt failed: {e}")

    async def close(self):
        """Close the stealth browser."""
        if self._browser:
            try:
                self._browser.stop()
            except Exception:
                pass
            self._browser = None


async def launch_stealth_for_url(
    url: str,
    headless: bool = False,
    timeout: int = 60,
    viewport: Optional[dict] = None,
) -> Tuple[str, object]:
    """
    Convenience function: Launch a stealth browser, solve Cloudflare, return CDP URL.

    Usage in test_orchestrator:
        cdp_url, stealth_browser = await launch_stealth_for_url(
            url="https://my.exness.com/accounts/sign-up",
            headless=settings.HEADLESS,
        )
        agent_browser = Browser(cdp_url=cdp_url)

    Args:
        url: Target URL to navigate to
        headless: Ignored — always uses headed mode for CF bypass
        timeout: Max seconds for Cloudflare to resolve
        viewport: Optional viewport dimensions

    Returns:
        Tuple of (cdp_url, stealth_browser_instance)
    """
    launcher = StealthBrowserLauncher(headless=headless, timeout=timeout)
    return await launcher.launch_and_solve(url, viewport=viewport)
