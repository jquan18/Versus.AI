"""
Fix proposal API endpoints — generate fixes via LangGraph investigation pipeline,
list proposals, accept/refuse with pipeline continuation.
"""
import asyncio
import logging
import sys
import tempfile
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, status, Depends
from pydantic import BaseModel

from backend.config import get_settings
from backend.models.fix_models import FixProposal, CodeFix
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
    """Build a mapping of issue text -> base64 screenshot from agent results."""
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


async def _get_repo_info_for_test(test_record: dict) -> tuple[Optional[str], dict]:
    """Resolve repo_path and repo_info from a test record's project association.

    Returns (repo_path, repo_info) or (None, {}) if no project is linked.
    """
    config = test_record.get("config")
    project_id = getattr(config, "ci_project_id", None) if config else None

    if not project_id:
        return None, {}

    try:
        from backend.supabase_client import supabase
        result = supabase.table("projects").select("*").eq("id", project_id).execute()
        if not result.data:
            return None, {}

        project = result.data[0]
        github_repo = project.get("github_repo", "")
        if not github_repo:
            return None, {}

        # Use a temp directory for the clone (or reuse CI work dir)
        settings = get_settings()
        work_dir = settings.CI_WORK_DIR or tempfile.gettempdir()
        repo_slug = github_repo.replace("/", "_")
        repo_path = str(Path(work_dir) / f"investigation_{repo_slug}")

        # Clone if not already present
        clone_path = Path(repo_path)
        if not clone_path.exists():
            from backend.utils.github_repo import github_https_clone_url
            clone_url = github_https_clone_url(github_repo)

            # Use safe helper if available (set by main.py on Windows SelectorEventLoop)
            _safe_exec = getattr(sys.modules.get(__name__), '_run_subprocess_exec', None)
            if _safe_exec is not None:
                _, stderr_bytes, returncode = await _safe_exec(
                    "git", "clone", "--depth", "1", clone_url, str(clone_path),
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                if returncode != 0:
                    logger.error("Failed to clone %s: %s", github_repo,
                                 stderr_bytes.decode() if stderr_bytes else "")
                    return None, {}
            else:
                proc = await asyncio.create_subprocess_exec(
                    "git", "clone", "--depth", "1", clone_url, str(clone_path),
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                _, stderr = await proc.communicate()
                if proc.returncode != 0:
                    logger.error("Failed to clone %s: %s", github_repo, stderr.decode())
                    return None, {}
            logger.info("Cloned %s to %s", github_repo, repo_path)

        parts = github_repo.split("/")
        repo_info = {
            "repo_full_name": github_repo,
            "owner": parts[0] if len(parts) == 2 else "",
            "repo": parts[1] if len(parts) == 2 else github_repo,
            "clone_url": f"https://github.com/{github_repo}.git",
        }
        return repo_path, repo_info

    except Exception as e:
        logger.error("Failed to resolve repo info: %s", e)
        return None, {}


def _root_cause_to_category(root_cause) -> str:
    """Map a RootCause's team/component to an investigation category."""
    rc_dict = root_cause if isinstance(root_cause, dict) else root_cause.model_dump()
    team = rc_dict.get("team", "").lower()
    component = rc_dict.get("affected_component", "").lower()
    root_text = rc_dict.get("root_cause", "").lower()

    # Map team assignments to tracer categories
    team_map = {
        "frontend": "css_styling",
        "ux": "css_styling",
        "backend": "server_error",
        "infra": "server_error",
        "mobile": "mobile",
        "security": "security",
    }
    if team in team_map:
        return team_map[team]

    # Keyword-based fallback
    keywords = {
        "accessibility": ["accessibility", "aria", "a11y", "screen reader", "alt text", "wcag"],
        "css_styling": ["css", "style", "font", "color", "layout", "spacing", "margin", "padding"],
        "navigation": ["navigation", "route", "redirect", "link", "url", "404"],
        "performance": ["performance", "slow", "timeout", "loading", "speed"],
        "form": ["form", "input", "validation", "submit", "field"],
        "server_error": ["500", "api", "server", "endpoint", "fetch", "network"],
        "mobile": ["mobile", "responsive", "viewport", "touch"],
        "security": ["security", "xss", "injection", "csrf", "auth"],
    }
    combined = f"{component} {root_text}"
    for category, words in keywords.items():
        if any(w in combined for w in words):
            return category

    return "css_styling"  # default for UX issues


def _investigation_result_to_proposal(
    inv_result: dict, root_cause, test_id: str
) -> FixProposal:
    """Convert an InvestigationRunner result to a FixProposal."""
    rc_dict = root_cause if isinstance(root_cause, dict) else root_cause.model_dump()

    code_fixes = []
    fix = inv_result.get("fix_proposal")
    verified = inv_result.get("verified_location")

    if fix:
        fp = fix if isinstance(fix, dict) else (fix.__dict__ if hasattr(fix, "__dict__") else {})
        code_fixes.append(CodeFix(
            file_path=fp.get("file_path", ""),
            language=fp.get("language", "css"),
            code_before=fp.get("code_before", ""),
            code_after=fp.get("code_after", ""),
            explanation=fp.get("explanation", ""),
        ))
    elif verified:
        vl = verified if isinstance(verified, dict) else (verified.__dict__ if hasattr(verified, "__dict__") else {})
        code_fixes.append(CodeFix(
            file_path=vl.get("file_path", ""),
            language="",
            code_before=vl.get("code_snippet", ""),
            code_after="",
            explanation=vl.get("explanation", "Root cause located by investigation pipeline"),
        ))

    return FixProposal(
        test_id=test_id,
        issue_id=rc_dict.get("issue_id", ""),
        issue_text=rc_dict.get("root_cause", rc_dict.get("issue_text", "")),
        severity=rc_dict.get("severity", "P2"),
        affected_component=rc_dict.get("affected_component", ""),
        code_fixes=code_fixes,
        verification_steps=rc_dict.get("reproduction_steps", []),
    )


# ----- Endpoints -----

@router.post("/generate", status_code=status.HTTP_202_ACCEPTED)
async def generate_fixes(
    request: GenerateFixesRequest,
    orchestrator: TestOrchestrator = Depends(get_orchestrator),
):
    """Generate fix proposals using the LangGraph investigation pipeline."""
    test_record = orchestrator.get_test_status(request.test_id)
    if not test_record:
        raise HTTPException(status_code=404, detail=f"Test {request.test_id} not found")

    root_causes = test_record.get("root_causes", [])
    if not root_causes:
        raise HTTPException(status_code=400, detail="No root causes found for this test")

    # Filter by severity if requested
    if request.severity_filter:
        root_causes = [
            rc for rc in root_causes
            if (rc.get("severity") if isinstance(rc, dict) else rc.severity) == request.severity_filter
        ]

    # Resolve repo for investigation
    repo_path, repo_info = await _get_repo_info_for_test(test_record)

    if repo_path and repo_info:
        # Use LangGraph investigation pipeline
        proposals = await _run_investigation_pipeline(
            root_causes, request.test_id, repo_path, repo_info
        )
    else:
        # No repo linked — fall back to LLM-only fix generation
        logger.info("No project repo linked, falling back to LLM fix generation")
        from backend.utils.fix_generator import FixGenerator
        fix_gen = FixGenerator()
        screenshots_map = _collect_screenshots(test_record)
        proposals = await fix_gen.generate_fixes(root_causes, request.test_id, screenshots_map)

    # Store proposals on the ACTUAL test record in active_tests (not the copy)
    serialized_proposals = [fp.model_dump(mode="json") for fp in proposals]
    if request.test_id in orchestrator.active_tests:
        orchestrator.active_tests[request.test_id]["fix_proposals"] = serialized_proposals

    return {
        "test_id": request.test_id,
        "proposals_generated": len(proposals),
        "proposals": serialized_proposals,
    }


async def _run_investigation_pipeline(
    root_causes, test_id: str, repo_path: str, repo_info: dict
) -> list[FixProposal]:
    """Run the LangGraph investigation pipeline for each root cause."""
    from backend.investigation.runner import InvestigationRunner

    # Collect ALL CDP evidence rows for this test from Supabase
    all_evidence_rows = []
    cdp_evidence_by_id = {}
    cdp_evidence_by_text = {}
    try:
        from backend.supabase_client import supabase
        ev_result = supabase.table("issue_evidence").select("*").eq("test_id", test_id).execute()
        if ev_result.data:
            all_evidence_rows = ev_result.data
            for ev in all_evidence_rows:
                # Index by issue_id
                eid = ev.get("issue_id", "")
                if eid:
                    cdp_evidence_by_id[eid] = ev
                # Index by normalized issue_text for fuzzy matching
                etext = (ev.get("issue_text") or "").lower().strip()[:100]
                if etext:
                    cdp_evidence_by_text[etext] = ev
            logger.info(
                "Loaded %d CDP evidence rows for test %s", len(all_evidence_rows), test_id
            )
    except Exception as e:
        logger.warning("Could not fetch CDP evidence: %s", e)

    runner = InvestigationRunner(repo_path=repo_path, repo_info=repo_info)

    # Build investigation issues from root causes
    issues = []
    for rc in root_causes:
        rc_dict = rc if isinstance(rc, dict) else rc.model_dump()
        issue_id = rc_dict.get("issue_id", "")
        issue_text = rc_dict.get("root_cause", rc_dict.get("issue_text", ""))

        # Match evidence: try by issue_id first, then by text similarity
        evidence = cdp_evidence_by_id.get(issue_id)
        if not evidence:
            normalized = issue_text.lower().strip()[:100]
            evidence = cdp_evidence_by_text.get(normalized, {})

        issues.append({
            "issue_id": issue_id,
            "issue_text": issue_text,
            "issue_category": _root_cause_to_category(rc),
            "cdp_evidence": evidence if evidence else {},
        })

    # Run investigation pipeline
    results = await runner.investigate_batch(issues)

    # Convert results to FixProposals
    proposals = []
    for inv_result, rc in zip(results, root_causes):
        proposal = _investigation_result_to_proposal(inv_result, rc, test_id)
        proposals.append(proposal)

    logger.info(
        "Investigation pipeline generated %d proposals for test %s",
        len(proposals), test_id,
    )
    return proposals


class SeedDemoRequest(BaseModel):
    test_id: str
    root_causes: list = []
    fix_proposals: list = []


@router.post("/seed-demo", status_code=200)
async def seed_demo_fixes(
    request: SeedDemoRequest,
    orchestrator: TestOrchestrator = Depends(get_orchestrator),
):
    """Seed backend with demo fix proposals for the fix/PR flow."""
    orchestrator.active_tests.setdefault(request.test_id, {})
    orchestrator.active_tests[request.test_id]["root_causes"] = request.root_causes
    orchestrator.active_tests[request.test_id]["fix_proposals"] = request.fix_proposals
    orchestrator.active_tests[request.test_id]["status"] = "completed"
    return {"test_id": request.test_id, "proposals_seeded": len(request.fix_proposals)}


@router.get("/{test_id}")
async def list_fixes(
    test_id: str,
    orchestrator: TestOrchestrator = Depends(get_orchestrator),
):
    """List fix proposals for a test."""
    # Read directly from active_tests (get_test_status returns a copy)
    actual_record = orchestrator.active_tests.get(test_id)
    if not actual_record:
        raise HTTPException(status_code=404, detail=f"Test {test_id} not found")

    proposals = actual_record.get("fix_proposals", [])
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

    if isinstance(proposal, dict):
        proposal["github_pr_url"] = url

    return {"proposal_id": proposal_id, "github_pr_url": url}


# ----- Accept/Refuse models -----

class AcceptRefuseResponse(BaseModel):
    proposal_id: str
    status: str
    message: str


# ----- Accept/Refuse/Status endpoints -----

@router.post("/{proposal_id}/accept")
async def accept_fix(
    proposal_id: str,
    orchestrator: TestOrchestrator = Depends(get_orchestrator),
):
    """Accept a fix proposal — triggers apply_fix -> regression -> auto_merge pipeline."""
    proposal = _find_proposal(orchestrator, proposal_id)
    if not proposal:
        raise HTTPException(status_code=404, detail=f"Proposal {proposal_id} not found")

    # Update status
    if isinstance(proposal, dict):
        proposal["developer_decision"] = "accept"
        proposal["status"] = "accepted"
    else:
        proposal.developer_decision = "accept"
        proposal.status = "accepted"

    # Trigger post-decision pipeline nodes asynchronously
    asyncio.create_task(_run_post_decision_pipeline(proposal, "accept", orchestrator))

    logger.info(f"Fix proposal {proposal_id} accepted")
    return AcceptRefuseResponse(
        proposal_id=proposal_id,
        status="accepted",
        message="Fix accepted. Apply and regression pipeline will start.",
    )


@router.post("/{proposal_id}/refuse")
async def refuse_fix(
    proposal_id: str,
    orchestrator: TestOrchestrator = Depends(get_orchestrator),
):
    """Refuse a fix proposal — triggers create_ticket -> store_memory pipeline."""
    proposal = _find_proposal(orchestrator, proposal_id)
    if not proposal:
        raise HTTPException(status_code=404, detail=f"Proposal {proposal_id} not found")

    # Update status
    if isinstance(proposal, dict):
        proposal["developer_decision"] = "refuse"
        proposal["status"] = "refused"
    else:
        proposal.developer_decision = "refuse"
        proposal.status = "refused"

    # Trigger post-decision pipeline nodes asynchronously
    asyncio.create_task(_run_post_decision_pipeline(proposal, "refuse", orchestrator))

    logger.info(f"Fix proposal {proposal_id} refused")
    return AcceptRefuseResponse(
        proposal_id=proposal_id,
        status="refused",
        message="Fix refused. GitHub Issue and Telegram notification will be created.",
    )


async def _run_post_decision_pipeline(
    proposal: dict, decision: str, orchestrator: TestOrchestrator
):
    """Run post-decision pipeline nodes (apply_fix or create_ticket -> store_memory).

    Runs as a background task so the API returns immediately.
    """
    try:
        p = proposal if isinstance(proposal, dict) else proposal.model_dump()
        test_id = p.get("test_id", "")
        issue_id = p.get("issue_id", "")

        # Build minimal state for the pipeline nodes
        code_fixes = p.get("code_fixes", [])
        state = {
            "issue_id": issue_id,
            "test_id": test_id,
            "issue_text": p.get("issue_text", ""),
            "issue_category": p.get("issue_category", "css_styling"),
            "developer_decision": decision,
            "pr_url": p.get("github_pr_url"),
            "fix_proposal": code_fixes[0] if code_fixes else None,
            "code_fixes": code_fixes,  # all fixes for multi-fix proposals
            "repo_info": {},
            "regression_result": None,
        }

        # Resolve repo info from test record
        test_record = orchestrator.get_test_status(test_id) if test_id else None
        if test_record:
            _, repo_info = await _get_repo_info_for_test(test_record)
            state["repo_info"] = repo_info

        # Fallback: if no CI project linked, build repo_info from settings
        settings = get_settings()
        is_fallback_repo = not state["repo_info"] and settings.GITHUB_REPO
        if is_fallback_repo:
            github_repo = settings.GITHUB_REPO
            parts = github_repo.split("/")
            state["repo_info"] = {
                "repo_full_name": github_repo,
                "owner": parts[0] if len(parts) == 2 else "",
                "repo": parts[1] if len(parts) == 2 else github_repo,
                "clone_url": f"https://github.com/{github_repo}.git",
            }
            logger.info("Using fallback repo from settings: %s (demo mode)", github_repo)

        if decision == "accept":
            from backend.investigation.nodes.apply_fix import apply_fix
            from backend.investigation.nodes.run_regression import run_regression
            from backend.investigation.nodes.auto_merge import auto_merge
            from backend.investigation.nodes.store_memory import store_memory

            # apply_fix -> run_regression -> auto_merge -> store_memory
            result = await apply_fix(state)
            state.update(result)
            if isinstance(proposal, dict):
                proposal["github_pr_url"] = state.get("pr_url")
                proposal["status"] = "regression_running"

            if is_fallback_repo:
                logger.info("Skipping regression for fallback repo %s (demo mode)", settings.GITHUB_REPO)
                state["regression_result"] = {
                    "passed": True,
                    "reason": "demo_mode",
                    "details": "Regression skipped — no CI project linked.",
                }
            else:
                result = await run_regression(state)
                state.update(result)
            regression = state.get("regression_result", {})
            passed = regression.get("passed", False) if isinstance(regression, dict) else False
            if isinstance(proposal, dict):
                proposal["regression_passed"] = passed

            result = await auto_merge(state)
            state.update(result)
            if isinstance(proposal, dict):
                proposal["auto_merged"] = state.get("auto_merged", False)
                proposal["status"] = "merged" if state.get("auto_merged") else "accepted"

            try:
                await store_memory(state)
            except Exception as mem_err:
                logger.warning("store_memory failed (non-fatal): %s", mem_err)

        else:  # refuse
            from backend.investigation.nodes.create_ticket import create_ticket
            from backend.investigation.nodes.store_memory import store_memory

            result = await create_ticket(state)
            state.update(result)
            if isinstance(proposal, dict):
                proposal["github_issue_url"] = state.get("github_issue_url")

            try:
                await store_memory(state)
            except Exception as mem_err:
                logger.warning("store_memory failed (non-fatal): %s", mem_err)

        logger.info(
            "Post-decision pipeline completed for %s (decision=%s)", issue_id, decision
        )

    except Exception as e:
        logger.error("Post-decision pipeline failed: %s", e, exc_info=True)
        if isinstance(proposal, dict):
            proposal["status"] = "error"
            proposal["error"] = str(e)


@router.get("/{proposal_id}/status")
async def get_fix_status(
    proposal_id: str,
    orchestrator: TestOrchestrator = Depends(get_orchestrator),
):
    """Get the current pipeline status for a fix proposal."""
    proposal = _find_proposal(orchestrator, proposal_id)
    if not proposal:
        raise HTTPException(status_code=404, detail=f"Proposal {proposal_id} not found")

    if isinstance(proposal, dict):
        return {
            "proposal_id": proposal_id,
            "status": proposal.get("status", "pending"),
            "developer_decision": proposal.get("developer_decision"),
            "pr_url": proposal.get("github_pr_url"),
            "regression_passed": proposal.get("regression_passed"),
            "auto_merged": proposal.get("auto_merged", False),
        }
    return {
        "proposal_id": proposal_id,
        "status": getattr(proposal, "status", "pending"),
        "developer_decision": getattr(proposal, "developer_decision", None),
        "pr_url": getattr(proposal, "github_pr_url", None),
        "regression_passed": getattr(proposal, "regression_passed", None),
        "auto_merged": getattr(proposal, "auto_merged", False),
    }
