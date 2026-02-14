"""Create ticket node: creates GitHub Issue + Telegram notification on refuse."""
import logging
from typing import Any

from backend.config import get_settings
from backend.investigation.state import InvestigationState

logger = logging.getLogger(__name__)


async def create_ticket(state: InvestigationState) -> dict[str, Any]:
    """Create a GitHub Issue and send Telegram notification on refuse.

    1. Create GitHub Issue with full RCA, code location, specialist reports
    2. Send enriched Telegram notification
    3. Return ticket info for storage
    """
    issue_id = state.get("issue_id", "unknown")
    issue_text = state.get("issue_text", "")
    category = state.get("issue_category", "unknown")
    repo_info = state.get("repo_info", {})

    settings = get_settings()
    result = {}

    # 1. Create GitHub Issue
    github_issue_url = None
    try:
        if settings.GITHUB_TOKEN and (repo_info.get("repo_full_name") or settings.GITHUB_REPO):
            from github import Github

            gh = Github(settings.GITHUB_TOKEN)
            repo_name = repo_info.get("repo_full_name") or settings.GITHUB_REPO
            repo = gh.get_repo(repo_name)

            # Build issue body
            body = _build_issue_body(state)

            # Determine severity label
            severity = _estimate_severity(state)

            issue = repo.create_issue(
                title=f"[{severity}] {issue_text[:80]}",
                body=body,
                labels=[
                    severity.lower(),
                    f"team:{category}",
                    "versus-ai",
                    "needs-fix",
                ],
            )

            github_issue_url = issue.html_url
            result["github_issue_url"] = github_issue_url
            result["github_issue_number"] = issue.number
            logger.info(f"Created GitHub Issue #{issue.number}: {github_issue_url}")

    except Exception as e:
        logger.error(f"Failed to create GitHub Issue: {e}")
        result["errors"] = result.get("errors", []) + [f"GitHub Issue: {e}"]

    # 2. Send Telegram notification
    try:
        await _send_telegram_notification(state, github_issue_url)
    except Exception as e:
        logger.warning(f"Telegram notification failed: {e}")

    return result


def _build_issue_body(state: InvestigationState) -> str:
    """Build a comprehensive GitHub Issue body with full RCA details."""
    issue_id = state.get("issue_id", "unknown")
    issue_text = state.get("issue_text", "")
    category = state.get("issue_category", "unknown")

    # Location
    loc = state.get("verified_location")
    loc_section = ""
    if loc:
        file_path = loc.file_path if hasattr(loc, "file_path") else loc.get("file_path", "") if isinstance(loc, dict) else ""
        line_number = loc.line_number if hasattr(loc, "line_number") else loc.get("line_number", "") if isinstance(loc, dict) else ""
        code_snippet = loc.code_snippet if hasattr(loc, "code_snippet") else loc.get("code_snippet", "") if isinstance(loc, dict) else ""
        explanation = loc.explanation if hasattr(loc, "explanation") else loc.get("explanation", "") if isinstance(loc, dict) else ""
        confidence = loc.confidence if hasattr(loc, "confidence") else loc.get("confidence", 0) if isinstance(loc, dict) else 0
        tracer = loc.tracer_source if hasattr(loc, "tracer_source") else loc.get("tracer_source", "") if isinstance(loc, dict) else ""

        loc_section = f"""### Root Cause Location
**File:** `{file_path}:{line_number}`
**Confidence:** {confidence:.0%}
**Traced by:** `{tracer}`

{explanation}

```
{code_snippet}
```"""

    # Tracer reports
    tracer_section = ""
    tracer_results = state.get("tracer_results", [])
    if tracer_results:
        tracer_section = "### Specialist Tracer Reports\n\n"
        for tr in sorted(
            tracer_results,
            key=lambda x: x.get("confidence", 0) if isinstance(x, dict) else getattr(x, "confidence", 0),
            reverse=True,
        )[:5]:
            if isinstance(tr, dict):
                name = tr.get("tracer_name", "unknown")
                conf = tr.get("confidence", 0)
                expl = tr.get("explanation", "")
                fp = tr.get("file_path", "")
            else:
                name = getattr(tr, "tracer_name", "unknown")
                conf = getattr(tr, "confidence", 0)
                expl = getattr(tr, "explanation", "")
                fp = getattr(tr, "file_path", "")

            tracer_section += f"- **{name}** ({conf:.0%}): {expl}"
            if fp:
                tracer_section += f" -> `{fp}`"
            tracer_section += "\n"

    # Fix proposal
    fix_section = ""
    fix = state.get("fix_proposal")
    if fix:
        fix_file = fix.file_path if hasattr(fix, "file_path") else fix.get("file_path", "") if isinstance(fix, dict) else ""
        fix_before = fix.code_before if hasattr(fix, "code_before") else fix.get("code_before", "") if isinstance(fix, dict) else ""
        fix_after = fix.code_after if hasattr(fix, "code_after") else fix.get("code_after", "") if isinstance(fix, dict) else ""

        fix_section = f"""### Suggested Fix (AI-Generated, Developer Refused)

**File:** `{fix_file}`

Before:
```
{fix_before[:500]}
```

After:
```
{fix_after[:500]}
```"""

    return f"""## Versus.AI -- Developer Refused Auto-Fix

**Issue ID:** {issue_id}
**Category:** {category}
**Description:** {issue_text}

---

{loc_section}

{tracer_section}

{fix_section}

---

### Reproduction
This issue was detected by Versus.AI persona testing. The AI-generated fix was reviewed and refused by the developer.

*Created automatically by Versus.AI investigation pipeline.*
"""


def _estimate_severity(state: InvestigationState) -> str:
    """Estimate severity from confidence and category."""
    loc = state.get("verified_location")
    confidence = 0
    if loc:
        confidence = loc.confidence if hasattr(loc, "confidence") else loc.get("confidence", 0) if isinstance(loc, dict) else 0

    category = state.get("issue_category", "")
    high_severity_categories = {"security", "server_error", "accessibility", "error_boundary"}

    if category in high_severity_categories or confidence > 0.9:
        return "P0"
    elif confidence > 0.6:
        return "P1"
    return "P2"


async def _send_telegram_notification(
    state: InvestigationState,
    github_issue_url: str | None,
):
    """Send enriched Telegram notification with full RCA details."""
    issue_id = state.get("issue_id", "unknown")
    issue_text = state.get("issue_text", "")
    category = state.get("issue_category", "unknown")

    loc = state.get("verified_location")
    file_info = ""
    if loc:
        fp = loc.file_path if hasattr(loc, "file_path") else loc.get("file_path", "") if isinstance(loc, dict) else ""
        ln = loc.line_number if hasattr(loc, "line_number") else loc.get("line_number", "") if isinstance(loc, dict) else ""
        file_info = f"\nFile: {fp}:{ln}"

    # Build message
    severity = _estimate_severity(state)
    lines = [
        f"[{severity}] Fix Refused",
        f"Issue: {issue_text[:100]}",
        f"Category: {category}",
        file_info,
    ]

    if github_issue_url:
        lines.append(f"\nGitHub: {github_issue_url}")

    message = "\n".join(line for line in lines if line)

    try:
        from backend.utils.telegram_notifier import send_notification
        await send_notification(title=f"[{severity}] Fix Refused", body=message)
    except ImportError:
        logger.debug("Telegram notifier not available")
    except Exception as e:
        logger.warning(f"Telegram notification failed: {e}")
