import time
import httpx
from typing import Optional
from ..base_provider import BaseCaptchaProvider
from ..models import (
    CaptchaChallenge, CaptchaSolution, CaptchaType, CaptchaProviderName
)


class FlareSolverrProvider(BaseCaptchaProvider):
    """
    FlareSolverr provider for Cloudflare Turnstile/Challenge bypass.

    Uses FlareSolverr's Docker container to automatically solve Cloudflare
    challenges via a headless browser, returning session cookies.
    """

    SUPPORTED_TYPES = {
        CaptchaType.CLOUDFLARE_TURNSTILE,
        CaptchaType.CLOUDFLARE_CHALLENGE,
    }

    def __init__(self, api_url: str = "http://localhost:8191/v1", timeout_ms: int = 60000):
        super().__init__(CaptchaProviderName.FLARESOLVERR)
        self.api_url = api_url
        self.timeout_ms = timeout_ms
        self._session_id: Optional[str] = None

    async def solve(self, challenge: CaptchaChallenge, timeout: int = 120) -> CaptchaSolution:
        """Solve Cloudflare challenge via FlareSolverr."""
        start_time = time.time()
        try:
            async with httpx.AsyncClient(timeout=timeout + 10) as client:
                # Create session if needed
                if not self._session_id:
                    await self._create_session(client)

                # Request solve
                payload = {
                    "cmd": "request.get",
                    "url": challenge.site_url,
                    "maxTimeout": min(self.timeout_ms, timeout * 1000),
                }
                if self._session_id:
                    payload["session"] = self._session_id

                response = await client.post(self.api_url, json=payload)
                data = response.json()

                solve_time = time.time() - start_time

                if data.get("status") == "ok":
                    solution = data.get("solution", {})
                    cookies = solution.get("cookies", [])
                    user_agent = solution.get("userAgent", "")

                    result = CaptchaSolution(
                        success=True,
                        provider_used=self.name,
                        captcha_type=challenge.captcha_type,
                        cookies=cookies,
                        user_agent=user_agent,
                        solve_time_seconds=solve_time,
                        cost_usd=0.0,  # Free, self-hosted
                    )
                else:
                    result = CaptchaSolution(
                        success=False,
                        provider_used=self.name,
                        captcha_type=challenge.captcha_type,
                        error=data.get("message", "Unknown FlareSolverr error"),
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

    async def _create_session(self, client: httpx.AsyncClient) -> None:
        """Create a persistent FlareSolverr session."""
        try:
            resp = await client.post(self.api_url, json={
                "cmd": "sessions.create"
            })
            data = resp.json()
            if data.get("status") == "ok":
                self._session_id = data.get("session")
                self.logger.info(f"FlareSolverr session created: {self._session_id}")
        except Exception as e:
            self.logger.warning(f"Failed to create FlareSolverr session: {e}")

    async def check_health(self) -> bool:
        """Check FlareSolverr health."""
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.post(self.api_url, json={"cmd": "sessions.list"})
                return resp.json().get("status") == "ok"
        except Exception:
            return False

    def supports(self, captcha_type: CaptchaType) -> bool:
        return captcha_type in self.SUPPORTED_TYPES
