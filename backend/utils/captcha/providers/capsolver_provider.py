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

# Balance thresholds for alerts
BALANCE_WARNING_THRESHOLD = 2.00  # Log warning below this
BALANCE_CRITICAL_THRESHOLD = 1.00  # Broadcast alert below this


class CapSolverProvider(BaseCaptchaProvider):
    """
    CapSolver.com paid API provider.

    Supports all CAPTCHA types. Cheapest paid option at ~$0.8/1000 solves.
    Used as fallback when self-hosted solutions fail.
    """

    SUPPORTED_TYPES = {
        CaptchaType.CLOUDFLARE_TURNSTILE,
        CaptchaType.CLOUDFLARE_CHALLENGE,  # Most CF challenges are Turnstile under the hood
        CaptchaType.RECAPTCHA_V2,
        CaptchaType.RECAPTCHA_V3,
        CaptchaType.HCAPTCHA,
        CaptchaType.IMAGE_CAPTCHA,
        CaptchaType.SLIDER_PUZZLE,
    }

    # Cost per solve in USD (approximate)
    COST_PER_SOLVE = {
        CaptchaType.CLOUDFLARE_TURNSTILE: 0.001,
        CaptchaType.CLOUDFLARE_CHALLENGE: 0.001,
        CaptchaType.RECAPTCHA_V2: 0.001,
        CaptchaType.RECAPTCHA_V3: 0.001,
        CaptchaType.HCAPTCHA: 0.001,
        CaptchaType.IMAGE_CAPTCHA: 0.0008,
        CaptchaType.SLIDER_PUZZLE: 0.001,
    }

    TASK_TYPE_MAP = {
        CaptchaType.CLOUDFLARE_TURNSTILE: "AntiTurnstileTaskProxyLess",
        CaptchaType.CLOUDFLARE_CHALLENGE: "AntiTurnstileTaskProxyLess",  # CF challenges use Turnstile
        CaptchaType.RECAPTCHA_V2: "ReCaptchaV2TaskProxyLess",
        CaptchaType.RECAPTCHA_V3: "ReCaptchaV3TaskProxyLess",
        CaptchaType.HCAPTCHA: "HCaptchaTaskProxyLess",
        CaptchaType.IMAGE_CAPTCHA: "ImageToTextTask",
    }

    # Turnstile solves much faster than other types
    FAST_POLL_TYPES = {CaptchaType.CLOUDFLARE_TURNSTILE, CaptchaType.CLOUDFLARE_CHALLENGE}

    def __init__(self, api_key: str, api_url: str = "https://api.capsolver.com"):
        super().__init__(CaptchaProviderName.CAPSOLVER)
        self.api_key = api_key
        self.api_url = api_url
        self._last_balance: Optional[float] = None

    async def get_balance(self) -> Optional[float]:
        """
        Get current CapSolver account balance.

        Returns:
            Balance in USD, or None if request fails
        """
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.post(f"{self.api_url}/getBalance", json={
                    "clientKey": self.api_key,
                })
                data = resp.json()
                if data.get("errorId", 1) == 0:
                    balance = data.get("balance", 0)
                    self._last_balance = balance
                    self._check_balance_thresholds(balance)
                    return balance
        except Exception as e:
            logger.debug(f"Failed to get CapSolver balance: {e}")
        return self._last_balance

    def _check_balance_thresholds(self, balance: float) -> None:
        """Log warnings for low balance."""
        if balance < BALANCE_CRITICAL_THRESHOLD:
            logger.critical(
                f"CapSolver balance CRITICAL: ${balance:.2f} — "
                f"solves will fail soon! Top up at https://dashboard.capsolver.com"
            )
        elif balance < BALANCE_WARNING_THRESHOLD:
            logger.warning(
                f"CapSolver balance LOW: ${balance:.2f} — "
                f"consider topping up at https://dashboard.capsolver.com"
            )

    async def solve(self, challenge: CaptchaChallenge, timeout: int = 120) -> CaptchaSolution:
        """Solve CAPTCHA via CapSolver API."""
        start_time = time.time()
        try:
            task_type = self.TASK_TYPE_MAP.get(challenge.captcha_type)
            if not task_type:
                return CaptchaSolution(
                    success=False,
                    provider_used=self.name,
                    captcha_type=challenge.captcha_type,
                    error=f"Unsupported type for CapSolver: {challenge.captcha_type}",
                    cost_usd=0.0,
                )

            # Build task payload
            task = {"type": task_type, "websiteURL": challenge.site_url}
            if challenge.site_key:
                task["websiteKey"] = challenge.site_key

            # Add metadata for Turnstile (action, cdata) if available
            if challenge.metadata:
                if challenge.captcha_type in (CaptchaType.CLOUDFLARE_TURNSTILE, CaptchaType.CLOUDFLARE_CHALLENGE):
                    metadata = {}
                    if challenge.metadata.get("action"):
                        metadata["action"] = challenge.metadata["action"]
                    if challenge.metadata.get("cdata"):
                        metadata["cdata"] = challenge.metadata["cdata"]
                    if metadata:
                        task["metadata"] = metadata
                elif challenge.captcha_type == CaptchaType.RECAPTCHA_V3:
                    # reCAPTCHA v3 supports action parameter
                    if challenge.metadata.get("action"):
                        task["pageAction"] = challenge.metadata["action"]

            if challenge.captcha_type == CaptchaType.IMAGE_CAPTCHA and challenge.screenshot_b64:
                # Strip data URI prefix for image tasks
                img = challenge.screenshot_b64
                if ";base64," in img:
                    img = img.split(";base64,", 1)[1]
                task["body"] = img

            # Use faster polling for Turnstile (typically solves in 1-3s)
            is_fast_type = challenge.captcha_type in self.FAST_POLL_TYPES
            poll_interval = 1 if is_fast_type else 2

            async with httpx.AsyncClient(timeout=timeout + 10) as client:
                # Create task
                resp = await client.post(f"{self.api_url}/createTask", json={
                    "clientKey": self.api_key,
                    "task": task,
                })
                data = resp.json()

                if data.get("errorId", 0) != 0:
                    return CaptchaSolution(
                        success=False,
                        provider_used=self.name,
                        captcha_type=challenge.captcha_type,
                        error=data.get("errorDescription", "CapSolver create task error"),
                        solve_time_seconds=time.time() - start_time,
                        cost_usd=0.0,
                    )

                task_id = data.get("taskId")

                # Poll for result with adaptive interval
                max_polls = timeout // poll_interval
                for _ in range(max_polls):
                    await asyncio.sleep(poll_interval)
                    resp = await client.post(f"{self.api_url}/getTaskResult", json={
                        "clientKey": self.api_key,
                        "taskId": task_id,
                    })
                    result_data = resp.json()
                    status = result_data.get("status")

                    if status == "ready":
                        solution = result_data.get("solution", {})
                        token = (
                            solution.get("gRecaptchaResponse")
                            or solution.get("token")
                            or solution.get("text")  # For image CAPTCHAs
                        )
                        cost = self.COST_PER_SOLVE.get(challenge.captcha_type, 0.001)
                        result = CaptchaSolution(
                            success=True,
                            provider_used=self.name,
                            captcha_type=challenge.captcha_type,
                            token=token,
                            solve_time_seconds=time.time() - start_time,
                            cost_usd=cost,
                        )
                        self.record_attempt(result)
                        # Check balance after successful solve
                        asyncio.create_task(self._check_balance_after_solve())
                        return result

                    if status == "failed":
                        result = CaptchaSolution(
                            success=False,
                            provider_used=self.name,
                            captcha_type=challenge.captcha_type,
                            error=result_data.get("errorDescription", "Solve failed"),
                            solve_time_seconds=time.time() - start_time,
                            cost_usd=0.0,
                        )
                        self.record_attempt(result)
                        return result

                # Timeout
                result = CaptchaSolution(
                    success=False,
                    provider_used=self.name,
                    captcha_type=challenge.captcha_type,
                    error="CapSolver timeout",
                    solve_time_seconds=time.time() - start_time,
                    cost_usd=0.0,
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

    async def _check_balance_after_solve(self) -> None:
        """Background task to check balance after a solve."""
        try:
            await self.get_balance()
        except Exception:
            pass

    async def check_health(self) -> bool:
        """Check CapSolver API balance."""
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.post(f"{self.api_url}/getBalance", json={
                    "clientKey": self.api_key,
                })
                data = resp.json()
                if data.get("errorId", 1) == 0:
                    balance = data.get("balance", 0)
                    self._last_balance = balance
                    self._check_balance_thresholds(balance)
                    return balance > 0
                return False
        except Exception:
            return False

    def supports(self, captcha_type: CaptchaType) -> bool:
        return captcha_type in self.SUPPORTED_TYPES
