import time
import asyncio
import httpx
from typing import Optional
from ..base_provider import BaseCaptchaProvider
from ..models import (
    CaptchaChallenge, CaptchaSolution, CaptchaType, CaptchaProviderName
)


class TwoCaptchaProvider(BaseCaptchaProvider):
    """
    2Captcha.com paid API provider.

    Supports all CAPTCHA types. More expensive than CapSolver (~$3/1000).
    Used as redundant fallback.
    """

    SUPPORTED_TYPES = {
        CaptchaType.CLOUDFLARE_TURNSTILE,
        CaptchaType.CLOUDFLARE_CHALLENGE,  # Handle as Turnstile (most CF challenges use it)
        CaptchaType.RECAPTCHA_V2,
        CaptchaType.RECAPTCHA_V3,
        CaptchaType.HCAPTCHA,
        CaptchaType.IMAGE_CAPTCHA,
    }

    COST_PER_SOLVE = 0.003  # $3 per 1000

    def __init__(self, api_key: str):
        super().__init__(CaptchaProviderName.TWO_CAPTCHA)
        self.api_key = api_key
        self.in_url = "https://2captcha.com/in.php"
        self.res_url = "https://2captcha.com/res.php"

    async def solve(self, challenge: CaptchaChallenge, timeout: int = 120) -> CaptchaSolution:
        """Solve CAPTCHA via 2Captcha API."""
        start_time = time.time()
        try:
            # Build request params
            params = {
                "key": self.api_key,
                "json": 1,
                "pageurl": challenge.site_url,
            }

            # Map CAPTCHA type to 2Captcha method
            if challenge.captcha_type == CaptchaType.RECAPTCHA_V2:
                params["method"] = "userrecaptcha"
                params["googlekey"] = challenge.site_key or ""
            elif challenge.captcha_type == CaptchaType.RECAPTCHA_V3:
                params["method"] = "userrecaptcha"
                params["version"] = "v3"
                params["googlekey"] = challenge.site_key or ""
            elif challenge.captcha_type == CaptchaType.HCAPTCHA:
                params["method"] = "hcaptcha"
                params["sitekey"] = challenge.site_key or ""
            elif challenge.captcha_type in (CaptchaType.CLOUDFLARE_TURNSTILE, CaptchaType.CLOUDFLARE_CHALLENGE):
                params["method"] = "turnstile"
                params["sitekey"] = challenge.site_key or ""
            elif challenge.captcha_type == CaptchaType.IMAGE_CAPTCHA and challenge.screenshot_b64:
                params["method"] = "base64"
                img = challenge.screenshot_b64
                if ";base64," in img:
                    img = img.split(";base64,", 1)[1]
                params["body"] = img
            else:
                return CaptchaSolution(
                    success=False,
                    provider_used=self.name,
                    captcha_type=challenge.captcha_type,
                    error=f"Unsupported type for 2Captcha: {challenge.captcha_type}",
                    cost_usd=0.0,
                )

            async with httpx.AsyncClient(timeout=timeout + 10) as client:
                # Submit CAPTCHA
                resp = await client.get(self.in_url, params=params)
                data = resp.json()

                if data.get("status") != 1:
                    return CaptchaSolution(
                        success=False,
                        provider_used=self.name,
                        captcha_type=challenge.captcha_type,
                        error=data.get("request", "2Captcha submission error"),
                        solve_time_seconds=time.time() - start_time,
                        cost_usd=0.0,
                    )

                captcha_id = data.get("request")

                # Poll for result — initial 8s delay for human queue, then 3s polls
                await asyncio.sleep(8)
                for _ in range(timeout // 3):
                    await asyncio.sleep(3)
                    resp = await client.get(self.res_url, params={
                        "key": self.api_key,
                        "action": "get",
                        "id": captcha_id,
                        "json": 1,
                    })
                    result_data = resp.json()

                    if result_data.get("status") == 1:
                        token = result_data.get("request")
                        result = CaptchaSolution(
                            success=True,
                            provider_used=self.name,
                            captcha_type=challenge.captcha_type,
                            token=token,
                            solve_time_seconds=time.time() - start_time,
                            cost_usd=self.COST_PER_SOLVE,
                        )
                        self.record_attempt(result)
                        return result

                    if result_data.get("request") != "CAPCHA_NOT_READY":
                        # Error
                        result = CaptchaSolution(
                            success=False,
                            provider_used=self.name,
                            captcha_type=challenge.captcha_type,
                            error=result_data.get("request", "2Captcha solve failed"),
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
                    error="2Captcha timeout",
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

    async def check_health(self) -> bool:
        """Check 2Captcha balance."""
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(self.res_url, params={
                    "key": self.api_key,
                    "action": "getbalance",
                    "json": 1,
                })
                data = resp.json()
                return data.get("status") == 1 and float(data.get("request", 0)) > 0
        except Exception:
            return False

    def supports(self, captcha_type: CaptchaType) -> bool:
        return captcha_type in self.SUPPORTED_TYPES
