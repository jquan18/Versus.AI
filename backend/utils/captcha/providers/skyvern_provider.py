"""
Skyvern Cloud Provider — Uses Skyvern's cloud API for CAPTCHA solving.

Skyvern's CAPTCHA solving is cloud-only (not available in self-hosted).
Requires a Skyvern API key from https://app.skyvern.com.

Pricing tiers:
- Hobby: $29/mo (basic CAPTCHA solving)
- Professional: $149/mo (advanced CAPTCHA with higher limits)

This provider wraps Skyvern's task API to navigate to a URL and solve
any CAPTCHAs encountered, returning cookies for the agent to use.
"""
import time
import asyncio
import logging
import httpx
from typing import Optional
from ..base_provider import BaseCaptchaProvider
from ..models import (
    CaptchaChallenge, CaptchaSolution, CaptchaType, CaptchaProviderName
)

logger = logging.getLogger(__name__)


class SkyvernProvider(BaseCaptchaProvider):
    """
    Skyvern Cloud API provider for CAPTCHA solving.

    Uses Skyvern's cloud infrastructure which has built-in CAPTCHA solving
    capabilities. Works by creating a Skyvern task that navigates to the
    target URL, solves CAPTCHAs, and returns session data.
    """

    SUPPORTED_TYPES = {
        CaptchaType.CLOUDFLARE_TURNSTILE,
        CaptchaType.CLOUDFLARE_CHALLENGE,
        CaptchaType.RECAPTCHA_V2,
        CaptchaType.RECAPTCHA_V3,
        CaptchaType.HCAPTCHA,
    }

    # Approximate cost per solve (Skyvern charges per task, not per solve)
    COST_PER_SOLVE = 0.05  # ~$0.05 per task execution

    def __init__(
        self,
        api_key: str,
        api_url: str = "https://api.skyvern.com/api/v1",
    ):
        super().__init__(CaptchaProviderName.SKYVERN)
        self.api_key = api_key
        self.api_url = api_url.rstrip("/")

    async def solve(self, challenge: CaptchaChallenge, timeout: int = 120) -> CaptchaSolution:
        """
        Solve CAPTCHA via Skyvern Cloud API.

        Creates a Skyvern task to navigate to the URL and solve CAPTCHAs,
        then extracts cookies from the completed task.
        """
        start_time = time.time()

        try:
            headers = {
                "x-api-key": self.api_key,
                "Content-Type": "application/json",
            }

            # Create a Skyvern task to navigate and solve CAPTCHA
            task_payload = {
                "url": challenge.site_url,
                "navigation_goal": "Navigate to the page and solve any CAPTCHAs or security challenges. Once past any challenges, confirm the page has loaded.",
                "max_steps_override": 5,
                "totp_verification_url": None,
                "totp_identifier": None,
            }

            async with httpx.AsyncClient(timeout=timeout + 10) as client:
                # Create task
                resp = await client.post(
                    f"{self.api_url}/tasks",
                    json=task_payload,
                    headers=headers,
                )

                if resp.status_code not in (200, 201):
                    result = CaptchaSolution(
                        success=False,
                        provider_used=self.name,
                        captcha_type=challenge.captcha_type,
                        error=f"Skyvern task creation failed: {resp.status_code} {resp.text[:200]}",
                        solve_time_seconds=time.time() - start_time,
                        cost_usd=0.0,
                    )
                    self.record_attempt(result)
                    return result

                task_data = resp.json()
                task_id = task_data.get("task_id")

                if not task_id:
                    result = CaptchaSolution(
                        success=False,
                        provider_used=self.name,
                        captcha_type=challenge.captcha_type,
                        error="Skyvern returned no task_id",
                        solve_time_seconds=time.time() - start_time,
                        cost_usd=0.0,
                    )
                    self.record_attempt(result)
                    return result

                logger.info(f"Skyvern task created: {task_id}")

                # Poll for task completion
                for _ in range(timeout // 5):
                    await asyncio.sleep(5)

                    resp = await client.get(
                        f"{self.api_url}/tasks/{task_id}",
                        headers=headers,
                    )

                    if resp.status_code != 200:
                        continue

                    task_status = resp.json()
                    status = task_status.get("status", "")

                    if status == "completed":
                        # Extract cookies from the task result
                        cookies = task_status.get("extracted_information", {}).get("cookies", [])
                        result = CaptchaSolution(
                            success=True,
                            provider_used=self.name,
                            captcha_type=challenge.captcha_type,
                            cookies=cookies if cookies else None,
                            solve_time_seconds=time.time() - start_time,
                            cost_usd=self.COST_PER_SOLVE,
                        )
                        self.record_attempt(result)
                        return result

                    if status in ("failed", "terminated"):
                        error_msg = task_status.get("failure_reason", "Task failed")
                        result = CaptchaSolution(
                            success=False,
                            provider_used=self.name,
                            captcha_type=challenge.captcha_type,
                            error=f"Skyvern task {status}: {error_msg}",
                            solve_time_seconds=time.time() - start_time,
                            cost_usd=self.COST_PER_SOLVE,  # Still charged
                        )
                        self.record_attempt(result)
                        return result

                # Timeout
                result = CaptchaSolution(
                    success=False,
                    provider_used=self.name,
                    captcha_type=challenge.captcha_type,
                    error="Skyvern task timeout",
                    solve_time_seconds=time.time() - start_time,
                    cost_usd=self.COST_PER_SOLVE,
                )
                self.record_attempt(result)
                return result

        except Exception as e:
            result = CaptchaSolution(
                success=False,
                provider_used=self.name,
                captcha_type=challenge.captcha_type,
                error=str(e),
                solve_time_seconds=time.time() - start_time,
                cost_usd=0.0,
            )
            self.record_attempt(result)
            return result

    async def check_health(self) -> bool:
        """Check if Skyvern API is accessible."""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    f"{self.api_url}/health",
                    headers={"x-api-key": self.api_key},
                )
                return resp.status_code == 200
        except Exception:
            return False

    def supports(self, captcha_type: CaptchaType) -> bool:
        return captcha_type in self.SUPPORTED_TYPES
