"""
Specialized mental faculties for per-archetype cognitive differentiation.
Papers: Mobile-Agent-v2, TinyTroupe
"""
import logging
from typing import Dict, Any

from backend.utils.hybrid_page_context import PageContext
from backend.utils.mental_faculties import StepContext

logger = logging.getLogger(__name__)


class ContrastAnalyzer:
    """Accessibility faculty: flags low-contrast text and small touch targets.

    Reads: page_context.small_text_count, buttons, links
    Writes: state["pending_issues"] (appends), state["contrast_score"]
    """

    def process(self, context: StepContext, state: Dict[str, Any]) -> None:
        if not context.page_context:
            return

        pc = context.page_context
        issues = state.setdefault("pending_issues", [])

        # Small text detection (proxy for contrast issues)
        if pc.small_text_count > 5:
            issues.append(f"Found {pc.small_text_count} elements with text smaller than 16px - hard to read")

        # Touch target analysis: buttons with very short labels are likely small
        small_buttons = [b for b in pc.buttons if len(b) < 3]
        if small_buttons:
            issues.append(f"Found {len(small_buttons)} buttons with very short labels (possibly small touch targets)")

        # Images without alt text
        images_without_alt = sum(1 for img in pc.images if not img.alt)
        if images_without_alt > 0:
            issues.append(f"{images_without_alt} images missing alt text - accessibility barrier")

        # Score: 0 (good) to 10 (bad)
        score = min(10.0, pc.small_text_count * 0.5 + images_without_alt * 1.0)
        state["contrast_score"] = score

        # Blend into objective metric
        existing = state.get("objective_metric", 0.0)
        state["objective_metric"] = 0.6 * existing + 0.4 * score


class ReadabilityScorer:
    """Accessibility faculty: heading hierarchy violations and text density.

    Reads: page_context.headings, simplified_html
    Writes: state["pending_issues"] (appends), state["readability_score"]
    """

    def process(self, context: StepContext, state: Dict[str, Any]) -> None:
        if not context.page_context:
            return

        pc = context.page_context
        issues = state.setdefault("pending_issues", [])
        score = 0.0

        # Check heading hierarchy
        if pc.headings:
            levels = []
            for h in pc.headings:
                if h.startswith("h") and ":" in h:
                    try:
                        level = int(h[1:h.index(":")])
                        levels.append(level)
                    except (ValueError, IndexError):
                        pass

            # Check for hierarchy violations (e.g., h3 before h2)
            for i in range(1, len(levels)):
                if levels[i] > levels[i-1] + 1:
                    issues.append(f"Heading hierarchy violation: h{levels[i]} after h{levels[i-1]} (skipped level)")
                    score += 2.0
                    break

        # No headings at all on a content page
        if not pc.headings and len(pc.simplified_html) > 500:
            issues.append("Page has substantial content but no headings - poor readability structure")
            score += 3.0

        # Text density check via simplified_html length vs interactive elements
        total_interactive = len(pc.form_fields) + len(pc.buttons) + len(pc.links)
        if len(pc.simplified_html) > 2000 and total_interactive < 3:
            issues.append("Text-heavy page with few interactive elements - overwhelming for low-literacy users")
            score += 2.0

        state["readability_score"] = min(10.0, score)


class PerformanceBudget:
    """Speed faculty: tracks cumulative load time and per-step budget.

    Reads: page_context.page_load_time_ms
    Writes: state["pending_issues"] (appends), state["time_budget_remaining"]
    """

    TOTAL_BUDGET_MS = 30000  # 30 seconds total budget
    PER_STEP_BUDGET_MS = 3000  # 3 seconds per step

    def process(self, context: StepContext, state: Dict[str, Any]) -> None:
        if not context.page_context:
            return

        pc = context.page_context
        issues = state.setdefault("pending_issues", [])

        load_time = pc.page_load_time_ms or 0.0

        # Track cumulative time
        cumulative = state.get("cumulative_load_time_ms", 0)
        cumulative += load_time
        state["cumulative_load_time_ms"] = cumulative

        # Per-step budget violation
        if load_time > self.PER_STEP_BUDGET_MS:
            issues.append(
                f"Page load took {load_time:.0f}ms - exceeds {self.PER_STEP_BUDGET_MS}ms budget"
            )

        # Total budget tracking
        remaining = max(0, self.TOTAL_BUDGET_MS - cumulative)
        state["time_budget_remaining"] = remaining

        if remaining <= 0 and cumulative > self.TOTAL_BUDGET_MS:
            issues.append(
                f"Total time budget exhausted ({cumulative}ms / {self.TOTAL_BUDGET_MS}ms) - "
                f"unacceptable for speed-focused user"
            )

        # Score based on budget consumption (0 = fast, 10 = exhausted)
        budget_ratio = min(1.0, cumulative / self.TOTAL_BUDGET_MS)
        score = budget_ratio * 10.0

        existing = state.get("objective_metric", 0.0)
        state["objective_metric"] = 0.6 * existing + 0.4 * score


