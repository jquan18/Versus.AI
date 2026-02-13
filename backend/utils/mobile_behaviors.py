"""
Mobile Behavior Simulator - Realistic mobile interaction patterns.

Real humans don't tap with pixel-perfect precision. This module simulates:
- Age-adjusted fumble rates (mis-taps via Gaussian noise)
- Slow/erratic typing with occasional typos
- Accidental scroll events
- Touch target miss detection

Fumble rates by age:
- 20-35: 10% fumble rate
- 36-55: 15% fumble rate
- 56-70: 25% fumble rate
- 70+:   30% fumble rate
"""
import asyncio
import logging
import random
from typing import Optional

logger = logging.getLogger(__name__)


def _fumble_rate_for_age(age: int) -> float:
    """Calculate fumble rate based on persona age."""
    if age <= 35:
        return 0.10
    elif age <= 55:
        return 0.15
    elif age <= 70:
        return 0.25
    else:
        return 0.30


def _typing_delay_for_age(age: int) -> tuple[float, float]:
    """Return (min_delay, max_delay) per character in seconds."""
    if age <= 35:
        return (0.05, 0.15)
    elif age <= 55:
        return (0.08, 0.20)
    elif age <= 70:
        return (0.12, 0.35)
    else:
        return (0.15, 0.45)


class MobileBehaviorSimulator:
    """Simulates realistic mobile user behaviors for a persona."""

    def __init__(self, persona_age: int, device_width: int = 393, device_height: int = 852):
        self.age = persona_age
        self.device_width = device_width
        self.device_height = device_height
        self.fumble_rate = _fumble_rate_for_age(persona_age)
        self.typing_delay = _typing_delay_for_age(persona_age)
        self._scroll_chance = 0.10  # 10% chance of accidental scroll per step
        self._step_count = 0

    async def simulate_accidental_scroll(self, page) -> bool:
        """Simulate an accidental scroll event (10% chance per call).

        Args:
            page: browser-use Page object (CDP-based)

        Returns:
            True if scroll was simulated
        """
        self._step_count += 1

        if random.random() > self._scroll_chance:
            return False

        try:
            # Random scroll amount (small, like a thumb slip)
            scroll_y = random.randint(50, 200) * random.choice([-1, 1])

            await page.evaluate(f"() => window.scrollBy(0, {scroll_y})")

            logger.debug(
                f"Mobile fumble: accidental scroll by {scroll_y}px "
                f"(age={self.age}, step={self._step_count})"
            )

            # Brief pause as user realizes and adjusts
            await asyncio.sleep(random.uniform(0.3, 0.8))

            # Scroll back (user corrects)
            await page.evaluate(f"() => window.scrollBy(0, {-scroll_y})")

            return True
        except Exception as e:
            logger.debug(f"Accidental scroll simulation skipped: {e}")
            return False

    async def simulate_tap(self, page, x: int, y: int) -> tuple[int, int]:
        """Simulate a tap with age-adjusted Gaussian noise.

        Args:
            page: browser-use Page object
            x: Target x coordinate
            y: Target y coordinate

        Returns:
            Actual (x, y) after noise applied
        """
        if random.random() > self.fumble_rate:
            return (x, y)  # No fumble

        # Apply Gaussian noise (sigma increases with age)
        sigma = 5 + (self.age - 20) * 0.3  # 5px base, +0.3px per year over 20
        noise_x = int(random.gauss(0, sigma))
        noise_y = int(random.gauss(0, sigma))

        actual_x = max(0, min(self.device_width, x + noise_x))
        actual_y = max(0, min(self.device_height, y + noise_y))

        logger.debug(
            f"Mobile fumble: tap offset by ({noise_x}, {noise_y})px "
            f"from ({x},{y}) to ({actual_x},{actual_y})"
        )

        return (actual_x, actual_y)

    async def simulate_slow_typing(self, page, text: str) -> str:
        """Simulate slow typing with occasional typos and backspaces.

        Args:
            page: browser-use Page object
            text: Text to type

        Returns:
            Actual text typed (may include corrected typos)
        """
        min_delay, max_delay = self.typing_delay
        typo_rate = 0.03 + (self.age - 20) * 0.001  # 3% base + 0.1% per year

        typed = ""
        for char in text:
            # Occasional typo
            if random.random() < typo_rate:
                wrong_char = chr(ord(char) + random.choice([-1, 1]))
                try:
                    await page.evaluate(
                        f"() => document.activeElement && document.activeElement.dispatchEvent("
                        f"new KeyboardEvent('keypress', {{key: '{wrong_char}'}}))"
                    )
                    await asyncio.sleep(random.uniform(0.2, 0.5))
                    # Backspace to correct
                    await page.evaluate(
                        "() => document.activeElement && document.activeElement.dispatchEvent("
                        "new KeyboardEvent('keydown', {key: 'Backspace'}))"
                    )
                    await asyncio.sleep(random.uniform(0.1, 0.3))
                except Exception:
                    pass

            # Type the correct character with delay
            await asyncio.sleep(random.uniform(min_delay, max_delay))
            typed += char

        return typed
