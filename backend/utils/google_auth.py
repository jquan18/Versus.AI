"""
Google Auth Manager - Pre-login via Google to bypass CAPTCHA on sites like Exness.

Uses ONLY raw Chrome + CDP (DevTools Protocol). Zero browser-use / Playwright.

Flow:
1. User closes Chrome (profile is locked while Chrome runs)
2. Launch REAL Chrome with user's ACTUAL profile + remote debugging port
3. Browser already has Google login — Cloudflare lets it through
4. Extract ALL cookies via raw CDP WebSocket (Network.getAllCookies)
5. Save to backend/data/auth_cookies.json
6. At test time, inject cookies into each agent browser via CDP
"""
import asyncio
import json
import logging
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional

import aiohttp

from backend.config import get_settings
from backend.utils.chrome_launcher import find_chrome_binary, find_free_port, wait_for_port, find_chrome_user_data_dir

logger = logging.getLogger(__name__)

# Default paths
DATA_DIR = Path(__file__).parent.parent / "data"
DEFAULT_COOKIES_FILE = DATA_DIR / "auth_cookies.json"

# URL patterns indicating auth is still in progress
AUTH_IN_PROGRESS_PATTERNS = [
    "sign-up", "login", "signin", "sign-in",
    "challenge", "captcha", "accounts.google.com",
    "oauth", "authorize", "consent",
]

# URL patterns indicating auth is complete
AUTH_COMPLETE_PATTERNS = [
    "dashboard", "account", "trade",
    "my.exness.com/pa", "my.exness.com/accounts",
]


def _is_chrome_running() -> bool:
    """Check if any Chrome process is currently running."""
    try:
        if sys.platform == "win32":
            result = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq chrome.exe", "/NH"],
                capture_output=True, text=True, timeout=5,
            )
            return "chrome.exe" in result.stdout.lower()
        else:
            result = subprocess.run(
                ["pgrep", "-x", "chrome"],
                capture_output=True, timeout=5,
            )
            return result.returncode == 0
    except Exception:
        return False


# ── Raw CDP helpers (no browser-use, no Playwright) ──

async def _cdp_get_targets(port: int) -> List[Dict]:
    """GET /json from Chrome's HTTP debug endpoint — lists all targets (tabs)."""
    async with aiohttp.ClientSession() as session:
        async with session.get(f"http://127.0.0.1:{port}/json") as resp:
            return await resp.json()


async def _cdp_send(ws_url: str, method: str, params: Optional[Dict] = None) -> Dict:
    """Send a single CDP command over WebSocket and return the result."""
    async with aiohttp.ClientSession() as session:
        async with session.ws_connect(ws_url, max_msg_size=50 * 1024 * 1024) as ws:
            msg = {"id": 1, "method": method, "params": params or {}}
            await ws.send_json(msg)
            # Read responses until we get our result (id=1)
            while True:
                resp = await asyncio.wait_for(ws.receive_json(), timeout=10)
                if resp.get("id") == 1:
                    return resp.get("result", {})


async def _cdp_evaluate(ws_url: str, expression: str) -> Any:
    """Evaluate a JS expression in the page and return the result value."""
    result = await _cdp_send(ws_url, "Runtime.evaluate", {
        "expression": expression,
        "returnByValue": True,
    })
    return result.get("result", {}).get("value")


async def _cdp_get_all_cookies(ws_url: str) -> List[Dict]:
    """Get all cookies from the browser via CDP."""
    result = await _cdp_send(ws_url, "Network.getAllCookies")
    return result.get("cookies", [])


async def _cdp_get_page_url(ws_url: str) -> Optional[str]:
    """Get the current page URL via CDP."""
    try:
        return await _cdp_evaluate(ws_url, "window.location.href")
    except Exception:
        return None


async def _find_page_ws_url(port: int) -> Optional[str]:
    """Find the WebSocket URL of the first 'page' target."""
    try:
        targets = await _cdp_get_targets(port)
        for t in targets:
            if t.get("type") == "page":
                return t.get("webSocketDebuggerUrl")
    except Exception as e:
        logger.debug(f"Failed to get targets: {e}")
    return None


