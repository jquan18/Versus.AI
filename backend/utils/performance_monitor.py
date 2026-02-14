"""
Performance Monitor — Core Web Vitals capture via CDP.

Injects a PerformanceObserver via Runtime.evaluate on each navigation to measure:
- LCP (Largest Contentful Paint)
- FID (First Input Delay) / INP (Interaction to Next Paint)
- CLS (Cumulative Layout Shift)
- TTFB (Time To First Byte)
- FCP (First Contentful Paint)

Thresholds are adjusted per network profile so that expected slowness on
Slow3G doesn't trigger false positives.
"""
import json
import logging
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

# Network-aware thresholds (ms for timing metrics, unitless for CLS)
THRESHOLDS = {
    "NoThrottle": {"LCP": 2500, "FID": 100, "CLS": 0.1, "TTFB": 800, "FCP": 1800},
    "4G":         {"LCP": 2500, "FID": 100, "CLS": 0.1, "TTFB": 800, "FCP": 1800},
    "3G":         {"LCP": 5000, "FID": 200, "CLS": 0.1, "TTFB": 1500, "FCP": 3000},
    "Slow3G":     {"LCP": 10000, "FID": 500, "CLS": 0.15, "TTFB": 3000, "FCP": 6000},
}

# JavaScript to inject — sets up PerformanceObservers and stores results on window
PERF_OBSERVER_SCRIPT = """
() => {
  if (window.__versusPerf) return;
  window.__versusPerf = {LCP: null, FID: null, CLS: 0, TTFB: null, FCP: null, INP: null};

  // LCP
  try {
    new PerformanceObserver((list) => {
      const entries = list.getEntries();
      if (entries.length > 0) {
        window.__versusPerf.LCP = entries[entries.length - 1].startTime;
      }
    }).observe({type: 'largest-contentful-paint', buffered: true});
  } catch(e) {}

  // FID
  try {
    new PerformanceObserver((list) => {
      const entries = list.getEntries();
      if (entries.length > 0) {
        window.__versusPerf.FID = entries[0].processingStart - entries[0].startTime;
      }
    }).observe({type: 'first-input', buffered: true});
  } catch(e) {}

  // CLS
  try {
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        if (!entry.hadRecentInput) {
          window.__versusPerf.CLS += entry.value;
        }
      }
    }).observe({type: 'layout-shift', buffered: true});
  } catch(e) {}

  // FCP from paint timing
  try {
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        if (entry.name === 'first-contentful-paint') {
          window.__versusPerf.FCP = entry.startTime;
        }
      }
    }).observe({type: 'paint', buffered: true});
  } catch(e) {}

  // TTFB from navigation timing
  try {
    const nav = performance.getEntriesByType('navigation')[0];
    if (nav) {
      window.__versusPerf.TTFB = nav.responseStart - nav.requestStart;
    }
  } catch(e) {}
  return true;
}
"""

PERF_READ_SCRIPT = """
() => {
  if (!window.__versusPerf) return null;
  // Refresh TTFB from navigation timing (may have updated)
  try {
    const nav = performance.getEntriesByType('navigation')[0];
    if (nav && nav.responseStart > 0) {
      window.__versusPerf.TTFB = nav.responseStart - nav.requestStart;
    }
  } catch(e) {}
  return JSON.stringify(window.__versusPerf);
}
"""


class PerformanceMetrics:
    """Container for captured Core Web Vitals."""

    __slots__ = ("lcp", "fid", "cls", "ttfb", "fcp", "inp", "url", "step")

    def __init__(
        self,
        lcp: Optional[float] = None,
        fid: Optional[float] = None,
        cls: float = 0,
        ttfb: Optional[float] = None,
        fcp: Optional[float] = None,
        inp: Optional[float] = None,
        url: str = "",
        step: int = 0,
    ):
        self.lcp = lcp
        self.fid = fid
        self.cls = cls
        self.ttfb = ttfb
        self.fcp = fcp
        self.inp = inp
        self.url = url
        self.step = step

    def to_dict(self) -> dict:
        return {
            "LCP": round(self.lcp, 1) if self.lcp is not None else None,
            "FID": round(self.fid, 1) if self.fid is not None else None,
            "CLS": round(self.cls, 4),
            "TTFB": round(self.ttfb, 1) if self.ttfb is not None else None,
            "FCP": round(self.fcp, 1) if self.fcp is not None else None,
            "url": self.url,
            "step": self.step,
        }


class PerformanceIssue:
    """A performance threshold violation."""

    __slots__ = ("metric_name", "value", "threshold", "network_profile", "url", "team")

    def __init__(self, metric_name: str, value: float, threshold: float,
                 network_profile: str, url: str, team: str):
        self.metric_name = metric_name
        self.value = value
        self.threshold = threshold
        self.network_profile = network_profile
        self.url = url
        self.team = team

    def to_issue_text(self) -> str:
        unit = "ms" if self.metric_name != "CLS" else ""
        return (
            f"Performance: {self.metric_name} = {self.value:.1f}{unit} "
            f"(expected < {self.threshold:.1f}{unit} on {self.network_profile}) "
            f"on {self._short_url()} — {self.team} issue"
        )

    def to_dict(self) -> dict:
        return {
            "metric": self.metric_name,
            "value": round(self.value, 2),
            "threshold": self.threshold,
            "network_profile": self.network_profile,
            "url": self.url,
            "team": self.team,
            "issue_text": self.to_issue_text(),
        }

    def _short_url(self) -> str:
        if len(self.url) > 60:
            return self.url[:57] + "..."
        return self.url


