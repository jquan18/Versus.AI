"""
Visual Regression Detection — Compare screenshots between CI runs.

Uses perceptual hashing (imagehash) for robust comparison that tolerates
dynamic content (timestamps, avatars, random testimonials) while catching
real layout/style regressions.

First CI run for a project saves screenshots as baselines.
Subsequent runs compare against baselines and flag regressions.
"""
import base64
import io
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)

try:
    from PIL import Image, ImageDraw
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False
    logger.warning("Pillow not installed — visual regression detection disabled")

try:
    import imagehash
    IMAGEHASH_AVAILABLE = True
except ImportError:
    IMAGEHASH_AVAILABLE = False
    logger.warning("imagehash not installed — visual regression detection disabled")


# Hamming distance threshold: lower = stricter.
# 10 is a good balance: tolerates minor dynamic content changes,
# catches real layout shifts and style regressions.
DEFAULT_THRESHOLD = 10


@dataclass
class VisualDiff:
    """Result of comparing two screenshots."""
    has_regression: bool
    hamming_distance: int
    threshold: int
    step_number: int
    persona_name: str
    page_url: str = ""
    diff_image_b64: str = ""  # Red-overlay diff image
    baseline_hash: str = ""
    current_hash: str = ""


@dataclass
class VisualRegressionSummary:
    """Summary of all visual comparisons for a CI run."""
    total_compared: int = 0
    regressions_found: int = 0
    diffs: list = field(default_factory=list)
    baselines_saved: int = 0


class VisualRegression:
    """Compare screenshots between CI runs using perceptual hashing."""

    def __init__(self, threshold: int = DEFAULT_THRESHOLD):
        self.threshold = threshold
        self._summary = VisualRegressionSummary()

    @property
    def available(self) -> bool:
        return PIL_AVAILABLE and IMAGEHASH_AVAILABLE

    @property
    def summary(self) -> VisualRegressionSummary:
        return self._summary

    def compare(
        self,
        baseline_b64: str,
        current_b64: str,
        step_number: int = 0,
        persona_name: str = "",
        page_url: str = "",
    ) -> Optional[VisualDiff]:
        """Compare two screenshots using perceptual hashing.

        Args:
            baseline_b64: Base64-encoded baseline screenshot.
            current_b64: Base64-encoded current screenshot.
            step_number: Agent step number.
            persona_name: Name of the persona.
            page_url: Current page URL.

        Returns:
            VisualDiff result, or None if comparison fails.
        """
        if not self.available:
            return None

        try:
            baseline_img = self._decode_image(baseline_b64)
            current_img = self._decode_image(current_b64)

            if baseline_img is None or current_img is None:
                return None

            # Compute perceptual hashes
            baseline_hash = imagehash.phash(baseline_img)
            current_hash = imagehash.phash(current_img)

            # Hamming distance
            distance = baseline_hash - current_hash
            has_regression = distance >= self.threshold

            self._summary.total_compared += 1

            diff = VisualDiff(
                has_regression=has_regression,
                hamming_distance=distance,
                threshold=self.threshold,
                step_number=step_number,
                persona_name=persona_name,
                page_url=page_url,
                baseline_hash=str(baseline_hash),
                current_hash=str(current_hash),
            )

            # Generate diff image only if regression detected
            if has_regression:
                diff.diff_image_b64 = self._generate_diff_image(
                    baseline_img, current_img
                )
                self._summary.regressions_found += 1
                self._summary.diffs.append(diff)
                logger.info(
                    f"Visual regression at step {step_number} "
                    f"(distance={distance}, threshold={self.threshold}): {page_url}"
                )

            return diff

        except Exception as e:
            logger.warning(f"Visual comparison failed: {e}")
            return None

    def get_issues(self) -> list[dict]:
        """Convert visual diffs to issue format for root cause analysis."""
        issues = []
        for diff in self._summary.diffs:
            issues.append({
                "type": "visual_regression",
                "severity": "P1",
                "team": "Frontend",
                "description": (
                    f"Visual regression detected at step {diff.step_number} "
                    f"(hamming distance: {diff.hamming_distance}, threshold: {diff.threshold}) "
                    f"on {diff.page_url}"
                ),
                "step_number": diff.step_number,
                "persona": diff.persona_name,
                "page_url": diff.page_url,
            })
        return issues

    def _decode_image(self, b64_str: str) -> Optional["Image.Image"]:
        """Decode a base64 screenshot to a PIL Image."""
        try:
            # Strip data URI prefix if present
            if ";base64," in b64_str:
                b64_str = b64_str.split(";base64,", 1)[1]

            img_bytes = base64.b64decode(b64_str)
            return Image.open(io.BytesIO(img_bytes)).convert("RGB")
        except Exception as e:
            logger.debug(f"Failed to decode image: {e}")
            return None

    def _generate_diff_image(
        self, baseline: "Image.Image", current: "Image.Image"
    ) -> str:
        """Generate a red-overlay diff image highlighting changed regions.

        Resizes both images to match, computes pixel-level diff,
        overlays red on regions that changed significantly.
        """
        try:
            # Resize to match (use baseline dimensions)
            width, height = baseline.size
            current_resized = current.resize((width, height), Image.LANCZOS)

            # Create diff overlay
            diff_img = current_resized.copy()
            overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay)

            # Compare in blocks (16x16) for performance
            block_size = 16
            for y in range(0, height, block_size):
                for x in range(0, width, block_size):
                    # Get average color in block
                    b_block = baseline.crop((x, y, min(x + block_size, width), min(y + block_size, height)))
                    c_block = current_resized.crop((x, y, min(x + block_size, width), min(y + block_size, height)))

                    b_avg = self._block_average(b_block)
                    c_avg = self._block_average(c_block)

                    # Color distance
                    color_diff = sum(abs(b - c) for b, c in zip(b_avg, c_avg))

                    if color_diff > 60:  # Threshold for per-block diff
                        draw.rectangle(
                            [x, y, min(x + block_size, width), min(y + block_size, height)],
                            fill=(255, 0, 0, 80),
                        )

            # Composite overlay onto current image
            diff_img = diff_img.convert("RGBA")
            diff_img = Image.alpha_composite(diff_img, overlay)
            diff_img = diff_img.convert("RGB")

            # Encode to base64
            buffer = io.BytesIO()
            diff_img.save(buffer, format="PNG", optimize=True)
            return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()

        except Exception as e:
            logger.debug(f"Diff image generation failed: {e}")
            return ""

    def _block_average(self, block: "Image.Image") -> tuple:
        """Calculate average RGB color of an image block."""
        pixels = list(block.getdata())
        if not pixels:
            return (0, 0, 0)
        r = sum(p[0] for p in pixels) // len(pixels)
        g = sum(p[1] for p in pixels) // len(pixels)
        b = sum(p[2] for p in pixels) // len(pixels)
        return (r, g, b)


