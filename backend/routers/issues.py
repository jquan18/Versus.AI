"""
Issues Router - API endpoints for historical issue management.

Provides endpoints for:
- Listing historical issues
- Getting issue trends and statistics
- Marking issues as resolved
- Finding similar issues
"""
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel

from backend.utils.issue_repository import IssueRepository


router = APIRouter(prefix="/api/issues", tags=["Issues"])


class ResolveIssueRequest(BaseModel):
    """Request body for resolving an issue."""
    resolution_notes: Optional[str] = None


class IssueSearchRequest(BaseModel):
    """Request body for finding similar issues."""
    issue_text: str
    similarity_threshold: float = 0.7
    limit: int = 5


@router.get("")
async def list_issues(
    team: Optional[str] = Query(None, description="Filter by team"),
    severity: Optional[str] = Query(None, description="Filter by severity (P0/P1/P2)"),
    resolved: Optional[bool] = Query(None, description="Filter by resolved status"),
    days_back: int = Query(30, description="Look back N days"),
    limit: int = Query(100, description="Maximum results")
):
    """
    List historical issues with optional filters.
    
    Returns a list of issues sorted by creation date (newest first).
    """
    repository = IssueRepository()
    
    try:
        # Get issues from repository (we'll filter in-memory for now)
        from datetime import datetime, timedelta
        cutoff_date = (datetime.utcnow() - timedelta(days=days_back)).isoformat()
        
        response = repository.table.select("*")\
            .gte("created_at", cutoff_date)\
            .order("created_at", desc=True)\
            .limit(limit)\
            .execute()
        
        if not response.data:
            return {"issues": [], "total": 0}
        
        issues = response.data
        
        # Apply filters
        if team:
            issues = [i for i in issues if i.get("team") == team]
        if severity:
            issues = [i for i in issues if i.get("severity") == severity]
        if resolved is not None:
            if resolved:
                issues = [i for i in issues if i.get("resolved_at") is not None]
            else:
                issues = [i for i in issues if i.get("resolved_at") is None]
        
        return {
            "issues": issues,
            "total": len(issues)
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error listing issues: {str(e)}"
        )


@router.get("/trends")
async def get_issue_trends(
    days_back: int = Query(7, description="Analysis period in days")
):
    """
    Get issue statistics and trends.
    
    Returns:
    - Total issues in period
    - Count by team
    - Count by severity
    - Unresolved count
    """
    repository = IssueRepository()
    
    try:
        trends = await repository.get_issue_trends(days_back=days_back)
        return trends
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error getting trends: {str(e)}"
        )


@router.get("/recurring")
async def get_recurring_issues(
    min_occurrences: int = Query(3, description="Minimum occurrence count"),
    days_back: int = Query(7, description="Look back N days")
):
    """
    Get issues that have occurred multiple times.
    
    These are persistent problems that need attention.
    """
    repository = IssueRepository()
    
    try:
        recurring = await repository.get_recurring_issues(
            min_occurrences=min_occurrences,
            days_back=days_back
        )
        return {
            "recurring_issues": recurring,
            "total": len(recurring)
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error getting recurring issues: {str(e)}"
        )


@router.get("/{issue_id}")
async def get_issue(issue_id: str):
    """
    Get a specific issue by ID.
    """
    repository = IssueRepository()
    
    issue = await repository.get_issue_by_id(issue_id)
    if not issue:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Issue {issue_id} not found"
        )
    
    return issue


@router.post("/search")
async def search_similar_issues(request: IssueSearchRequest):
    """
    Find issues similar to the provided text.
    
    Useful for checking if an issue has been seen before.
    """
    repository = IssueRepository()
    
    try:
        similar = await repository.find_similar_issues(
            issue_text=request.issue_text,
            similarity_threshold=request.similarity_threshold,
            limit=request.limit
        )
        return {
            "similar_issues": similar,
            "total": len(similar),
            "search_text": request.issue_text[:100]
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error searching issues: {str(e)}"
        )


@router.patch("/{issue_id}/resolve")
async def resolve_issue(issue_id: str, request: ResolveIssueRequest):
    """
    Mark an issue as resolved.
    
    Optionally include resolution notes describing how it was fixed.
    """
    repository = IssueRepository()
    
    # Check issue exists
    issue = await repository.get_issue_by_id(issue_id)
    if not issue:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Issue {issue_id} not found"
        )
    
    # Mark as resolved
    success = await repository.mark_resolved(
        issue_id=issue_id,
        resolution_notes=request.resolution_notes
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to resolve issue"
        )
    
    # Return updated issue
    updated_issue = await repository.get_issue_by_id(issue_id)
    return updated_issue


@router.patch("/{issue_id}/reopen")
async def reopen_issue(issue_id: str):
    """
    Reopen a previously resolved issue.
    """
    repository = IssueRepository()
    
    # Check issue exists
    issue = await repository.get_issue_by_id(issue_id)
    if not issue:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Issue {issue_id} not found"
        )
    
    try:
        repository.table.update({
            "resolved_at": None,
            "resolution_notes": None
        }).eq("id", issue_id).execute()
        
        updated_issue = await repository.get_issue_by_id(issue_id)
        return updated_issue
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to reopen issue: {str(e)}"
        )
