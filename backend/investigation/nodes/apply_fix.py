"""Apply fix node: creates branch, commits fix, opens PR via GitHub API."""
import logging
from typing import Any

from github import Github, GithubException

from backend.config import get_settings
from backend.investigation.state import InvestigationState

logger = logging.getLogger(__name__)


async def apply_fix(state: InvestigationState) -> dict[str, Any]:
    """Create a branch, apply the code fix, and open a PR.

    Uses PyGithub to:
    1. Create branch fix/ISSUE-{issue_id}
    2. Read file at fix_proposal.file_path
    3. Replace code_before with code_after
    4. Commit with descriptive message
    5. Create PR back to default branch
    """
    fix = state.get("fix_proposal")
    if not fix:
        logger.warning("No fix_proposal in state, skipping apply_fix")
        return {"pr_url": None}

    issue_id = state.get("issue_id", "unknown")
    issue_text = state.get("issue_text", "")
    repo_info = state.get("repo_info", {})

    settings = get_settings()
    token = settings.GITHUB_TOKEN
    repo_name = repo_info.get("repo_full_name") or settings.GITHUB_REPO

    if not token or not repo_name:
        logger.error("GITHUB_TOKEN or GITHUB_REPO not configured")
        return {"pr_url": None, "errors": ["GitHub credentials not configured"]}

    try:
        gh = Github(token)
        repo = gh.get_repo(repo_name)
        default_branch = repo.default_branch

        # 1. Create branch
        branch_name = f"fix/ISSUE-{issue_id}"
        base_ref = repo.get_git_ref(f"heads/{default_branch}")
        base_sha = base_ref.object.sha

        try:
            repo.create_git_ref(ref=f"refs/heads/{branch_name}", sha=base_sha)
            logger.info(f"Created branch: {branch_name}")
        except GithubException as e:
            if e.status == 422:  # Branch already exists
                logger.info(f"Branch {branch_name} already exists, reusing")
            else:
                raise

        # 2. Collect all code fixes (support multi-fix proposals)
        all_fixes = state.get("code_fixes", [])
        if not all_fixes:
            # Fallback to single fix_proposal
            all_fixes = [fix]

        errors = []
        committed = 0
        for fix_item in all_fixes:
            fp = fix_item.get("file_path") if isinstance(fix_item, dict) else getattr(fix_item, "file_path", None)
            cb = fix_item.get("code_before") if isinstance(fix_item, dict) else getattr(fix_item, "code_before", None)
            ca = fix_item.get("code_after") if isinstance(fix_item, dict) else getattr(fix_item, "code_after", None)
            expl = fix_item.get("explanation", "") if isinstance(fix_item, dict) else getattr(fix_item, "explanation", "")

            if not fp or not cb or not ca:
                logger.warning("Skipping incomplete code fix (missing file_path/code_before/code_after)")
                continue

            try:
                contents = repo.get_contents(fp, ref=branch_name)
                current_content = contents.decoded_content.decode("utf-8")

                if cb in current_content:
                    new_content = current_content.replace(cb, ca, 1)
                elif cb.strip() in current_content:
                    new_content = current_content.replace(cb.strip(), ca.strip(), 1)
                else:
                    logger.warning(f"code_before not found in {fp}, skipping")
                    errors.append(f"Could not find code_before in {fp}")
                    continue

                commit_msg = f"fix: {expl[:80] or issue_text[:80]} (Versus.AI auto-fix)"
                repo.update_file(
                    path=fp,
                    message=commit_msg,
                    content=new_content,
                    sha=contents.sha,
                    branch=branch_name,
                )
                committed += 1
                logger.info(f"Committed fix to {branch_name}: {fp}")
            except GithubException as e:
                logger.error(f"Failed to apply fix to {fp}: {e}")
                errors.append(f"GitHub error on {fp}: {e}")

        if committed == 0:
            return {"pr_url": None, "errors": errors or ["No fixes could be applied"]}

        # 5. Create PR
        pr = repo.create_pull(
            title=f"fix: {issue_text[:80]}",
            body=_build_pr_body(state),
            head=branch_name,
            base=default_branch,
        )
        logger.info(f"Created PR #{pr.number}: {pr.html_url}")

        return {"pr_url": pr.html_url}

    except GithubException as e:
        logger.error(f"GitHub API error in apply_fix: {e}")
        return {"pr_url": None, "errors": [f"GitHub error: {e}"]}
    except Exception as e:
        logger.error(f"Unexpected error in apply_fix: {e}")
        return {"pr_url": None, "errors": [str(e)]}


def _build_pr_body(state: InvestigationState) -> str:
    """Build a descriptive PR body with investigation details."""
    issue_id = state.get("issue_id", "unknown")
    issue_text = state.get("issue_text", "")
    category = state.get("issue_category", "")
    fix = state.get("fix_proposal")

    loc = state.get("verified_location")
    loc_file = ""
    loc_line = ""
    loc_explanation = ""
    if loc:
        if hasattr(loc, "file_path"):
            loc_file = loc.file_path or ""
            loc_line = str(loc.line_number or "")
            loc_explanation = loc.explanation or ""
        elif isinstance(loc, dict):
            loc_file = loc.get("file_path", "")
            loc_line = str(loc.get("line_number", ""))
            loc_explanation = loc.get("explanation", "")

    fix_explanation = ""
    if fix:
        fix_explanation = fix.explanation if hasattr(fix, "explanation") else fix.get("explanation", "")

    return f"""## Versus.AI Auto-Fix

**Issue:** {issue_id}
**Category:** {category}
**Description:** {issue_text}

### Root Cause
**File:** `{loc_file}:{loc_line}`
{loc_explanation}

### Fix Applied
{fix_explanation}

---
*This PR was automatically generated by Versus.AI investigation pipeline.*
"""