# Metric → team routing
METRIC_TEAMS = {
    "TTFB": "Backend",
    "LCP": "Frontend",
    "FCP": "Frontend",
    "CLS": "Frontend",
    "FID": "Frontend",
    "INP": "Frontend",
}


class PerformanceMonitor:
    """CDP-based Core Web Vitals monitor.

    Usage:
        monitor = PerformanceMonitor(network_profile="4G")
        await monitor.inject(page)
        # ... agent navigates ...
        metrics = await monitor.collect(page, step=5)
        issues = monitor.check_thresholds(metrics)
    """

    def __init__(self, network_profile: str = "4G"):
        self._network_profile = network_profile
        self._thresholds = THRESHOLDS.get(network_profile, THRESHOLDS["4G"])
        self._all_metrics: List[PerformanceMetrics] = []
        self._all_issues: List[PerformanceIssue] = []
        self._injected = False

    async def inject(self, page) -> bool:
        """Inject PerformanceObserver script into the page.

        Args:
            page: browser-use Page object.

        Returns:
            True if injection succeeded.
        """
        try:
            await page.evaluate(PERF_OBSERVER_SCRIPT)
            self._injected = True
            logger.debug("PerformanceMonitor: observer injected")
            return True
        except Exception as e:
            logger.warning(f"PerformanceMonitor inject failed: {e}")
            return False

    async def collect(self, page, step: int = 0, url: str = "") -> Optional[PerformanceMetrics]:
        """Read current performance metrics from the page.

        Args:
            page: browser-use Page object.
            step: Current step number.
            url: Current page URL.

        Returns:
            PerformanceMetrics if data available, None otherwise.
        """
        try:
            raw = await page.evaluate(PERF_READ_SCRIPT)
            if not raw:
                return None

            data = json.loads(raw) if isinstance(raw, str) else raw
            metrics = PerformanceMetrics(
                lcp=data.get("LCP"),
                fid=data.get("FID"),
                cls=data.get("CLS", 0),
                ttfb=data.get("TTFB"),
                fcp=data.get("FCP"),
                inp=data.get("INP"),
                url=url,
                step=step,
            )
            self._all_metrics.append(metrics)
            return metrics

        except Exception as e:
            logger.debug(f"PerformanceMonitor collect failed: {e}")
            return None

    def check_thresholds(self, metrics: Optional[PerformanceMetrics]) -> List[PerformanceIssue]:
        """Check metrics against network-aware thresholds.

        Args:
            metrics: Collected performance metrics.

        Returns:
            List of PerformanceIssue for each threshold violation.
        """
        if not metrics:
            return []

        issues = []
        checks = [
            ("LCP", metrics.lcp),
            ("FCP", metrics.fcp),
            ("TTFB", metrics.ttfb),
            ("FID", metrics.fid),
            ("CLS", metrics.cls),
        ]

        for metric_name, value in checks:
            if value is None:
                continue
            threshold = self._thresholds.get(metric_name)
            if threshold is None:
                continue
            if value > threshold:
                issue = PerformanceIssue(
                    metric_name=metric_name,
                    value=value,
                    threshold=threshold,
                    network_profile=self._network_profile,
                    url=metrics.url,
                    team=METRIC_TEAMS.get(metric_name, "Frontend"),
                )
                issues.append(issue)
                self._all_issues.append(issue)

        return issues

    def get_all_issues(self) -> List[PerformanceIssue]:
        """Get all performance issues captured across the session."""
        return list(self._all_issues)

    def get_issue_texts(self) -> List[str]:
        """Get all issues as human-readable strings."""
        return [i.to_issue_text() for i in self._all_issues]

    def get_summary(self) -> Dict[str, Any]:
        """Get performance summary across all captured metrics."""
        if not self._all_metrics:
            return {"has_data": False}

        # Aggregate: worst values across all measurements
        worst = {}
        for m in self._all_metrics:
            for name, val in [("LCP", m.lcp), ("FCP", m.fcp), ("TTFB", m.ttfb),
                              ("FID", m.fid), ("CLS", m.cls)]:
                if val is not None:
                    if name not in worst or val > worst[name]:
                        worst[name] = val

        return {
            "has_data": True,
            "network_profile": self._network_profile,
            "worst_metrics": {k: round(v, 2) for k, v in worst.items()},
            "thresholds": self._thresholds,
            "total_violations": len(self._all_issues),
            "violations": [i.to_dict() for i in self._all_issues[:10]],
        }
