import pytest
from backend.investigation.state import InvestigationState, TracerResult, CodeLocation
from backend.investigation.graph import build_investigation_graph


def test_investigation_state_creation():
    state = InvestigationState(
        issue_id="ISSUE-001",
        issue_text="Font too small",
        issue_category="css_styling",
        cdp_evidence={},
        repo_path="/tmp/repo",
        repo_info={"owner": "user", "repo": "app", "sha": "abc123", "framework": "nextjs"},
        search_plan={},
        agents_to_invoke=[],
        tracer_results=[],
        verified_location=None,
        fix_proposal=None,
        developer_decision=None,
        pr_url=None,
        regression_result=None,
        memory_stored=False,
        errors=[],
        retry_count=0,
    )
    assert state["issue_id"] == "ISSUE-001"


def test_build_graph_compiles():
    graph = build_investigation_graph()
    assert graph is not None
    compiled = graph.compile()
    assert compiled is not None


def test_tracer_result_creation():
    result = TracerResult(
        tracer_name="css_tracer",
        file_path="src/styles/signup.module.css",
        line_number=67,
        code_snippet=".signup-btn { font-size: 12px; }",
        confidence=0.9,
        explanation="CDP traced font-size to this rule",
    )
    assert result.tracer_name == "css_tracer"
    assert result.confidence == 0.9


def test_code_location_creation():
    loc = CodeLocation(
        file_path="src/styles/signup.module.css",
        line_number=67,
        code_snippet=".signup-btn { font-size: 12px; }",
        confidence=0.9,
        explanation="Verified by cross-verifier",
        tracer_source="css_tracer",
    )
    assert loc.file_path == "src/styles/signup.module.css"
    assert loc.line_number == 67
