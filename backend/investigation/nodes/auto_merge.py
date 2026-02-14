"""Auto-merge node: merges PR if regression passes, or comments on failure."""
import logging
import re
from typing import Any

from github import Github, GithubException

from backend.config import get_settings
from backend.investigation.state import InvestigationState

logger = logging.getLogger(__name__)


async def auto_merge(state: InvestigationState) -> dict[str, Any]:
    """Auto-merge the fix PR if regression passes.

    If regression passes:
    1. Merge the PR
    2. Delete the fix branch
    3. Update issue status to resolved

    If regression fails:
    1. Add a comment to the PR with failure details
    2. Keep PR open for manual review
    """
    regression = state.get("regression_result", {})
    pr_url = state.get("pr_url")
    issue_id = state.get("issue_id", "unknown")

    if not pr_url:
        logger.warning("No PR URL, skipping auto_merge")
        return {"auto_merged": False}

    repo_info = state.get("repo_info", {})
    settings = get_settings()
    token = settings.GITHUB_TOKEN
    repo_name = repo_info.get("repo_full_name") or settings.GITHUB_REPO

    if not token or not repo_name:
        return {"auto_merged": False, "errors": ["GitHub not configured"]}

    try:
        gh = Github(token)
        repo = gh.get_repo(repo_name)

        # Extract PR number from URL
        pr_match = re.search(r'/pull/(\d+)', pr_url)
        if not pr_match:
            return {"auto_merged": False, "errors": [f"Invalid PR URL: {pr_url}"]}
        pr_number = int(pr_match.group(1))
        pr = repo.get_pull(pr_number)

        passed = regression.get("passed", False) if isinstance(regression, dict) else False

        if passed:
            # Merge the PR
            try:
                pr.merge(
                    commit_title=f"fix: {state.get('issue_text', '')[:60]} (auto-merged)",
                    commit_message=f"Versus.AI auto-fix for {issue_id}. Regression passed.",
                    merge_method="squash",
                )
                logger.info(f"Auto-merged PR #{pr_number}")

                # Delete the branch
                branch_name = f"fix/ISSUE-{issue_id}"
                try:
                    ref = repo.get_git_ref(f"heads/{branch_name}")
                    ref.delete()
                    logger.info(f"Deleted branch {branch_name}")
                except GithubException:
                    logger.warning(f"Could not delete branch {branch_name}")

                # Send Telegram notification
                await _notify_telegram(
                    f"Fix auto-merged for {issue_id}",
                    f"PR #{pr_number} merged successfully. Regression passed.",
                    pr_url,
                )

                return {"auto_merged": True}

            except GithubException as e:
                logger.error(f"Failed to merge PR #{pr_number}: {e}")
                pr.create_issue_comment(
                    f"## Versus.AI Auto-Merge Failed\n\n"
                    f"Regression passed but merge failed: {e}\n\n"
                    f"Please merge manually."
                )
                return {"auto_merged": False, "errors": [f"Merge failed: {e}"]}

        else:
            # Regression failed -- comment on PR
            details = (
                regression.get("details", "No details available")
                if isinstance(regression, dict)
                else str(regression)
            )
            new_issues = regression.get("new_issues", []) if isinstance(regression, dict) else []
            reason = regression.get("reason", "unknown") if isinstance(regression, dict) else "unknown"

            comment_body = (
                f"## Versus.AI Regression Failed\n\n"
                f"**Issue:** {issue_id}\n"
                f"**Reason:** {reason}\n\n"
                f"### Details\n{details}\n"
            )
            if new_issues:
                comment_body += "\n### New Issues Detected\n"
                for issue in new_issues:
                    comment_body += f"- {issue}\n"

            comment_body += "\n---\n*Manual review required. The fix may need adjustments.*"

            pr.create_issue_comment(comment_body)
            logger.info(f"Added regression failure comment to PR #{pr_number}")

            # Telegram notification for failure
            await _notify_telegram(
                f"Regression FAILED for {issue_id}",
                f"PR #{pr_number} needs manual review. {reason}",
                pr_url,
            )

            return {"auto_merged": False}

    except GithubException as e:
        logger.error(f"GitHub error in auto_merge: {e}")
        return {"auto_merged": False, "errors": [f"GitHub error: {e}"]}
    except Exception as e:
        logger.error(f"Unexpected error in auto_merge: {e}")
        return {"auto_merged": False, "errors": [str(e)]}


async def _notify_telegram(title: str, body: str, pr_url: str):
    """Send a Telegram notification (best-effort)."""
    try:
        from backend.utils.telegram_notifier import send_notification

        await send_notification(title=title, body=body, url=pr_url)
    except ImportError:
        logger.debug("Telegram notifier not available")
    except Exception as e:
        logger.warning(f"Telegram notification failed: {e}")
