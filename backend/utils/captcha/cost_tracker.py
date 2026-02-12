import logging
from datetime import datetime, timedelta
from typing import Dict, List, Any
from collections import defaultdict
from .models import CaptchaSolution, CaptchaProviderName


class CaptchaCostTracker:
    """Tracks CAPTCHA solving costs by provider and time period."""

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self._records: List[Dict[str, Any]] = []
        self._totals: Dict[str, float] = defaultdict(float)

    def record(self, solution: CaptchaSolution) -> None:
        """Record a successful solve with cost."""
        self._records.append({
            "provider": solution.provider_used.value,
            "captcha_type": solution.captcha_type.value,
            "cost_usd": solution.cost_usd,
            "solve_time": solution.solve_time_seconds,
            "timestamp": datetime.utcnow().isoformat() + "Z",
        })
        self._totals[solution.provider_used.value] += solution.cost_usd

    def get_summary(self, hours: int = 24) -> Dict[str, Any]:
        """Get cost summary for the last N hours."""
        cutoff = datetime.utcnow() - timedelta(hours=hours)
        cutoff_str = cutoff.isoformat() + "Z"

        recent = [r for r in self._records if r["timestamp"] >= cutoff_str]

        by_provider = defaultdict(lambda: {"count": 0, "cost": 0.0, "avg_time": 0.0})
        for r in recent:
            p = r["provider"]
            by_provider[p]["count"] += 1
            by_provider[p]["cost"] += r["cost_usd"]
            by_provider[p]["avg_time"] += r["solve_time"]

        for p, stats in by_provider.items():
            if stats["count"] > 0:
                stats["avg_time"] /= stats["count"]

        return {
            "period_hours": hours,
            "total_solves": len(recent),
            "total_cost_usd": sum(r["cost_usd"] for r in recent),
            "by_provider": dict(by_provider),
            "lifetime_totals": dict(self._totals),
        }
