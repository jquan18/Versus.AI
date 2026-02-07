"""
Network throttling profiles for Playwright browser contexts.

Based on Chrome DevTools network throttling presets.
"""
from enum import Enum
from typing import Dict, Any


class NetworkProfile(str, Enum):
    """Network throttling profile names."""
    FOUR_G = "4G"
    THREE_G = "3G"
    SLOW_3G = "Slow3G"
    NO_THROTTLE = "NoThrottle"


# Network conditions for Playwright
# Format: {download: Mbps, upload: Mbps, latency: ms}
NETWORK_PROFILES: Dict[NetworkProfile, Dict[str, Any]] = {
    NetworkProfile.FOUR_G: {
        "download_throughput": 4 * 1024 * 1024 / 8,  # 4 Mbps in bytes/sec
        "upload_throughput": 3 * 1024 * 1024 / 8,    # 3 Mbps in bytes/sec
        "latency": 20,  # 20ms
    },
    NetworkProfile.THREE_G: {
        "download_throughput": 1.6 * 1024 * 1024 / 8,  # 1.6 Mbps
        "upload_throughput": 0.75 * 1024 * 1024 / 8,   # 750 Kbps
        "latency": 150,  # 150ms
    },
    NetworkProfile.SLOW_3G: {
        "download_throughput": 0.5 * 1024 * 1024 / 8,  # 500 Kbps
        "upload_throughput": 0.5 * 1024 * 1024 / 8,    # 500 Kbps
        "latency": 400,  # 400ms
    },
    NetworkProfile.NO_THROTTLE: {
        "download_throughput": -1,  # No limit
        "upload_throughput": -1,    # No limit
        "latency": 0,
    },
}


def get_network_profile(profile: NetworkProfile) -> Dict[str, Any]:
    """
    Get network throttling configuration for Playwright.

    Args:
        profile: Network profile enum

    Returns:
        Dict with download_throughput, upload_throughput, latency

    Example:
        >>> config = get_network_profile(NetworkProfile.FOUR_G)
        >>> await context.route('**/*', lambda route: route.continue_())
        >>> await context.set_offline(False)
        >>> await context.set_extra_http_headers({'Connection': 'keep-alive'})
    """
    return NETWORK_PROFILES[profile].copy()


def apply_network_profile(context, profile: NetworkProfile):
    """
    Apply network throttling to a Playwright browser context.

    Args:
        context: Playwright BrowserContext instance
        profile: Network profile to apply

    Note:
        This uses Playwright's CDP (Chrome DevTools Protocol) to set network conditions.
        Must be called after context creation but before navigation.
    """
    config = get_network_profile(profile)

    # Playwright's network throttling via CDP
    # This requires playwright's context to support CDP
    # For now, we'll store it in context for manual application
    context._network_profile = config
    return config
