"""
Vision-based UX analysis via Gemini Flash.
Runs as async Stage 2.5 in the agent pipeline (not inside sync faculty pipeline).
Papers: Aria-UI, See-Think-Act
"""
import base64
import hashlib
import json
import logging
from typing import Optional, Dict, Any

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
    """Sends screenshots to Gemini Flash for visual UX analysis.

    Cost controls:
    - Runs every 2 steps (not every step)
    - Skips if screenshot hash matches previous
    - Uses try-acquire on semaphore (skip if busy, don't block)
    """

    def __init__(self, google_api_key: str, semaphore=None):
        from google import genai

        self._client = genai.Client(api_key=google_api_key)
        self._model = "gemini-2.0-flash"
        self._prev_hash: Optional[str] = None
        self._semaphore = semaphore
        self._last_result: Optional[Dict[str, Any]] = None
        self.logger = logging.getLogger(f"{__name__}.VisionFaculty")

    def _hash_screenshot(self, screenshot_b64: str) -> str:
        """SHA-256 hash of screenshot data for deduplication."""
        return hashlib.sha256(screenshot_b64.encode()[:10000]).hexdigest()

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
        # Cost control: only run every 2 steps
        if step % 2 != 0:
            return self._last_result

        # Skip if screenshot is empty
        if not screenshot_b64 or len(screenshot_b64) < 100:
            return self._last_result

        # Skip if screenshot unchanged
        current_hash = self._hash_screenshot(screenshot_b64)
        if current_hash == self._prev_hash:
            return self._last_result
        self._prev_hash = current_hash

        # Try-acquire semaphore (skip if busy)
        if self._semaphore:
            if self._semaphore.locked():
                self.logger.debug("Vision analysis skipped: semaphore busy")
                return self._last_result
            await self._semaphore.acquire()

        try:
            from google.genai import types

            # Strip data URI prefix
            if ";base64," in screenshot_b64:
                b64_data = screenshot_b64.split(";base64,", 1)[1]
            else:
                b64_data = screenshot_b64

            image_bytes = base64.b64decode(b64_data)

            response = await self._client.aio.models.generate_content(
                model=self._model,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type="image/png"),
                    VISION_PROMPT,
                ],
            )

            result_text = response.text.strip()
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
