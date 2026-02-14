"""Registry of all specialist tracer agents."""
from __future__ import annotations

from typing import Any

from backend.investigation.tracers.repo_tools import RepoTools
from backend.investigation.tracers.css_tracer import CSSTracer
from backend.investigation.tracers.component_tracer import ComponentTracer
from backend.investigation.tracers.accessibility_tracer import AccessibilityTracer
from backend.investigation.tracers.infra_tracer import InfraTracer
from backend.investigation.tracers.business_logic_tracer import BusinessLogicTracer
from backend.investigation.tracers.mobile_tracer import MobileTracer
from backend.investigation.tracers.performance_tracer import PerformanceTracer
from backend.investigation.tracers.api_tracer import APITracer
from backend.investigation.tracers.marketing_tracer import MarketingTracer
from backend.investigation.tracers.security_tracer import SecurityTracer
from backend.investigation.tracers.i18n_tracer import I18nTracer
from backend.investigation.tracers.seo_tracer import SEOTracer
from backend.investigation.tracers.animation_tracer import AnimationTracer
from backend.investigation.tracers.form_validation_tracer import FormValidationTracer
from backend.investigation.tracers.navigation_tracer import NavigationTracer
from backend.investigation.tracers.third_party_tracer import ThirdPartyTracer
from backend.investigation.tracers.image_media_tracer import ImageMediaTracer
from backend.investigation.tracers.error_boundary_tracer import ErrorBoundaryTracer
from backend.investigation.tracers.state_persistence_tracer import StatePersistenceTracer
from backend.investigation.tracers.websocket_tracer import WebSocketTracer
from backend.investigation.tracers.typography_tracer import TypographyTracer
from backend.investigation.tracers.dark_mode_tracer import DarkModeTracer
from backend.investigation.tracers.cross_browser_tracer import CrossBrowserTracer
from backend.investigation.tracers.print_tracer import PrintTracer
from backend.investigation.tracers.micro_interaction_tracer import MicroInteractionTracer
from backend.investigation.tracers.content_tracer import ContentTracer

# Category → tracer mapping for supervisor routing
CATEGORY_TRACERS: dict[str, list[str]] = {
    "css_styling":        ["css_tracer", "component_tracer"],
    "accessibility":      ["accessibility_tracer", "component_tracer", "css_tracer"],
    "layout_responsive":  ["mobile_tracer", "css_tracer", "component_tracer"],
    "server_error":       ["infra_tracer", "api_tracer"],
    "performance":        ["performance_tracer", "image_media_tracer"],
    "navigation":         ["navigation_tracer", "component_tracer"],
    "form_validation":    ["form_validation_tracer", "component_tracer", "accessibility_tracer"],
    "animation":          ["animation_tracer", "css_tracer"],
    "typography":         ["typography_tracer", "css_tracer"],
    "image_media":        ["image_media_tracer", "component_tracer"],
    "third_party":        ["third_party_tracer", "security_tracer"],
    "state_persistence":  ["state_persistence_tracer", "business_logic_tracer"],
    "security":           ["security_tracer", "infra_tracer"],
    "i18n":               ["i18n_tracer", "component_tracer"],
    "seo":                ["seo_tracer", "component_tracer"],
    "dark_mode":          ["dark_mode_tracer", "css_tracer"],
    "content_copy":       ["content_tracer", "component_tracer"],
    "error_boundary":     ["error_boundary_tracer", "business_logic_tracer"],
    "websocket":          ["websocket_tracer", "api_tracer"],
    "micro_interaction":  ["micro_interaction_tracer", "css_tracer", "component_tracer"],
    "business_logic":     ["business_logic_tracer", "component_tracer"],
    "api_network":        ["api_tracer", "infra_tracer"],
    "marketing":          ["marketing_tracer", "component_tracer"],
    "print":              ["print_tracer", "css_tracer"],
    "cross_browser":      ["cross_browser_tracer", "css_tracer"],
    "unknown":            ["css_tracer", "component_tracer", "business_logic_tracer"],
}

ALL_TRACER_CLASSES: dict[str, type] = {
    "css_tracer": CSSTracer,
    "component_tracer": ComponentTracer,
    "accessibility_tracer": AccessibilityTracer,
    "infra_tracer": InfraTracer,
    "business_logic_tracer": BusinessLogicTracer,
    "mobile_tracer": MobileTracer,
    "performance_tracer": PerformanceTracer,
    "api_tracer": APITracer,
    "marketing_tracer": MarketingTracer,
    "security_tracer": SecurityTracer,
    "i18n_tracer": I18nTracer,
    "seo_tracer": SEOTracer,
    "animation_tracer": AnimationTracer,
    "form_validation_tracer": FormValidationTracer,
    "navigation_tracer": NavigationTracer,
    "third_party_tracer": ThirdPartyTracer,
    "image_media_tracer": ImageMediaTracer,
    "error_boundary_tracer": ErrorBoundaryTracer,
    "state_persistence_tracer": StatePersistenceTracer,
    "websocket_tracer": WebSocketTracer,
    "typography_tracer": TypographyTracer,
    "dark_mode_tracer": DarkModeTracer,
    "cross_browser_tracer": CrossBrowserTracer,
    "print_tracer": PrintTracer,
    "micro_interaction_tracer": MicroInteractionTracer,
    "content_tracer": ContentTracer,
}


def get_tracers_for_category(category: str) -> list[str]:
    """Return the tracer names appropriate for an issue category."""
    return CATEGORY_TRACERS.get(category, CATEGORY_TRACERS["unknown"])


def create_tracer(name: str, repo_tools: RepoTools, llm_client: Any | None = None):
    """Instantiate a tracer by name."""
    cls = ALL_TRACER_CLASSES.get(name)
    if not cls:
        raise ValueError(f"Unknown tracer: {name}")
    return cls(repo_tools, llm_client)
