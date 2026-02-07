"""
Device emulation profiles for mobile browser testing.

Follows the same pattern as network_profiles.py — a profiles dict + getter function.
"""
from typing import Dict, Any


DEVICE_PROFILES: Dict[str, Dict[str, Any]] = {
    "iPhone14Pro": {
        "viewport": {"width": 393, "height": 852},
        "device_scale_factor": 3.0,
        "user_agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) "
            "Version/17.0 Mobile/15E148 Safari/604.1"
        ),
    },
}

DEFAULT_DEVICE_PROFILE = "iPhone14Pro"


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
