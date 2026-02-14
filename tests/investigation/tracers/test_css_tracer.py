import pytest
import os, tempfile
from backend.investigation.tracers.css_tracer import CSSTracer
from backend.investigation.tracers.repo_tools import RepoTools

@pytest.fixture
def css_repo():
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "src", "styles"), exist_ok=True)
        with open(os.path.join(d, "src", "styles", "signup.module.css"), "w") as f:
            f.write(".signup-btn {\n  font-size: 12px;\n  color: #333;\n  padding: 8px 16px;\n}\n")
        with open(os.path.join(d, "tailwind.config.js"), "w") as f:
            f.write("module.exports = {\n  theme: { extend: { fontSize: { 'xs': '0.75rem' } } }\n}\n")
        os.makedirs(os.path.join(d, "src", "styles"), exist_ok=True)
        with open(os.path.join(d, "src", "styles", "variables.css"), "w") as f:
            f.write(":root {\n  --font-size-sm: 12px;\n  --font-size-md: 16px;\n}\n")
        yield d

@pytest.mark.asyncio
async def test_css_tracer_finds_direct_rule(css_repo):
    tools = RepoTools(css_repo)
    tracer = CSSTracer(tools)
    result = await tracer.trace(
        issue_text="Font size too small on signup button",
        issue_category="css_styling",
        cdp_evidence={
            "element_selector": ".signup-btn",
            "element_classes": ["signup-btn"],
            "computed_styles": {"font-size": "12px"},
            "matched_css_rules": [{
                "selector": ".signup-btn",
                "property_name": "font-size",
                "property_value": "12px",
                "stylesheet_url": "signup.module.css",
                "source_line": 2,
            }],
        },
        search_plan={},
    )
    assert result.file_path is not None
    assert "signup.module.css" in result.file_path
    assert result.line_number == 2
    assert result.confidence > 0.5

@pytest.mark.asyncio
async def test_css_tracer_searches_by_class(css_repo):
    tools = RepoTools(css_repo)
    tracer = CSSTracer(tools)
    result = await tracer.trace(
        issue_text="Font size too small",
        issue_category="css_styling",
        cdp_evidence={
            "element_selector": ".signup-btn",
            "element_classes": ["signup-btn"],
            "computed_styles": {"font-size": "12px"},
            "matched_css_rules": [],
        },
        search_plan={},
    )
    assert result.file_path is not None
    assert result.confidence > 0
