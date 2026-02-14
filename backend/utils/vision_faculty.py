"""
Vision-based UX analysis via MaynorAPI (OpenAI-compatible).
Runs as async Stage 2.5 in the agent pipeline (not inside sync faculty pipeline).
Papers: Aria-UI, See-Think-Act
"""
import asyncio
import hashlib
import json
import logging
from typing import Optional, Dict, Any

from openai import AsyncOpenAI

from backend.utils.openai_compat import token_limit_kwargs

logger = logging.getLogger(__name__)

VISION_PROMPT = """Analyze this screenshot for visual UX issues only. Return JSON:
{
  "overlapping_elements": false,
  "cluttered_layout": false,
  "poor_visual_hierarchy": false,
  "tiny_tap_targets": false,
  "low_contrast_text": false,
  "confusing_navigation": false,
  "visual_score": 5,
  "issues": []
}

Rules:
- visual_score: 0 (perfect) to 10 (unusable)
- issues: list of short descriptions of visual problems found
- Be conservative: only flag clear visual problems
- Return ONLY valid JSON, no markdown"""


class VisionFaculty:
    """Sends screenshots to MaynorAPI for visual UX analysis.

    Cost controls:
    - Runs every 2 steps (not every step)
    - Skips if screenshot hash matches previous
    - Uses try-acquire on semaphore (skip if busy, don't block)
    """

    def __init__(self, openai_client: AsyncOpenAI, model: str = "gpt-4.1-nano", semaphore=None):
        self._client = openai_client
        self._model = model
        self._prev_hash: Optional[str] = None
        self._semaphore = semaphore
        self._last_result: Optional[Dict[str, Any]] = None
        self._prev_dom_fingerprint: Optional[str] = None
        self.logger = logging.getLogger(f"{__name__}.VisionFaculty")

    def _hash_screenshot(self, screenshot_b64: str) -> str:
        """SHA-256 hash of screenshot data for deduplication."""
        return hashlib.sha256(screenshot_b64.encode()[:10000]).hexdigest()

    def _compute_dom_fingerprint(self, page_context) -> str:
        """Compute a lightweight DOM fingerprint from PageContext."""
        if not page_context:
            return ""
        return hashlib.md5(
            f"{page_context.url}|{len(page_context.form_fields)}|"
            f"{len(page_context.buttons)}|{len(page_context.links)}|"
            f"{len(page_context.headings)}".encode()
        ).hexdigest()

    def should_analyze(self, step: int, page_context=None) -> bool:
        """Determine if vision analysis should run this step.

        Uses DOM fingerprint-based triggering with a safety-net interval of
        every 3 steps. Replaces the old fixed every-2-steps check.
        """
        if step < 2:
            return False
        # Safety net: every 3 steps
        if step % 3 == 0:
            return True
        # Trigger on DOM structure change
        if page_context:
            fp = self._compute_dom_fingerprint(page_context)
            if fp != self._prev_dom_fingerprint:
                self._prev_dom_fingerprint = fp
                return True
        return False

    async def analyze(
        self, screenshot_b64: str, step: int
    ) -> Optional[Dict[str, Any]]:
        """Analyze screenshot for visual UX issues.

        Args:
            screenshot_b64: Base64 screenshot with data URI prefix
            step: Current step number

        Returns:
            Dict with visual analysis results, or None if skipped
        """
        # Skip if screenshot is empty
        if not screenshot_b64 or len(screenshot_b64) < 100:
            return self._last_result

        # Skip if screenshot unchanged
        current_hash = self._hash_screenshot(screenshot_b64)
        if current_hash == self._prev_hash:
            return self._last_result
        self._prev_hash = current_hash

        # Non-blocking semaphore acquire (skip if busy, no TOCTOU race)
        if self._semaphore:
            try:
                await asyncio.wait_for(self._semaphore.acquire(), timeout=0.01)
            except asyncio.TimeoutError:
                self.logger.debug("Vision analysis skipped: semaphore busy")
                return self._last_result

        try:
            # Ensure data URI format for OpenAI vision API
            if not screenshot_b64.startswith("data:"):
                image_url = f"data:image/png;base64,{screenshot_b64}"
            else:
                image_url = screenshot_b64

            response = await self._client.chat.completions.create(
                model=self._model,
                messages=[{
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": image_url, "detail": "low"},
                        },
                        {
                            "type": "text",
                            "text": VISION_PROMPT,
                        },
                    ],
                }],
                temperature=0.1,
                **token_limit_kwargs(self._model, 300),
            )

            result_text = response.choices[0].message.content.strip()
            # Handle markdown code blocks
            if result_text.startswith("```"):
                result_text = result_text.split("```")[1]
                if result_text.startswith("json"):
                    result_text = result_text[4:]
                result_text = result_text.strip()

            result = json.loads(result_text)
            self._last_result = result

            self.logger.debug(
                f"Step {step}: Vision score={result.get('visual_score', 'N/A')}, "
                f"issues={len(result.get('issues', []))}"
            )
            return result

        except Exception as e:
            self.logger.warning(f"Vision analysis failed at step {step}: {e}")
            return self._last_result
        finally:
            if self._semaphore:
                self._semaphore.release()
