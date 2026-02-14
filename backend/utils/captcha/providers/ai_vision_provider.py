import time
import base64
from typing import Optional
from ..base_provider import BaseCaptchaProvider
from ..models import (
    CaptchaChallenge, CaptchaSolution, CaptchaType, CaptchaProviderName
)

from backend.utils.openai_compat import token_limit_kwargs


class AIVisionProvider(BaseCaptchaProvider):
    """
    AI Vision provider using LLMs (OpenAI vision-capable models) for image CAPTCHAs.

    Last-resort provider. Uses the existing LLMFactory infrastructure
    to solve image-based CAPTCHAs via vision models.
    """

    SUPPORTED_TYPES = {
        CaptchaType.IMAGE_CAPTCHA,
        CaptchaType.RECAPTCHA_V2,  # Can attempt image grid selection
    }

    def __init__(self, llm_client=None):
        """
        Args:
            llm_client: An AsyncOpenAI-compatible client (from existing LLMFactory)
        """
        super().__init__(CaptchaProviderName.AI_VISION)
        self.llm_client = llm_client

    async def solve(self, challenge: CaptchaChallenge, timeout: int = 60) -> CaptchaSolution:
        """Solve image CAPTCHA using vision LLM."""
        start_time = time.time()
        if not self.llm_client or not challenge.screenshot_b64:
            result = CaptchaSolution(
                success=False,
                provider_used=self.name,
                captcha_type=challenge.captcha_type,
                error="No LLM client or screenshot available",
                solve_time_seconds=0.0,
                cost_usd=0.0,
            )
            self.record_attempt(result)
            return result

        try:
            # Build prompt based on CAPTCHA type
            if challenge.captcha_type == CaptchaType.IMAGE_CAPTCHA:
                prompt = (
                    "Look at this CAPTCHA image and tell me exactly what text "
                    "or characters are shown. Return ONLY the text, nothing else."
                )
            else:
                prompt = (
                    "This is a reCAPTCHA image grid. Describe what you see "
                    "and identify which squares match the target category."
                )

            # Prepare image for API
            img_data = challenge.screenshot_b64
            if ";base64," in img_data:
                img_data = img_data.split(";base64,", 1)[1]

            response = await self.llm_client.chat.completions.create(
                model="gpt-4o",
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {
                            "url": f"data:image/png;base64,{img_data}"
                        }},
                    ],
                }],
                temperature=0.1,
                **token_limit_kwargs("gpt-4o", 100),
            )

            answer = response.choices[0].message.content.strip()
            solve_time = time.time() - start_time

            # Estimate cost (GPT-4V ~$0.01 per image)
            result = CaptchaSolution(
                success=True,
                provider_used=self.name,
                captcha_type=challenge.captcha_type,
                token=answer,  # The solved text
                solve_time_seconds=solve_time,
                cost_usd=0.01,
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
        return self.llm_client is not None

    def supports(self, captcha_type: CaptchaType) -> bool:
        return captcha_type in self.SUPPORTED_TYPES
