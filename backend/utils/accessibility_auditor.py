"""
Accessibility Auditor — axe-core-based WCAG violation detection.

Injects axe-core into the browser page via CDP and runs accessibility audits.
Violations are classified by severity and converted into issues for the agent pipeline.

axe-core is loaded from CDN on first use and cached in-memory for the process lifetime.
"""
import json
import logging
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

# axe-core CDN URL (pinned version for stability)
AXE_CORE_CDN = "https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.10.2/axe.min.js"

# In-memory cache for the axe-core script (loaded once per process)
_axe_script_cache: Optional[str] = None

# Map axe severity to Versus.AI severity
SEVERITY_MAP = {
    "critical": "P0",
    "serious": "P1",
    "moderate": "P2",
    "minor": "P2",
}

# Inject axe-core script into the page
INJECT_SCRIPT_TEMPLATE = """
(() => {{
  if (window.axe) return 'already_loaded';
  {axe_script}
  return window.axe ? 'loaded' : 'failed';
}})();
"""

# Run axe-core audit
RUN_AUDIT_SCRIPT = """
(() => {
  if (!window.axe) return JSON.stringify({error: 'axe not loaded'});
  return axe.run().then(results => {
    // Only return violations (not passes/incomplete/inapplicable)
    const violations = results.violations.map(v => ({
      id: v.id,
      impact: v.impact,
      description: v.description,
      help: v.help,
      helpUrl: v.helpUrl,
      tags: v.tags.filter(t => t.startsWith('wcag')),
      nodes_count: v.nodes.length,
      // Include first affected node's selector for debugging
      first_selector: v.nodes.length > 0 ? v.nodes[0].target.join(' > ') : '',
      first_html: v.nodes.length > 0 ? (v.nodes[0].html || '').substring(0, 200) : '',
    }));
    return JSON.stringify({violations: violations, total: violations.length});
  }).catch(err => JSON.stringify({error: err.message}));
})();
"""


class AccessibilityViolation:
    """A single accessibility violation from axe-core."""

    __slots__ = (
        "rule_id", "impact", "severity", "description", "help_text",
        "help_url", "wcag_tags", "nodes_count", "first_selector",
        "first_html",
    )

    def __init__(
        self,
        rule_id: str,
        impact: str,
        description: str,
        help_text: str,
        help_url: str = "",
        wcag_tags: Optional[List[str]] = None,
        nodes_count: int = 0,
        first_selector: str = "",
        first_html: str = "",
    ):
        self.rule_id = rule_id
        self.impact = impact
        self.severity = SEVERITY_MAP.get(impact, "P2")
        self.description = description
        self.help_text = help_text
        self.help_url = help_url
        self.wcag_tags = wcag_tags or []
        self.nodes_count = nodes_count
        self.first_selector = first_selector
        self.first_html = first_html

    def to_issue_text(self) -> str:
        """Convert to human-readable issue string."""
        wcag = f" ({', '.join(self.wcag_tags)})" if self.wcag_tags else ""
        count = f" — {self.nodes_count} elements affected" if self.nodes_count > 1 else ""
        return f"Accessibility: {self.help_text}{wcag}{count} — UX/Frontend issue"

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "impact": self.impact,
            "severity": self.severity,
            "description": self.description,
            "help": self.help_text,
            "help_url": self.help_url,
            "wcag_tags": self.wcag_tags,
            "nodes_count": self.nodes_count,
            "first_selector": self.first_selector,
        }