class GoogleAuthManager:
    """Manages Google authentication for CAPTCHA bypass via cookie injection.

    Uses raw Chrome subprocess + CDP protocol. Zero browser-use / Playwright.
    """

    def __init__(self):
        settings = get_settings()
        self.cookies_file = Path(settings.GOOGLE_AUTH_COOKIES_FILE) if settings.GOOGLE_AUTH_COOKIES_FILE else DEFAULT_COOKIES_FILE
        self.ttl_hours = settings.GOOGLE_AUTH_COOKIE_TTL_HOURS
        self._chrome_proc: Optional[subprocess.Popen] = None
        self._debug_port: Optional[int] = None
        self._ws_url: Optional[str] = None
        self._auth_complete = asyncio.Event()

    async def start_auth(self, url: str) -> None:
        """Launch REAL Chrome with the user's actual profile.

        IMPORTANT: Chrome must be closed first — it locks the profile directory.
        This launches Chrome with the user's real profile (already signed into
        Google), so Cloudflare sees a genuine authenticated browser.

        No browser-use. No Playwright. Just Chrome + CDP.

        Args:
            url: Target URL (e.g. https://my.exness.com/accounts/sign-up)

        Raises:
            RuntimeError: If Chrome is still running or Chrome binary not found
        """
        # Step 1: Check Chrome is not running (it locks the profile)
        if _is_chrome_running():
            raise RuntimeError(
                "Chrome is currently running. Please close ALL Chrome windows first, "
                "then retry. Chrome locks its profile directory — we need exclusive "
                "access to launch with your Google login state."
            )

        # Step 2: Find real Chrome binary
        chrome_path = find_chrome_binary()
        if not chrome_path:
            raise RuntimeError("Could not find Google Chrome. Please install it.")

        # Step 3: Find user's real profile
        user_data_dir = find_chrome_user_data_dir()
        if not user_data_dir:
            raise RuntimeError(
                "Could not find Chrome User Data directory. "
                "Expected at: %LOCALAPPDATA%\\Google\\Chrome\\User Data"
            )

        self._auth_complete.clear()

        # Step 4: Launch Chrome with real profile + debug port
        self._debug_port = find_free_port()
        args = [
            chrome_path,
            f"--remote-debugging-port={self._debug_port}",
            f"--user-data-dir={user_data_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            url,
        ]
        logger.info(f"Launching Chrome: port={self._debug_port}, profile={user_data_dir}")
        self._chrome_proc = subprocess.Popen(
            args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )

        # Step 5: Wait for debug port
        ready = await wait_for_port(self._debug_port)
        if not ready:
            logger.warning("Chrome debug port not ready after 15s — proceeding anyway")

        # Step 6: Find the page's WebSocket URL for CDP commands
        for _ in range(10):
            self._ws_url = await _find_page_ws_url(self._debug_port)
            if self._ws_url:
                break
            await asyncio.sleep(1)

        if self._ws_url:
            logger.info(f"Auth browser launched — connected via CDP: {self._ws_url}")
        else:
            logger.warning("Could not find page WebSocket URL — cookie extraction may fail")

    async def wait_for_completion(self, timeout: int = 180) -> bool:
        """Poll page URL to detect when authentication is complete.

        Auth is considered "done" when:
        - URL no longer matches auth-in-progress patterns, OR
        - URL matches auth-complete patterns, OR
        - Manual /complete endpoint was called

        Args:
            timeout: Max seconds to wait

        Returns:
            True if auth completed, False if timed out
        """
        if not self._debug_port:
            return False

        start = time.time()
        while time.time() - start < timeout:
            # Check if manually marked complete
            if self._auth_complete.is_set():
                logger.info("Auth marked complete via manual trigger")
                return True

            try:
                # Re-discover the page WS URL (tab may have navigated/changed)
                ws_url = await _find_page_ws_url(self._debug_port)
                if ws_url:
                    self._ws_url = ws_url
                    current_url = await _cdp_get_page_url(ws_url)
                    current_url_lower = (current_url or "").lower()

                    if current_url_lower:
                        # Check completion patterns
                        if any(p in current_url_lower for p in AUTH_COMPLETE_PATTERNS):
                            logger.info(f"Auth complete — URL matched: {current_url}")
                            return True

                        # Check if URL left all auth patterns
                        if not any(p in current_url_lower for p in AUTH_IN_PROGRESS_PATTERNS):
                            await asyncio.sleep(3)
                            current_url = await _cdp_get_page_url(ws_url)
                            current_url_lower = (current_url or "").lower()
                            if current_url_lower and not any(p in current_url_lower for p in AUTH_IN_PROGRESS_PATTERNS):
                                logger.info(f"Auth complete — URL left auth patterns: {current_url}")
                                return True
            except Exception as e:
                logger.debug(f"URL poll error: {e}")

            await asyncio.sleep(2)

        logger.warning(f"Auth timed out after {timeout}s")
        return False

    def mark_complete(self) -> None:
        """Manually mark authentication as complete (called by /complete endpoint)."""
        self._auth_complete.set()

    async def extract_cookies(self) -> List[Dict[str, Any]]:
        """Extract ALL cookies from Chrome via raw CDP WebSocket.

        Returns:
            List of cookie dicts from Network.getAllCookies
        """
        # Try to get a fresh WS URL
        if self._debug_port:
            ws_url = await _find_page_ws_url(self._debug_port)
            if ws_url:
                self._ws_url = ws_url

        if not self._ws_url:
            logger.error("No WebSocket URL — cannot extract cookies")
            return []

        try:
            cookies = await _cdp_get_all_cookies(self._ws_url)
            logger.info(f"Extracted {len(cookies)} cookies via raw CDP")
            return cookies
        except Exception as e:
            logger.error(f"Failed to extract cookies: {e}")
            return []

    def save_cookies(self, cookies: List[Dict[str, Any]]) -> None:
        """Save cookies to JSON file with timestamp."""
        self.cookies_file.parent.mkdir(parents=True, exist_ok=True)

        data = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "cookies_count": len(cookies),
            "cookies": cookies,
        }

        self.cookies_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
        logger.info(f"Saved {len(cookies)} cookies to {self.cookies_file}")

    @classmethod
    def load_cookies(cls) -> Optional[List[Dict[str, Any]]]:
        """Load cookies from file if they exist and are not expired."""
        settings = get_settings()
        cookies_file = Path(settings.GOOGLE_AUTH_COOKIES_FILE) if settings.GOOGLE_AUTH_COOKIES_FILE else DEFAULT_COOKIES_FILE
        ttl_hours = settings.GOOGLE_AUTH_COOKIE_TTL_HOURS

        if not cookies_file.exists():
            return None

        try:
            data = json.loads(cookies_file.read_text(encoding="utf-8"))
            timestamp_str = data.get("timestamp", "")
            if not timestamp_str:
                return None

            saved_at = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
            age_hours = (datetime.now(saved_at.tzinfo) - saved_at).total_seconds() / 3600
            if age_hours > ttl_hours:
                logger.info(f"Auth cookies expired ({age_hours:.1f}h > {ttl_hours}h TTL)")
                return None

            cookies = data.get("cookies", [])
            if cookies:
                logger.info(f"Loaded {len(cookies)} auth cookies ({age_hours:.1f}h old)")
                return cookies
        except Exception as e:
            logger.warning(f"Failed to load auth cookies: {e}")

        return None

    @classmethod
    def get_status(cls) -> Dict[str, Any]:
        """Get auth status (for GET /api/auth/status)."""
        settings = get_settings()
        cookies_file = Path(settings.GOOGLE_AUTH_COOKIES_FILE) if settings.GOOGLE_AUTH_COOKIES_FILE else DEFAULT_COOKIES_FILE

        if not cookies_file.exists():
            return {"authenticated": False, "cookies_count": 0, "age_hours": None}

        try:
            data = json.loads(cookies_file.read_text(encoding="utf-8"))
            timestamp_str = data.get("timestamp", "")
            cookies_count = data.get("cookies_count", 0)

            if not timestamp_str:
                return {"authenticated": False, "cookies_count": 0, "age_hours": None}

            saved_at = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
            age_hours = (datetime.now(saved_at.tzinfo) - saved_at).total_seconds() / 3600
            ttl_hours = settings.GOOGLE_AUTH_COOKIE_TTL_HOURS
            is_valid = age_hours <= ttl_hours

            return {
                "authenticated": is_valid and cookies_count > 0,
                "cookies_count": cookies_count,
                "age_hours": round(age_hours, 2),
            }
        except Exception as e:
            logger.warning(f"Failed to read auth status: {e}")
            return {"authenticated": False, "cookies_count": 0, "age_hours": None}

    async def close(self) -> None:
        """Kill the Chrome subprocess."""
        if self._chrome_proc:
            try:
                self._chrome_proc.terminate()
                self._chrome_proc.wait(timeout=5)
            except Exception:
                try:
                    self._chrome_proc.kill()
                except Exception:
                    pass
            finally:
                self._chrome_proc = None
            logger.info("Auth Chrome process closed")
        self._ws_url = None
        self._debug_port = None
