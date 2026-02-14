"""
MetricStrategy - Per-archetype objective metric computation.

Phase 2 of the Persona Engine transformation. Each strategy computes an
objective metric score (0-10) from PageContext signals and detects
archetype-specific UX issues.

Uses the Strategy pattern: PersonaStateManager receives a MetricStrategy
via constructor injection and delegates metric computation to it.
"""
from abc import ABC, abstractmethod

from backend.utils.hybrid_page_context import PageContext


class MetricStrategy(ABC):
    """Abstract base for archetype-specific metric computation."""

    @abstractmethod
    def compute_objective(self, ctx: PageContext) -> float:
        """Compute objective metric from page signals.

        Returns:
            Float 0.0-10.0 representing objective metric score.
        """
        ...

    @abstractmethod
    def detect_issues(self, ctx: PageContext) -> list[str]:
        """Detect archetype-specific UX issues from page signals.

        Returns:
            List of human-readable issue descriptions.
        """
        ...


class DefaultMetricStrategy(MetricStrategy):
    """Safe fallback for unknown archetypes. Returns neutral values."""

    def compute_objective(self, ctx: PageContext) -> float:
        return 0.0

    def detect_issues(self, ctx: PageContext) -> list[str]:
        return []


class AccessibilityMetricStrategy(MetricStrategy):
    """Margaret's perspective: small text, missing labels, poor contrast."""

    def compute_objective(self, ctx: PageContext) -> float:
        score = 0.0
        # Small text penalty: each small text element adds 0.5
        score += min(ctx.small_text_count * 0.5, 4.0)
        # Missing labels penalty: each missing label adds 0.7
        score += min(ctx.missing_labels_count * 0.7, 3.0)
        # Too many form fields penalty (cognitive overload)
        if len(ctx.form_fields) > 8:
            score += min((len(ctx.form_fields) - 8) * 0.3, 2.0)
        # Lack of ARIA landmarks
        if len(ctx.aria_landmarks) == 0 and len(ctx.form_fields) > 3:
            score += 1.0
        return min(score, 10.0)

    def detect_issues(self, ctx: PageContext) -> list[str]:
        issues = []
        if ctx.small_text_count > 3:
            issues.append(f"Found {ctx.small_text_count} elements with text smaller than 16px")
        if ctx.missing_labels_count > 0:
            issues.append(f"Found {ctx.missing_labels_count} form fields without labels")
        if len(ctx.form_fields) > 8:
            issues.append(f"Form has {len(ctx.form_fields)} fields — may be overwhelming")
        if len(ctx.aria_landmarks) == 0 and len(ctx.form_fields) > 3:
            issues.append("No ARIA landmarks detected on a form-heavy page")
        return issues


class SpeedMetricStrategy(MetricStrategy):
    """Alex's perspective: load times, excessive fields, resource bloat."""

    def compute_objective(self, ctx: PageContext) -> float:
        score = 0.0
        # Load time penalty
        if ctx.page_load_time_ms is not None:
            if ctx.page_load_time_ms > 5000:
                score += 4.0
            elif ctx.page_load_time_ms > 3000:
                score += 3.0
            elif ctx.page_load_time_ms > 2000:
                score += 2.0
            elif ctx.page_load_time_ms > 1000:
                score += 1.0
        # Too many form fields (wasted time) — threshold 8 to ignore typical hidden/utility inputs
        if len(ctx.form_fields) > 8:
            score += min((len(ctx.form_fields) - 8) * 0.4, 3.0)
        # Resource bloat
        if ctx.resource_count > 100:
            score += 2.0
        elif ctx.resource_count > 50:
            score += 1.0
        return min(score, 10.0)

    def detect_issues(self, ctx: PageContext) -> list[str]:
        issues = []
        if ctx.page_load_time_ms is not None and ctx.page_load_time_ms > 2000:
            issues.append(f"Page load time: {ctx.page_load_time_ms:.0f}ms (over 2s threshold)")
        if len(ctx.form_fields) > 8:
            issues.append(f"Signup requires {len(ctx.form_fields)} fields — too many steps")
        if ctx.resource_count > 50:
            issues.append(f"Page loads {ctx.resource_count} resources — bloated")
        return issues


class SecurityMetricStrategy(MetricStrategy):
    """David's perspective: HTTPS, privacy policy, sensitive data, trackers."""

    def compute_objective(self, ctx: PageContext) -> float:
        score = 0.0
        # HTTP penalty (critical)
        if not ctx.is_https:
            score += 4.0
        # No privacy policy
        if not ctx.has_privacy_policy_link:
            score += 2.0
        # Sensitive fields present
        score += min(len(ctx.sensitive_fields) * 0.5, 2.0)
        # Excessive third-party trackers
        if len(ctx.third_party_domains) > 20:
            score += 2.0
        elif len(ctx.third_party_domains) > 10:
            score += 1.5
        elif len(ctx.third_party_domains) > 5:
            score += 1.0
        return min(score, 10.0)

    def detect_issues(self, ctx: PageContext) -> list[str]:
        issues = []
        if not ctx.is_https:
            issues.append("Page served over HTTP — not secure")
        if not ctx.has_privacy_policy_link:
            issues.append("No privacy policy link found on page")
        if len(ctx.sensitive_fields) > 0:
            field_names = [sf.name or sf.element_type or sf.tag or "unknown" for sf in ctx.sensitive_fields]
            issues.append(f"Sensitive data fields detected: {', '.join(field_names)}")
        if len(ctx.third_party_domains) > 10:
            issues.append(f"Page connects to {len(ctx.third_party_domains)} third-party domains")
        return issues


# Factory mapping: archetype string -> strategy class
METRIC_STRATEGIES: dict[str, type[MetricStrategy]] = {
    "accessibility_focused": AccessibilityMetricStrategy,
    "speed_focused": SpeedMetricStrategy,
    "security_focused": SecurityMetricStrategy,
}


def get_strategy(archetype: str) -> MetricStrategy:
    """Get the appropriate MetricStrategy for an archetype.

    Falls back to DefaultMetricStrategy for unknown archetypes.
    """
    cls = METRIC_STRATEGIES.get(archetype, DefaultMetricStrategy)
    return cls()
