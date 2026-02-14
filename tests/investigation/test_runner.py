import pytest
from backend.investigation.runner import InvestigationRunner


@pytest.mark.asyncio
async def test_runner_processes_single_issue():
    runner = InvestigationRunner(repo_path="/tmp/repo", repo_info={
        "owner": "test", "repo": "app", "sha": "abc", "framework": "react"
    })
    result = await runner.investigate_issue(
        issue_id="ISSUE-001",
        issue_text="Font too small",
        issue_category="css_styling",
        cdp_evidence={},
    )
    assert "verified_location" in result
    assert "fix_proposal" in result
    assert result["issue_id"] == "ISSUE-001"


@pytest.mark.asyncio
async def test_runner_processes_batch():
    runner = InvestigationRunner(repo_path="/tmp/repo", repo_info={
        "owner": "test", "repo": "app", "sha": "abc", "framework": "react"
    })
    issues = [
        {"issue_id": "ISSUE-001", "issue_text": "Font too small",
         "issue_category": "css_styling", "cdp_evidence": {}},
        {"issue_id": "ISSUE-002", "issue_text": "Button not accessible",
         "issue_category": "accessibility", "cdp_evidence": {}},
    ]
    results = await runner.investigate_batch(issues)
    assert len(results) == 2
    assert results[0]["issue_id"] == "ISSUE-001"
    assert results[1]["issue_id"] == "ISSUE-002"
