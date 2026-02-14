import pytest
from unittest.mock import AsyncMock
from backend.utils.cdp_evidence_collector import CDPEvidenceCollector
from backend.models.issue_evidence import IssueEvidence, IssueCategory


@pytest.mark.asyncio
async def test_collect_element_evidence_basic():
    """Collector returns IssueEvidence with element data."""
    mock_page = AsyncMock()
    mock_page.evaluate = AsyncMock(return_value={
        "selector": "button.signup-btn",
        "classes": ["signup-btn", "text-sm"],
        "id": "submit",
        "tag": "BUTTON",
        "text": "Sign Up",
        "domPath": "html > body > form > button",
        "attributes": {"data-testid": "signup-btn"},
        "boundingBox": {"x": 100, "y": 200, "width": 120, "height": 40},
        "computedStyles": {"font-size": "12px"},
        "framework": "react",
        "componentName": "SignupForm",
    })

    collector = CDPEvidenceCollector(mock_page)
    evidence = await collector.collect_element_evidence(
        issue_text="Font too small",
        element_selector="button.signup-btn",
        page_url="https://example.com/signup",
        step_number=5,
    )

    assert isinstance(evidence, IssueEvidence)
    assert evidence.element_selector == "button.signup-btn"
    assert evidence.element_tag == "BUTTON"
    assert evidence.computed_styles["font-size"] == "12px"


@pytest.mark.asyncio
async def test_collect_css_rules():
    """Collector extracts CSS rules when CDP client is available."""
    mock_page = AsyncMock()
    mock_page.evaluate = AsyncMock(return_value={
        "selector": "div", "classes": [], "id": None, "tag": "DIV",
        "text": "", "domPath": "html > body > div", "attributes": {},
        "boundingBox": {}, "computedStyles": {}, "framework": None,
        "componentName": None,
    })

    mock_client = AsyncMock()
    mock_page._client = mock_client
    mock_page.session_id = "sess-1"

    mock_client.send_raw = AsyncMock(side_effect=[
        {"root": {"nodeId": 1}},
        {"nodeId": 5},
        {"matchedCSSRules": [{
            "rule": {
                "selectorList": {"selectors": [{"text": ".test"}]},
                "style": {
                    "cssProperties": [{
                        "name": "font-size",
                        "value": "12px",
                        "range": {"startLine": 10, "startColumn": 2},
                    }],
                    "styleSheetId": "sheet-1",
                },
                "origin": "regular",
            },
        }]},
        {"text": ".test { font-size: 12px; }", "sourceURL": "styles.css"},
    ])

    collector = CDPEvidenceCollector(mock_page)
    rules = await collector._collect_css_rules("div", mock_client, "sess-1")

    assert len(rules) >= 1
    assert rules[0].selector == ".test"
    assert rules[0].property_name == "font-size"
    assert rules[0].source_line == 10


@pytest.mark.asyncio
async def test_classify_issue_category():
    collector = CDPEvidenceCollector(AsyncMock())
    assert collector._classify_issue("font size too small") == IssueCategory.CSS_STYLING
    assert collector._classify_issue("button not accessible") == IssueCategory.ACCESSIBILITY
    assert collector._classify_issue("500 internal server error") == IssueCategory.SERVER_ERROR
    assert collector._classify_issue("page loads slowly") == IssueCategory.PERFORMANCE
    assert collector._classify_issue("something random") == IssueCategory.UNKNOWN
