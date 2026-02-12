"""
Device emulation profiles for browser testing.

Follows the same pattern as network_profiles.py — a profiles dict + getter function.
"""
from typing import Dict, Any


DEVICE_PROFILES: Dict[str, Dict[str, Any]] = {
    "Mobile": {
        "viewport": {"width": 393, "height": 852},
        "device_scale_factor": 3.0,
        "user_agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) "
            "Version/17.0 Mobile/15E148 Safari/604.1"
        ),
    },
    "Desktop": {
        "viewport": {"width": 1920, "height": 1080},
        "device_scale_factor": 1.0,
        "user_agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
    },
    "Tablet": {
        "viewport": {"width": 820, "height": 1180},
        "device_scale_factor": 2.0,
        "user_agent": (
            "Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) "
            "Version/17.0 Mobile/15E148 Safari/604.1"
        ),
    },
    "LowEndAndroid": {
        "viewport": {"width": 360, "height": 740},
        "device_scale_factor": 2.0,
        "user_agent": (
            "Mozilla/5.0 (Linux; Android 13; SM-A145F) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Mobile Safari/537.36"
        ),
    },
    "Pixel": {
        "viewport": {"width": 412, "height": 915},
        "device_scale_factor": 2.625,
        "user_agent": (
            "Mozilla/5.0 (Linux; Android 14; Pixel 8) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Mobile Safari/537.36"
        ),
    },
}

DEFAULT_DEVICE_PROFILE = "Mobile"


def get_device_profile(name: str = DEFAULT_DEVICE_PROFILE) -> Dict[str, Any]:
    """
    Get device emulation settings to unpack into Browser() constructor.

    Args:
        name: Device profile name (must be a key in DEVICE_PROFILES)

    Returns:
        Dict with viewport, device_scale_factor, and user_agent

    Raises:
        KeyError: If the profile name is not found
    """
    return DEVICE_PROFILES[name].copy()
