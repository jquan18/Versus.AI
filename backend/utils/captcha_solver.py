"""
CAPTCHA Solver - AI-powered CAPTCHA bypass for automated testing.

Based on: https://github.com/aydinnyunus/ai-captcha-bypass
Adapted for browser-use/Playwright integration.

Supports:
- Cloudflare "Verify you are human" challenges
- reCAPTCHA v2 image selection
- Text-based CAPTCHAs
- Slider puzzles

Ethical Use Only: For testing your own applications or authorized security testing.
"""
import base64
import os
import re
import logging
from typing import Optional, Tuple
from openai import AsyncOpenAI

logger = logging.getLogger(__name__)


class CaptchaSolver:
    """AI-powered CAPTCHA solver using OpenAI GPT-4o or Google Gemini."""

    def __init__(self, provider: str = "openai", api_key: Optional[str] = None):
        """
        Initialize CAPTCHA solver.

        Args:
            provider: "openai" or "gemini"
            api_key: API key for the provider (uses env var if not provided)
        """
        self.provider = provider

        if provider == "openai":
            # Try MAYNOR_API_KEY first (OpenAI-compatible proxy), then OPENAI_API_KEY
            api_key = api_key or os.getenv("MAYNOR_API_KEY") or os.getenv("OPENAI_API_KEY")
            base_url = os.getenv("MAYNOR_BASE_URL")  # Use proxy if available

            if not api_key:
                raise ValueError("OpenAI API key required. Set MAYNOR_API_KEY or OPENAI_API_KEY env var.")

            # Initialize with proxy URL if available, otherwise use default OpenAI
            if base_url:
                self.client = AsyncOpenAI(api_key=api_key, base_url=base_url)
                logger.info(f"CAPTCHA solver using MAYNOR proxy: {base_url}")
            else:
                self.client = AsyncOpenAI(api_key=api_key)
                logger.info("CAPTCHA solver using direct OpenAI API")

            self.model = "gpt-4o"
        elif provider == "gemini":
            # TODO: Add Gemini support if needed
            raise NotImplementedError("Gemini support coming soon")
        else:
            raise ValueError(f"Unknown provider: {provider}")

    async def detect_captcha(self, screenshot_base64: str) -> Optional[str]:
        """
        Detect if the screenshot contains a CAPTCHA challenge.

        Args:
            screenshot_base64: Base64-encoded screenshot

        Returns:
            CAPTCHA type ("cloudflare", "recaptcha", "text", etc.) or None
        """
        prompt = """You are a CAPTCHA detection system. Analyze this screenshot and determine if it contains a CAPTCHA challenge.

Respond with ONLY ONE of these words:
- "cloudflare" if you see Cloudflare's "Verify you are human" challenge
- "recaptcha" if you see Google reCAPTCHA (image grid selection)
- "text" if you see a text-based CAPTCHA with distorted characters
- "slider" if you see a slider puzzle
- "none" if there's no CAPTCHA

ONE WORD ONLY."""

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": prompt},
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/png;base64,{screenshot_base64}"}
                            }
                        ]
                    }
                ],
                temperature=0,
                max_tokens=10
            )

            captcha_type = response.choices[0].message.content.strip().lower()
            if captcha_type != "none":
                logger.info(f"CAPTCHA detected: {captcha_type}")
                return captcha_type
            return None

        except Exception as e:
            logger.error(f"CAPTCHA detection failed: {e}")
            return None

    async def solve_cloudflare(self, page) -> bool:
        """
        Solve Cloudflare "Verify you are human" challenge.

        Args:
            page: Playwright page object

        Returns:
            True if solved, False otherwise
        """
        try:
            # Cloudflare challenge usually has an iframe
            logger.info("Attempting to solve Cloudflare challenge...")

            # Wait for the challenge iframe to appear
            iframe_selector = 'iframe[src*="challenges.cloudflare.com"]'
            await page.wait_for_selector(iframe_selector, timeout=5000)

            # Get the iframe
            iframe_element = await page.query_selector(iframe_selector)
            if not iframe_element:
                logger.warning("Cloudflare iframe not found")
                return False

            iframe = await iframe_element.content_frame()

            # Look for the checkbox
            checkbox_selector = 'input[type="checkbox"]'
            checkbox = await iframe.query_selector(checkbox_selector)

            if checkbox:
                # Click the checkbox
                await checkbox.click()
                logger.info("Clicked Cloudflare verification checkbox")

                # Wait for verification to complete
                await page.wait_for_timeout(3000)

                # Check if challenge is solved (iframe disappears or changes)
                try:
                    await page.wait_for_selector(iframe_selector, state="detached", timeout=5000)
                    logger.info("Cloudflare challenge solved!")
                    return True
                except:
                    logger.warning("Cloudflare challenge may not be fully solved")
                    return False
            else:
                logger.warning("Cloudflare checkbox not found")
                return False

        except Exception as e:
            logger.error(f"Cloudflare challenge failed: {e}")
            return False

    async def solve_text_captcha(self, screenshot_base64: str) -> Optional[str]:
        """
        Solve text-based CAPTCHA by reading distorted characters.

        Args:
            screenshot_base64: Base64-encoded CAPTCHA image

        Returns:
            Extracted text or None
        """
        prompt = """You are an OCR system specialized in reading distorted text from CAPTCHAs.

Analyze this image and extract ONLY the text/characters you see.
Ignore any background noise, lines, or distortions.

Return ONLY the text characters with NO explanations, NO quotes, NO extra words.
If you cannot read the text confidently, return: UNCLEAR"""

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": prompt},
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/png;base64,{screenshot_base64}"}
                            }
                        ]
                    }
                ],
                temperature=0,
                max_tokens=20
            )

            text = response.choices[0].message.content.strip()
            if text and text != "UNCLEAR":
                logger.info(f"CAPTCHA text extracted: {text}")
                return text
            return None

        except Exception as e:
            logger.error(f"Text CAPTCHA solving failed: {e}")
            return None

    async def solve_recaptcha_v2(self, screenshot_base64: str) -> Optional[str]:
        """
        Analyze reCAPTCHA v2 instruction and identify target object.

        Args:
            screenshot_base64: Base64-encoded reCAPTCHA image

        Returns:
            Object name to select (e.g., "bicycle", "traffic light") or None
        """
        prompt = """You are analyzing a Google reCAPTCHA challenge.

Look at the blue instruction bar at the top. It says something like:
"Select all images with BICYCLES"
"Select all squares with TRAFFIC LIGHTS"

Return ONLY the object name being requested (one word, lowercase).
Examples: "bicycle", "bus", "crosswalk", "traffic light"

If you cannot determine the object, return: skip"""

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": prompt},
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/png;base64,{screenshot_base64}"}
                            }
                        ]
                    }
                ],
                temperature=0,
                max_tokens=10
            )

            object_name = response.choices[0].message.content.strip().lower()
            if object_name and object_name != "skip":
                logger.info(f"reCAPTCHA target object: {object_name}")
                return object_name
            return None

        except Exception as e:
            logger.error(f"reCAPTCHA instruction analysis failed: {e}")
            return None

    async def check_captcha_and_solve(self, page, screenshot_base64: str) -> Tuple[bool, Optional[str]]:
        """
        Check if CAPTCHA exists and attempt to solve it.

        Args:
            page: Playwright page object
            screenshot_base64: Base64-encoded screenshot

        Returns:
            Tuple of (captcha_found, captcha_type)
        """
        # Detect CAPTCHA type
        captcha_type = await self.detect_captcha(screenshot_base64)

        if not captcha_type:
            return (False, None)

        # Attempt to solve based on type
        if captcha_type == "cloudflare":
            solved = await self.solve_cloudflare(page)
            if solved:
                logger.info("Cloudflare CAPTCHA bypassed successfully")
                return (True, captcha_type)

        # For other types, we detected it but need manual handling
        logger.warning(f"CAPTCHA detected ({captcha_type}) but auto-solve not fully implemented")
        return (True, captcha_type)