async def _fetch_axe_script() -> Optional[str]:
    """Fetch axe-core script from CDN (with caching)."""
    global _axe_script_cache
    if _axe_script_cache:
        return _axe_script_cache

    try:
        import aiohttp
        async with aiohttp.ClientSession() as session:
            async with session.get(AXE_CORE_CDN, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status == 200:
                    _axe_script_cache = await resp.text()
                    logger.info(f"axe-core loaded from CDN ({len(_axe_script_cache)} chars)")
                    return _axe_script_cache
                else:
                    logger.warning(f"Failed to fetch axe-core: HTTP {resp.status}")
    except ImportError:
        # Fallback: try httpx or urllib
        try:
            import httpx
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(AXE_CORE_CDN)
                if resp.status_code == 200:
                    _axe_script_cache = resp.text
                    logger.info(f"axe-core loaded via httpx ({len(_axe_script_cache)} chars)")
                    return _axe_script_cache
        except ImportError:
            import urllib.request
            try:
                with urllib.request.urlopen(AXE_CORE_CDN, timeout=15) as resp:
                    _axe_script_cache = resp.read().decode('utf-8')
                    logger.info(f"axe-core loaded via urllib ({len(_axe_script_cache)} chars)")
                    return _axe_script_cache
            except Exception as e:
                logger.error(f"All axe-core fetch methods failed: {e}")
    except Exception as e:
        logger.error(f"Failed to fetch axe-core: {e}")

    return None


class AccessibilityAuditor:
    """axe-core-based accessibility auditor.

    Usage:
        auditor = AccessibilityAuditor()
        await auditor.inject(page)
        violations = await auditor.audit(page)
        issues = [v.to_issue_text() for v in violations]
    """

    def __init__(self, max_violations: int = 20):
        """Initialize auditor.

        Args:
            max_violations: Cap on violations to return per audit (prevents noise).
        """
        self._max_violations = max_violations
        self._injected = False
        self._all_violations: List[AccessibilityViolation] = []
        self._seen_rules: set = set()  # Dedup across multiple audits

    async def inject(self, page) -> bool:
        """Inject axe-core into the page.

        Args:
            page: browser-use Page object.

        Returns:
            True if injection succeeded.
        """
        try:
            axe_script = await _fetch_axe_script()
            if not axe_script:
                logger.warning("AccessibilityAuditor: could not load axe-core")
                return False

            inject_js = INJECT_SCRIPT_TEMPLATE.format(axe_script=axe_script)
            result = await page.evaluate(inject_js)

            if result in ("loaded", "already_loaded"):
                self._injected = True
                logger.debug(f"AccessibilityAuditor: axe-core {result}")
                return True
            else:
                logger.warning(f"AccessibilityAuditor: injection returned {result}")
                return False

        except Exception as e:
            logger.warning(f"AccessibilityAuditor inject failed: {e}")
            return False

    async def audit(self, page) -> List[AccessibilityViolation]:
        """Run axe-core audit on the current page.

        Args:
            page: browser-use Page object.

        Returns:
            List of AccessibilityViolation objects.
        """
        if not self._injected:
            success = await self.inject(page)
            if not success:
                return []

        try:
            raw = await page.evaluate(RUN_AUDIT_SCRIPT)
            if not raw:
                return []

            data = json.loads(raw) if isinstance(raw, str) else raw

            if "error" in data:
                logger.warning(f"axe-core audit error: {data['error']}")
                return []

            violations = []
            for v in data.get("violations", [])[:self._max_violations]:
                # Dedup: skip rules we've already reported in this session
                if v["id"] in self._seen_rules:
                    continue
                self._seen_rules.add(v["id"])

                violation = AccessibilityViolation(
                    rule_id=v["id"],
                    impact=v.get("impact", "minor"),
                    description=v.get("description", ""),
                    help_text=v.get("help", v.get("description", "")),
                    help_url=v.get("helpUrl", ""),
                    wcag_tags=v.get("tags", []),
                    nodes_count=v.get("nodes_count", 0),
                    first_selector=v.get("first_selector", ""),
                    first_html=v.get("first_html", ""),
                )
                violations.append(violation)
                self._all_violations.append(violation)

            if violations:
                logger.info(
                    f"AccessibilityAuditor: {len(violations)} new violations "
                    f"(total: {len(self._all_violations)})"
                )

            return violations

        except Exception as e:
            logger.warning(f"AccessibilityAuditor audit failed: {e}")
            return []

    def get_all_violations(self) -> List[AccessibilityViolation]:
        """Get all violations captured across the session."""
        return list(self._all_violations)

    def get_issue_texts(self) -> List[str]:
        """Get all violations as human-readable strings."""
        return [v.to_issue_text() for v in self._all_violations]

    def get_summary(self) -> Dict[str, Any]:
        """Get accessibility audit summary."""
        if not self._all_violations:
            return {"total_violations": 0, "has_issues": False}

        by_severity = {}
        for v in self._all_violations:
            by_severity[v.severity] = by_severity.get(v.severity, 0) + 1

        by_impact = {}
        for v in self._all_violations:
            by_impact[v.impact] = by_impact.get(v.impact, 0) + 1

        return {
            "total_violations": len(self._all_violations),
            "has_issues": True,
            "by_severity": by_severity,
            "by_impact": by_impact,
            "violations": [v.to_dict() for v in self._all_violations[:15]],
        }
