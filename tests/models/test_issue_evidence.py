import pytest
from backend.models.issue_evidence import (
    CSSRuleMatch, IssueEvidence, IssueCategory
)

def test_css_rule_match_creation():
    rule = CSSRuleMatch(
        selector=".signup-btn",
        property_name="font-size",
        property_value="12px",
        stylesheet_url="signup.module.css",
        source_line=67,
        source_column=2,
        specificity=(0, 1, 0),
        is_inline=False,
        media_query=None,
    )
    assert rule.selector == ".signup-btn"
    assert rule.source_line == 67

def test_issue_evidence_creation():
    evidence = IssueEvidence(
        issue_text="Font size too small on signup button",
        issue_category=IssueCategory.CSS_STYLING,
        element_selector="button.signup-btn",
        element_classes=["signup-btn", "btn-primary", "text-sm"],
        element_id="signup-submit",
        element_tag="button",
        element_text="Create Account",
        element_dom_path="html > body > div#root > main > form > button",
        element_attributes={"data-testid": "signup-btn"},
        element_bounding_box={"x": 200, "y": 450, "w": 120, "h": 36},
        computed_styles={"font-size": "12px", "color": "#333"},
        matched_css_rules=[],
        framework=None,
        component_name=None,
        page_url="https://example.com/signup",
        viewport={"width": 375, "height": 812},
        screenshot_b64="",
        step_number=5,
        timestamp="2026-02-14T10:00:00Z",
    )
    assert evidence.issue_category == IssueCategory.CSS_STYLING
    assert "signup-btn" in evidence.element_classes

def test_issue_evidence_to_dict():
    evidence = IssueEvidence(
        issue_text="Test",
        issue_category=IssueCategory.ACCESSIBILITY,
        element_selector="div",
        element_classes=[],
        element_id=None,
        element_tag="div",
        element_text="",
        element_dom_path="html > body > div",
        element_attributes={},
        element_bounding_box={},
        computed_styles={},
        matched_css_rules=[],
        framework=None,
        component_name=None,
        page_url="https://example.com",
        viewport={"width": 1920, "height": 1080},
        screenshot_b64="",
        step_number=1,
        timestamp="2026-02-14T10:00:00Z",
    )
    d = evidence.to_dict()
    assert d["issue_category"] == "accessibility"
    assert "element_selector" in d
