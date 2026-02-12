"""
MCP tools for issue tracking and analysis.
"""
from typing import Optional

from backend.mcp.server import mcp
from backend.utils.issue_repository import IssueRepository


@mcp.tool()
async def list_issues(
    team: Optional[str] = None,
    severity: Optional[str] = None,
    resolved: Optional[bool] = None,
    days_back: int = 30,
    limit: int = 50,
) -> dict:
    """List detected UX issues with optional filters.

    Args:
        team: Filter by team (e.g. "Frontend", "Backend", "UX").
        severity: Filter by severity — "P0" (critical), "P1" (high), "P2" (medium).
        resolved: Filter by resolution status (true/false/omit for all).
        days_back: Only include issues from the last N days.
        limit: Maximum number of issues to return.

    Returns:
        List of issue records.
    """
    repo = IssueRepository()
    issues = await repo.list_issues(
        team=team,
        severity=severity,
        resolved=resolved,
        days_back=days_back,
        limit=limit,
    )
    return {"issues": issues, "count": len(issues)}


@mcp.tool()
async def get_issue_trends(days_back: int = 7) -> dict:
    """Get issue statistics and trends.

    Returns counts by team, severity, and resolution status.

    Args:
        days_back: Look back this many days for trend data.

    Returns:
        Trend data with totals by team and severity.
    """
    repo = IssueRepository()
    return await repo.get_issue_trends(days_back=days_back)


@mcp.tool()
async def get_recurring_issues(min_occurrences: int = 3, days_back: int = 7) -> dict:
    """Get issues that keep appearing across test runs.

    Useful for identifying persistent UX problems that haven't been fixed.

    Args:
        min_occurrences: Minimum occurrence count to qualify as recurring.
        days_back: Look back this many days.

    Returns:
        List of recurring issue records.
    """
    repo = IssueRepository()
    issues = await repo.get_recurring_issues(
        min_occurrences=min_occurrences,
        days_back=days_back,
    )
    return {"recurring_issues": issues, "count": len(issues)}


@mcp.tool()
async def search_similar_issues(
    issue_text: str,
    similarity_threshold: float = 0.7,
    limit: int = 5,
    days_back: int = 30,
) -> dict:
    """Search for historically similar issues using text matching.

    Args:
        issue_text: The issue description to search for.
        similarity_threshold: Minimum similarity score (0.0 to 1.0).
        limit: Maximum number of results.
        days_back: Only search within the last N days.

    Returns:
        List of similar issues with similarity scores.
    """
    repo = IssueRepository()
    issues = await repo.find_similar_issues(
        issue_text=issue_text,
        similarity_threshold=similarity_threshold,
        limit=limit,
        days_back=days_back,
    )
    return {"similar_issues": issues, "count": len(issues)}


@mcp.tool()
async def resolve_issue(issue_id: str, resolution_notes: Optional[str] = None) -> dict:
    """Mark an issue as resolved.

    Args:
        issue_id: The issue ID (e.g. "ISSUE-ABC12345").
        resolution_notes: Optional notes about how it was resolved.

    Returns:
        Confirmation or error.
    """
    repo = IssueRepository()
    success = await repo.mark_resolved(issue_id, resolution_notes=resolution_notes)
    if success:
        return {"issue_id": issue_id, "status": "resolved", "message": "Issue marked as resolved"}
    return {"error": f"Failed to resolve issue {issue_id} — may not exist"}
