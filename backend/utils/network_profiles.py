"""
Network throttling profiles for Playwright browser contexts.

Based on Chrome DevTools network throttling presets.
"""
import logging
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


async def apply_network_throttling_cdp(
    browser_session,
    profile: NetworkProfile
) -> bool:
    """
    Apply network throttling via CDP (Chrome DevTools Protocol).

    Args:
        browser_session: browser-use Browser instance
        profile: Network profile to apply

    Returns:
        True if successful, False otherwise

    Note:
        Must be called BEFORE first navigation for the throttling to take effect.
    """
    logger = logging.getLogger(__name__)
    config = get_network_profile(profile)

    # Skip throttling for NoThrottle profile
    if profile == NetworkProfile.NO_THROTTLE:
        logger.info("Network throttling: NoThrottle (skipping CDP configuration)")
        return True

    try:
        # Get CDP session from browser-use Browser
        cdp_session = await browser_session.get_or_create_cdp_session()

        # Apply network conditions via CDP
        # In browser-use 0.11.x, CDPSession is a Pydantic model with:
        #   cdp_client (CDPClient with send_raw) and session_id
        await cdp_session.cdp_client.send_raw(
            "Network.emulateNetworkConditions",
            {
                "offline": False,
                "downloadThroughput": int(config["download_throughput"]),
                "uploadThroughput": int(config["upload_throughput"]),
                "latency": int(config["latency"])
            },
            session_id=cdp_session.session_id
        )

        logger.info(
            f"Applied throttling: {profile.value} "
            f"(down={config['download_throughput']/1024:.1f}KB/s, "
            f"up={config['upload_throughput']/1024:.1f}KB/s, "
            f"latency={config['latency']}ms)"
        )
        return True
    except Exception as e:
        logger.error(f"Throttling failed for {profile.value}: {e}", exc_info=True)
        return False