# ==============================================
# Supabase Baseline Storage
# ==============================================

async def get_baseline(
    project_id: str, persona_name: str, step_number: int
) -> Optional[str]:
    """Fetch a baseline screenshot from Supabase.

    Returns base64-encoded screenshot string, or None if no baseline exists.
    """
    try:
        from backend.supabase_client import supabase
        result = supabase.table("visual_baselines").select(
            "screenshot_b64"
        ).eq(
            "project_id", project_id
        ).eq(
            "persona_name", persona_name
        ).eq(
            "step_number", step_number
        ).execute()

        if result.data:
            return result.data[0]["screenshot_b64"]
    except Exception as e:
        logger.debug(f"Failed to get baseline: {e}")

    return None


async def save_baseline(
    project_id: str,
    persona_name: str,
    step_number: int,
    screenshot_b64: str,
    page_url: str = "",
) -> bool:
    """Save or update a baseline screenshot in Supabase.

    Uses upsert on (project_id, persona_name, step_number) unique constraint.
    """
    try:
        from backend.supabase_client import supabase
        supabase.table("visual_baselines").upsert(
            {
                "project_id": project_id,
                "persona_name": persona_name,
                "step_number": step_number,
                "screenshot_b64": screenshot_b64,
                "page_url": page_url,
            },
            on_conflict="project_id,persona_name,step_number",
        ).execute()
        return True
    except Exception as e:
        logger.warning(f"Failed to save baseline: {e}")
        return False


async def check_and_compare(
    project_id: str,
    persona_name: str,
    step_number: int,
    current_screenshot_b64: str,
    page_url: str = "",
    threshold: int = DEFAULT_THRESHOLD,
) -> Optional[VisualDiff]:
    """Check for baseline and compare, or save as new baseline.

    This is the main entry point for CI pipeline integration:
    - If baseline exists: compare and return diff
    - If no baseline: save current as baseline, return None

    Args:
        project_id: Project UUID.
        persona_name: Persona name for baseline keying.
        step_number: Agent step number.
        current_screenshot_b64: Current screenshot to compare.
        page_url: Current page URL.
        threshold: Hamming distance threshold.

    Returns:
        VisualDiff if regression detected, None otherwise.
    """
    if not PIL_AVAILABLE or not IMAGEHASH_AVAILABLE:
        return None

    baseline = await get_baseline(project_id, persona_name, step_number)

    if baseline is None:
        # No baseline — save current screenshot as baseline
        await save_baseline(
            project_id, persona_name, step_number,
            current_screenshot_b64, page_url,
        )
        logger.debug(
            f"Saved baseline: project={project_id}, persona={persona_name}, step={step_number}"
        )
        return None

    # Compare against baseline
    vr = VisualRegression(threshold=threshold)
    return vr.compare(
        baseline, current_screenshot_b64,
        step_number=step_number,
        persona_name=persona_name,
        page_url=page_url,
    )
