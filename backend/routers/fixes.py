"""
Fix proposal API endpoints — generate fixes, list proposals, create GitHub issues/PRs.
"""
import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, status, Depends
from pydantic import BaseModel

from backend.config import get_settings
from backend.models.fix_models import FixProposal
from backend.utils.test_orchestrator import TestOrchestrator

router = APIRouter(prefix="/api/fixes", tags=["fixes"])
logger = logging.getLogger(__name__)

# Global instance (initialized in main.py lifespan)
_orchestrator: TestOrchestrator = None


def get_orchestrator() -> TestOrchestrator:
    if _orchestrator is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Fix service not initialized",
        )
    return _orchestrator


def init_fixes_router(orchestrator: TestOrchestrator):
    """Initialize fixes router with orchestrator. Called from main.py lifespan."""
    global _orchestrator
    _orchestrator = orchestrator


# ----- Request models -----

class GenerateFixesRequest(BaseModel):
    test_id: str
    severity_filter: Optional[str] = None  # "P0", "P1", etc.


class GitHubActionRequest(BaseModel):
    include_screenshots: bool = False


# ----- Endpoints -----

@router.post("/generate", status_code=status.HTTP_202_ACCEPTED)
async def generate_fixes(
    request: GenerateFixesRequest,
    orchestrator: TestOrchestrator = Depends(get_orchestrator),
):
    """Generate fix proposals for a completed test's issues."""
    test_record = orchestrator.get_test_status(request.test_id)
    if not test_record:
        raise HTTPException(status_code=404, detail=f"Test {request.test_id} not found")

    root_causes = test_record.get("root_causes", [])
    if not root_causes:
        raise HTTPException(status_code=400, detail="No root causes found for this test")

    # Import here to avoid circular imports at module level
    from backend.utils.fix_generator import FixGenerator

    fix_gen = FixGenerator()

    # Filter by severity if requested
    if request.severity_filter:
        root_causes = [rc for rc in root_causes if rc.severity == request.severity_filter]

    screenshots_map = _collect_screenshots(test_record)
    proposals = await fix_gen.generate_fixes(root_causes, request.test_id, screenshots_map)

    # Store proposals on the test record
    test_record["fix_proposals"] = [fp.model_dump(mode="json") for fp in proposals]

    return {
        "test_id": request.test_id,
        "proposals_generated": len(proposals),
        "proposals": [fp.model_dump(mode="json") for fp in proposals],
    }


@router.get("/{test_id}")
async def list_fixes(
    test_id: str,
    orchestrator: TestOrchestrator = Depends(get_orchestrator),
):
    """List fix proposals for a test."""
    test_record = orchestrator.get_test_status(test_id)
    if not test_record:
        raise HTTPException(status_code=404, detail=f"Test {test_id} not found")

    proposals = test_record.get("fix_proposals", [])
    return {"test_id": test_id, "count": len(proposals), "proposals": proposals}


@router.post("/{proposal_id}/github-issue")
async def create_github_issue(
    proposal_id: str,
    body: GitHubActionRequest = GitHubActionRequest(),
    orchestrator: TestOrchestrator = Depends(get_orchestrator),
):
    """Create a GitHub Issue from a fix proposal."""
    settings = get_settings()
    if not settings.GITHUB_ISSUES_ENABLED:
        raise HTTPException(status_code=400, detail="GitHub Issues integration is disabled")

    proposal = _find_proposal(orchestrator, proposal_id)
    if not proposal:
        raise HTTPException(status_code=404, detail=f"Proposal {proposal_id} not found")

    from backend.utils.github_integration import GitHubIntegrator

    integrator = GitHubIntegrator()
    fp = FixProposal(**proposal) if isinstance(proposal, dict) else proposal
    url = integrator.create_issue(fp, include_screenshots=body.include_screenshots)

    # Store URL back on the proposal
    if isinstance(proposal, dict):
        proposal["github_issue_url"] = url

    return {"proposal_id": proposal_id, "github_issue_url": url}


@router.post("/{proposal_id}/github-pr")
async def create_github_pr(
    proposal_id: str,
    orchestrator: TestOrchestrator = Depends(get_orchestrator),
):
    """Create a GitHub Pull Request from a fix proposal."""
    settings = get_settings()
    if not settings.GITHUB_PR_ENABLED:
        raise HTTPException(status_code=400, detail="GitHub PR integration is disabled")

    proposal = _find_proposal(orchestrator, proposal_id)
    if not proposal:
        raise HTTPException(status_code=404, detail=f"Proposal {proposal_id} not found")

    from backend.utils.github_integration import GitHubIntegrator

    integrator = GitHubIntegrator()
    fp = FixProposal(**proposal) if isinstance(proposal, dict) else proposal
    url = integrator.create_pr(fp)

    # Store URL back
    if isinstance(proposal, dict):
        proposal["github_pr_url"] = url

    return {"proposal_id": proposal_id, "github_pr_url": url}


# ----- Helpers -----

def _find_proposal(orchestrator: TestOrchestrator, proposal_id: str) -> Optional[dict]:
    """Search all active tests for a proposal by ID."""
    for test_record in orchestrator.active_tests.values():
        for p in test_record.get("fix_proposals", []):
            pid = p.get("proposal_id") if isinstance(p, dict) else p.proposal_id
            if pid == proposal_id:
                return p
    return None


def _collect_screenshots(test_record: dict) -> dict:
    """Build a mapping of issue text → base64 screenshot from agent results."""
    screenshots = {}
    for result in test_record.get("agent_results", []):
        if not isinstance(result, dict):
            continue
        thought_history = result.get("thought_history", [])
        for entry in thought_history:
            issue = entry.get("issue_detected")
            screenshot = entry.get("screenshot")
            if issue and screenshot:
                screenshots[issue] = screenshot
    return screenshots