class FormComplexityAnalyzer:
    """Speed faculty: detects overly complex forms and multi-page flow.

    Reads: page_context.form_fields, buttons
    Writes: state["pending_issues"] (appends), state["form_complexity_score"]
    """

    MAX_FIELDS_PER_PAGE = 6

    def process(self, context: StepContext, state: Dict[str, Any]) -> None:
        if not context.page_context:
            return

        pc = context.page_context
        issues = state.setdefault("pending_issues", [])

        # Track total fields across all pages
        total_fields = state.get("total_fields_seen", 0)
        total_fields += len(pc.form_fields)
        state["total_fields_seen"] = total_fields

        # Track form pages
        form_pages = state.get("form_page_count", 0)
        if pc.form_fields:
            form_pages += 1
            state["form_page_count"] = form_pages

        # Too many fields on one page
        if len(pc.form_fields) > self.MAX_FIELDS_PER_PAGE:
            issues.append(
                f"Form has {len(pc.form_fields)} fields on this page - "
                f"more than {self.MAX_FIELDS_PER_PAGE} feels overwhelming"
            )

        # Multi-page form detection
        if form_pages > 3:
            issues.append(
                f"This is form page {form_pages} - too many steps in the signup flow"
            )

        # Score
        complexity = min(10.0, len(pc.form_fields) * 1.0 + form_pages * 0.5)
        state["form_complexity_score"] = complexity


class PrivacyAuditor:
    """Security faculty: detects known trackers and fingerprinting.

    Reads: page_context.third_party_domains, sensitive_fields
    Writes: state["pending_issues"] (appends), state["privacy_risk_score"]
    """

    KNOWN_TRACKERS = {
        "google-analytics", "googletagmanager", "facebook", "fbcdn",
        "doubleclick", "hotjar", "mixpanel", "segment", "amplitude",
        "fullstory", "mouseflow", "crazyegg", "optimizely",
    }

    def process(self, context: StepContext, state: Dict[str, Any]) -> None:
        if not context.page_context:
            return

        pc = context.page_context
        issues = state.setdefault("pending_issues", [])
        tracker_count = 0

        # Check third-party domains against known trackers
        for domain in pc.third_party_domains:
            domain_lower = domain.lower()
            for tracker in self.KNOWN_TRACKERS:
                if tracker in domain_lower:
                    tracker_count += 1
                    break

        if tracker_count > 3:
            issues.append(
                f"Page loads {tracker_count} known tracking services - excessive surveillance"
            )
        elif tracker_count > 0:
            issues.append(
                f"Page loads {tracker_count} tracking service(s) - worth noting for privacy"
            )

        # No HTTPS
        if not pc.is_https:
            issues.append("Page is not served over HTTPS - security risk for sensitive data")

        # No privacy policy
        if not pc.has_privacy_policy_link and pc.sensitive_fields:
            issues.append("Collects sensitive data but no visible privacy policy link")

        # Score
        score = min(10.0, tracker_count * 2.0 + (0 if pc.is_https else 3.0) + (3.0 if not pc.has_privacy_policy_link and pc.sensitive_fields else 0.0))
        state["privacy_risk_score"] = score

        existing = state.get("objective_metric", 0.0)
        state["objective_metric"] = 0.6 * existing + 0.4 * score


class DataExposureTracker:
    """Security faculty: sensitive data in URLs, unencrypted forms.

    Reads: page_context.sensitive_fields, URL params
    Writes: state["pending_issues"] (appends), state["data_exposure_events"]
    """

    SENSITIVE_PARAM_PATTERNS = ["password", "token", "secret", "ssn", "credit", "card", "cvv", "pin"]

    def process(self, context: StepContext, state: Dict[str, Any]) -> None:
        if not context.page_context:
            return

        pc = context.page_context
        issues = state.setdefault("pending_issues", [])
        exposures = state.get("data_exposure_events", 0)

        # Check for sensitive data in URL parameters
        url_lower = context.url.lower()
        if "?" in url_lower:
            params_str = url_lower.split("?", 1)[1]
            for pattern in self.SENSITIVE_PARAM_PATTERNS:
                if pattern in params_str:
                    issues.append(f"Sensitive data '{pattern}' exposed in URL parameters")
                    exposures += 1

        # Check for sensitive form fields on non-HTTPS
        if pc.sensitive_fields and not pc.is_https:
            issues.append(
                f"Collecting sensitive data ({', '.join(pc.sensitive_fields[:3])}) over unencrypted connection"
            )
            exposures += 1

        state["data_exposure_events"] = exposures
