"""Rich evidence captured at the moment of UX issue detection via CDP."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Optional


class IssueCategory(str, Enum):
    CSS_STYLING = "css_styling"
    ACCESSIBILITY = "accessibility"
    LAYOUT_RESPONSIVE = "layout_responsive"
    INTERACTION = "interaction"
    PERFORMANCE = "performance"
    SERVER_ERROR = "server_error"
    NAVIGATION = "navigation"
    FORM_VALIDATION = "form_validation"
    ANIMATION = "animation"
    TYPOGRAPHY = "typography"
    IMAGE_MEDIA = "image_media"
    THIRD_PARTY = "third_party"
    STATE_PERSISTENCE = "state_persistence"
    SECURITY = "security"
    I18N = "i18n"
    SEO = "seo"
    DARK_MODE = "dark_mode"
    CONTENT_COPY = "content_copy"
    ERROR_BOUNDARY = "error_boundary"
    WEBSOCKET = "websocket"
    CROSS_BROWSER = "cross_browser"
    PRINT = "print"
    MICRO_INTERACTION = "micro_interaction"
    MARKETING = "marketing"
    BUSINESS_LOGIC = "business_logic"
    API_NETWORK = "api_network"
    UNKNOWN = "unknown"


@dataclass
class CSSRuleMatch:
    """A CSS rule that matches the problematic element."""
    selector: str
    property_name: str
    property_value: str
    stylesheet_url: Optional[str] = None
    source_line: Optional[int] = None
    source_column: Optional[int] = None
    specificity: tuple = (0, 0, 0)
    is_inline: bool = False
    media_query: Optional[str] = None


@dataclass
class IssueEvidence:
    """Rich evidence captured at the moment of issue detection via CDP."""
    # What was detected
    issue_text: str
    issue_category: IssueCategory

    # The problematic element
    element_selector: str
    element_classes: list[str]
    element_id: Optional[str]
    element_tag: str
    element_text: str
    element_dom_path: str
    element_attributes: dict[str, str]
    element_bounding_box: dict[str, float]

    # Style evidence (from CDP CSS domain)
    computed_styles: dict[str, str]
    matched_css_rules: list[CSSRuleMatch]

    # Framework detection
    framework: Optional[str]
    component_name: Optional[str]

    # Context
    page_url: str
    viewport: dict[str, int]
    screenshot_b64: str

    # Timing
    step_number: int
    timestamp: str

    # Optional enrichment
    network_errors: list[dict] = field(default_factory=list)
    console_errors: list[str] = field(default_factory=list)
    performance_entries: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["issue_category"] = self.issue_category.value
        d["matched_css_rules"] = [asdict(r) for r in self.matched_css_rules]
        return d
