"""Run regression node: triggers CI pipeline on the fix branch."""
import asyncio
import logging
from typing import Any

from backend.config import get_settings
from backend.investigation.state import InvestigationState

logger = logging.getLogger(__name__)


async def run_regression(state: InvestigationState) -> dict[str, Any]:
    """Trigger a regression test on the fix branch.

    Uses the existing CI pipeline infrastructure to:
    1. Clone the repo at the fix branch
    2. Run persona tests against the fixed code
    3. Check if the original issue is resolved
    4. Check for new regressions
    """
    pr_url = state.get("pr_url")
    if not pr_url:
        logger.warning("No PR URL in state, skipping regression")
        return {"regression_result": {"passed": False, "reason": "no_pr"}}

    issue_id = state.get("issue_id", "unknown")
    repo_info = state.get("repo_info", {})

    try:
        # Extract branch name from state
        branch_name = f"fix/ISSUE-{issue_id}"

        # Try to use the existing CI pipeline
        try:
            from backend.utils.ci_pipeline import CIPipeline

            pipeline = CIPipeline()
            result = await pipeline.run_on_branch(
                repo_url=repo_info.get("clone_url", ""),
                branch=branch_name,
                original_issue=state.get("issue_text", ""),
            )

            return {
                "regression_result": {
                    "passed": result.get("passed", False),
                    "new_issues": result.get("new_issues", []),
                    "original_issue_resolved": result.get("original_resolved", False),
                    "details": result.get("details", ""),
                }
            }

        except ImportError:
            logger.info("CIPipeline not available, using GitHub Actions trigger")

            # Fallback: trigger via GitHub Actions workflow dispatch
            from github import Github

            settings = get_settings()
            gh = Github(settings.GITHUB_TOKEN)
            repo_name = repo_info.get("repo_full_name") or settings.GITHUB_REPO
            repo = gh.get_repo(repo_name)

            # Try to trigger workflow
            workflows = list(repo.get_workflows())
            ci_workflow = None
            for wf in workflows:
                if wf.name.lower() in ("ci", "test", "regression", "versus-ai"):
                    ci_workflow = wf
                    break

            if ci_workflow:
                ci_workflow.create_dispatch(branch_name)
                logger.info(f"Triggered workflow '{ci_workflow.name}' on {branch_name}")

                # Poll for completion (max 5 minutes), run in thread to avoid blocking
                for _ in range(30):
                    await asyncio.sleep(10)
                    runs = await asyncio.to_thread(
                        lambda: list(ci_workflow.get_runs(branch=branch_name))
                    )
                    if runs:
                        latest = runs[0]
                        if latest.status == "completed":
                            passed = latest.conclusion == "success"
                            return {
                                "regression_result": {
                                    "passed": passed,
                                    "new_issues": [],
                                    "original_issue_resolved": passed,
                                    "details": f"GitHub Actions: {latest.conclusion}",
                                    "run_url": latest.html_url,
                                }
                            }

                return {
                    "regression_result": {
                        "passed": False,
                        "reason": "timeout",
                        "details": "Regression test timed out after 5 minutes",
                    }
                }
            else:
                logger.warning("No CI workflow found, marking regression as manual-needed")
                return {
                    "regression_result": {
                        "passed": None,  # Unknown
                        "reason": "no_ci_workflow",
                        "details": "No CI workflow found. Manual regression testing required.",
                    }
                }

    except Exception as e:
        logger.error(f"Regression test error: {e}")
        return {
            "regression_result": {
                "passed": False,
                "reason": "error",
                "details": str(e),
            }
        }
