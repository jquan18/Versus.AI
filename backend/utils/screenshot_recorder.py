"""
Screenshot Recorder - Stitches screenshots into animated GIFs for visual evidence.

Workaround for CDP video recording limitations in browser-use.
Takes base64-encoded screenshots from agent thought_history and creates
an animated GIF showing the agent's journey through the site.
"""
import base64
import io
import logging
from pathlib import Path
from typing import List, Optional

from PIL import Image

logger = logging.getLogger(__name__)


def stitch_screenshots_to_gif(
    screenshots_b64: List[str],
    output_path: str,
    duration_ms: int = 800,
    max_width: int = 480,
) -> Optional[str]:
    """
    Stitch base64-encoded screenshots into an animated GIF.

    Args:
        screenshots_b64: List of base64-encoded PNG/JPEG screenshot strings
        output_path: File path for the output GIF
        duration_ms: Duration of each frame in milliseconds
        max_width: Max width to resize frames to (maintains aspect ratio)

    Returns:
        The output file path if successful, None otherwise
    """
    if not screenshots_b64:
        logger.warning("No screenshots provided for GIF stitching")
        return None

    frames: List[Image.Image] = []

    for i, b64_data in enumerate(screenshots_b64):
        try:
            # Strip data URI prefix if present
            if "," in b64_data:
                b64_data = b64_data.split(",", 1)[1]

            img_bytes = base64.b64decode(b64_data)
            img = Image.open(io.BytesIO(img_bytes)).convert("RGBA")

            # Resize to consistent width while maintaining aspect ratio
            if img.width > max_width:
                ratio = max_width / img.width
                new_height = int(img.height * ratio)
                img = img.resize((max_width, new_height), Image.LANCZOS)

            # Convert RGBA → RGB (GIF doesn't support alpha well)
            rgb_img = Image.new("RGB", img.size, (255, 255, 255))
            rgb_img.paste(img, mask=img.split()[3] if img.mode == "RGBA" else None)
            frames.append(rgb_img)

        except Exception as e:
            logger.warning(f"Failed to decode screenshot {i}: {e}")
            continue

    if not frames:
        logger.warning("No valid frames decoded for GIF")
        return None

    # Ensure consistent frame sizes (use first frame as reference)
    target_size = frames[0].size
    normalised_frames = []
    for frame in frames:
        if frame.size != target_size:
            frame = frame.resize(target_size, Image.LANCZOS)
        normalised_frames.append(frame)

    # Save as animated GIF
    try:
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)

        normalised_frames[0].save(
            str(output),
            save_all=True,
            append_images=normalised_frames[1:],
            duration=duration_ms,
            loop=0,  # Loop forever
            optimize=True,
        )

        logger.info(f"Created GIF with {len(normalised_frames)} frames at {output}")
        return str(output)

    except Exception as e:
        logger.error(f"Failed to save GIF: {e}", exc_info=True)
        return None
