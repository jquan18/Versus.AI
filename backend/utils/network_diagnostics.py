"""
Network Diagnostics - Distinguishes real performance issues from expected slowness.

When an agent reports slowness on Slow3G, that's expected behavior, not a bug.
This module compares observed latency against expected thresholds for the
configured network profile.
"""
import logging
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

# Expected page load times (ms) per network profile
# Based on typical web page sizes (2-3MB) and profile throughput
EXPECTED_LOAD_TIMES = {
    "NoThrottle": {"typical_ms": 2000, "max_acceptable_ms": 5000},
    "4G": {"typical_ms": 3000, "max_acceptable_ms": 8000},
    "3G": {"typical_ms": 8000, "max_acceptable_ms": 20000},
    "Slow3G": {"typical_ms": 15000, "max_acceptable_ms": 45000},
}


class NetworkDiagnostics:
    """Classifies performance observations relative to network profile."""

    def classify_slowness(
        self,
        page_load_ms: float,
        network_profile: str,
    ) -> Dict[str, Any]:
        """Compare page load time against expected range for network profile.

        Args:
            page_load_ms: Observed page load time in milliseconds
            network_profile: Network profile name (4G, 3G, Slow3G, NoThrottle)

        Returns:
            Dict with classification, expected range, and whether it's a real issue
        """
        expected = EXPECTED_LOAD_TIMES.get(network_profile, EXPECTED_LOAD_TIMES["4G"])
        typical = expected["typical_ms"]
        max_ok = expected["max_acceptable_ms"]

        ratio = page_load_ms / typical if typical > 0 else 999

        if ratio <= 1.5:
            return {
                "classification": "expected",
                "is_real_issue": False,
                "description": f"Expected for {network_profile} profile ({page_load_ms:.0f}ms vs {typical}ms typical)",
                "ratio": round(ratio, 2),
                "network_profile": network_profile,
            }
        elif ratio <= 3.0:
            return {
                "classification": "borderline",
                "is_real_issue": page_load_ms > max_ok,
                "description": f"Somewhat slow for {network_profile} ({page_load_ms:.0f}ms, {ratio:.1f}x typical)",
                "ratio": round(ratio, 2),
                "network_profile": network_profile,
            }
        else:
            return {
                "classification": "app_issue",
                "is_real_issue": True,
                "description": f"Backend performance issue: {page_load_ms:.0f}ms is {ratio:.1f}x expected for {network_profile}",
                "ratio": round(ratio, 2),
                "network_profile": network_profile,
            }

    def annotate_issues(
        self,
        issues: List[Dict[str, Any]],
        network_profile: str,
    ) -> List[Dict[str, Any]]:
        """Tag each issue as network-attributed or app-attributed.

        Args:
            issues: List of issue dicts with 'issue' text
            network_profile: Network profile name

        Returns:
            Issues with added 'network_attribution' field
        """
        perf_keywords = ["slow", "timeout", "loading", "performance", "lag", "delay"]

        for issue in issues:
            text = issue.get("issue", "").lower()
            is_perf_related = any(kw in text for kw in perf_keywords)

            if is_perf_related and network_profile in ("Slow3G", "3G"):
                issue["network_attribution"] = {
                    "attributed_to_network": True,
                    "note": f"Slowness expected on {network_profile} profile",
                    "recommendation": "Re-test on 4G/NoThrottle to confirm if this is an app issue",
                }
            else:
                issue["network_attribution"] = {
                    "attributed_to_network": False,
                    "note": "Not network-related or on fast network",
                }

        return issues
