"""
MCP tools for AI-generated code fixes and GitHub integration.
"""
from typing import Optional

from backend.mcp.server import mcp
from backend import services
from backend.models import TestStatus
from backend.models.fix_models import FixProposal
from backend.config import get_settings


@mcp.tool()
async def generate_fixes(
    test_id: str,
    severity_filter: Optional[str] = None,
) -> dict:
    """Generate code fixes for a completed test's detected issues.

    Uses an LLM to produce concrete CSS/HTML/JS patches for each root cause.
    Fixes follow WCAG 2.1 AA guidelines.

    Args:
        test_id: The test ID to generate fixes for.
        severity_filter: Optional — only generate fixes for this severity (P0, P1, P2).

    Returns:
        dict with proposals_generated count and the proposals themselves.
    """
    if not services.orchestrator:
        return {"error": "Backend not initialized"}

    record = services.orchestrator.get_test_status(test_id)
    if not record:
        return {"error": f"Test {test_id} not found"}

    root_causes = record.get("root_causes", [])
    if not root_causes:
        return {"error": "No root causes available — test may still be running"}

    from backend.utils.fix_generator import FixGenerator

    fix_gen = FixGenerator()

    if severity_filter:
        root_causes = [rc for rc in root_causes if rc.severity == severity_filter]

    # Collect screenshots from agent results
    screenshots_map = {}
    for result in record.get("agent_results", []):
        if isinstance(result, dict):
            for entry in result.get("thought_history", []):
                issue = entry.get("issue_detected")
                screenshot = entry.get("screenshot")
                if issue and screenshot:
                    screenshots_map[issue] = screenshot

    proposals = await fix_gen.generate_fixes(root_causes, test_id, screenshots_map)

    # Store on test record
    record["fix_proposals"] = [fp.model_dump(mode="json") for fp in proposals]

    # Broadcast via WebSocket
    if services.connection_manager:
        await services.connection_manager.broadcast({
            "type": "fixes_generated",
            "test_id": test_id,
            "proposals_count": len(proposals),
        })

    return {
        "test_id": test_id,
        "proposals_generated": len(proposals),
        "proposals": [fp.model_dump(mode="json") for fp in proposals],
    }


@mcp.tool()
async def list_fixes(test_id: str) -> dict:
    """List generated fix proposals for a test.

    Args:
        test_id: The test ID.

    Returns:
        dict with count and list of fix proposals.
    """
    if not services.orchestrator:
        return {"error": "Backend not initialized"}

    record = services.orchestrator.get_test_status(test_id)
    if not record:
        return {"error": f"Test {test_id} not found"}

    proposals = record.get("fix_proposals", [])
    return {"test_id": test_id, "count": len(proposals), "proposals": proposals}


@mcp.tool()
async def create_github_issue(proposal_id: str, include_screenshots: bool = False) -> dict:
    """Create a GitHub Issue from a fix proposal.

    Requires GITHUB_TOKEN and GITHUB_REPO to be configured, and GITHUB_ISSUES_ENABLED=true.

    Args:
        proposal_id: The proposal ID (e.g. "FIX-ABC12345").
        include_screenshots: Whether to attach screenshots.

    Returns:
        dict with the GitHub issue URL.
    """
    settings = get_settings()
    if not settings.GITHUB_ISSUES_ENABLED:
        return {"error": "GitHub Issues integration is disabled — set GITHUB_ISSUES_ENABLED=true"}

    if not services.orchestrator:
        return {"error": "Backend not initialized"}

    proposal = _find_proposal(proposal_id)
    if not proposal:
        return {"error": f"Proposal {proposal_id} not found"}

    from backend.utils.github_integration import GitHubIntegrator

    try:
        integrator = GitHubIntegrator()
        fp = FixProposal(**proposal) if isinstance(proposal, dict) else proposal
        url = integrator.create_issue(fp, include_screenshots=include_screenshots)
        if isinstance(proposal, dict):
            proposal["github_issue_url"] = url
        return {"proposal_id": proposal_id, "github_issue_url": url}
    except Exception as e:
        return {"error": f"GitHub issue creation failed: {e}"}


@mcp.tool()
async def create_github_pr(proposal_id: str) -> dict:
    """Create a GitHub Pull Request from a fix proposal.

    Creates a branch, commits the code fixes, and opens a PR.
    Requires GITHUB_TOKEN, GITHUB_REPO, and GITHUB_PR_ENABLED=true.

    Args:
        proposal_id: The proposal ID (e.g. "FIX-ABC12345").

    Returns:
        dict with the GitHub PR URL.
    """
    settings = get_settings()
    if not settings.GITHUB_PR_ENABLED:
        return {"error": "GitHub PR integration is disabled — set GITHUB_PR_ENABLED=true"}

    if not services.orchestrator:
        return {"error": "Backend not initialized"}

    proposal = _find_proposal(proposal_id)
    if not proposal:
        return {"error": f"Proposal {proposal_id} not found"}

    from backend.utils.github_integration import GitHubIntegrator

    try:
        integrator = GitHubIntegrator()
        fp = FixProposal(**proposal) if isinstance(proposal, dict) else proposal
        url = integrator.create_pr(fp)
        if isinstance(proposal, dict):
            proposal["github_pr_url"] = url
        return {"proposal_id": proposal_id, "github_pr_url": url}
    except Exception as e:
        return {"error": f"GitHub PR creation failed: {e}"}


# ----- Helper -----

def _find_proposal(proposal_id: str):
    """Search all active tests for a proposal by ID."""
    if not services.orchestrator:
        return None
    for test_record in services.orchestrator.active_tests.values():
        for p in test_record.get("fix_proposals", []):
            pid = p.get("proposal_id") if isinstance(p, dict) else p.proposal_id
            if pid == proposal_id:
                return p
    return None
