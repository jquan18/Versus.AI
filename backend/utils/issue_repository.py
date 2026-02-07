"""
Issue Repository - Store and retrieve historical issues for similarity matching.

Provides:
<<<<<<< HEAD
- Store issues from test runs with reproduction steps and video paths
=======
- Store issues from test runs
>>>>>>> 33854f7 (feat: Add historical issue linking to RCA)
- Find similar historical issues using text similarity
- Track issue trends and patterns
"""
import uuid
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from difflib import SequenceMatcher

from backend.utils.supabase_client import get_supabase_client


class IssueRepository:
    """Repository for managing historical issues in Supabase."""

    def __init__(self):
        self.client = get_supabase_client()
        self.table = self.client.table("historical_issues")

    def _generate_issue_id(self) -> str:
        """Generate a unique issue ID."""
        short_uuid = str(uuid.uuid4())[:8].upper()
        return f"ISSUE-{short_uuid}"

    def _calculate_similarity(self, text1: str, text2: str) -> float:
        """
        Calculate text similarity between two strings.
        
        Uses SequenceMatcher for fuzzy string matching.
        Returns a score between 0.0 and 1.0.
        """
        if not text1 or not text2:
            return 0.0
        return SequenceMatcher(None, text1.lower(), text2.lower()).ratio()

    async def store_issue(
        self,
        test_id: str,
        issue_text: str,
        persona: str,
        site: str,
        team: str,
        severity: str,
        root_cause: str,
        affected_component: str,
<<<<<<< HEAD
        suggested_fix: str,
        reproduction_steps: Optional[List[str]] = None,
        video_path: Optional[str] = None
=======
        suggested_fix: str
>>>>>>> 33854f7 (feat: Add historical issue linking to RCA)
    ) -> Dict[str, Any]:
        """
        Store a new issue in the historical database.
        
        Args:
            test_id: The test run ID that detected this issue
            issue_text: The issue description
            persona: Which persona detected this
            site: Which site had the issue
            team: Assigned team (Frontend/Backend/UX/etc.)
            severity: Severity level (P0/P1/P2)
            root_cause: Root cause description
            affected_component: Affected component name
            suggested_fix: Suggested fix description
<<<<<<< HEAD
            reproduction_steps: List of actual browser actions to reproduce (NEW)
            video_path: Path to video recording if available (NEW)
=======
>>>>>>> 33854f7 (feat: Add historical issue linking to RCA)
            
        Returns:
            The created issue record
        """
        issue_id = self._generate_issue_id()
        
        issue_record = {
            "id": issue_id,
            "test_id": test_id,
            "issue_text": issue_text,
            "issue_text_normalized": issue_text.lower().strip(),
            "persona": persona,
            "site": site,
            "team": team,
            "severity": severity,
            "root_cause": root_cause,
            "affected_component": affected_component,
            "suggested_fix": suggested_fix,
<<<<<<< HEAD
            "reproduction_steps": reproduction_steps or [],  # NEW: Actual browser actions
            "video_url": video_path,                          # NEW: Video for debugging
=======
>>>>>>> 33854f7 (feat: Add historical issue linking to RCA)
            "created_at": datetime.utcnow().isoformat(),
            "resolved_at": None,
            "resolution_notes": None,
            "occurrence_count": 1
        }
        
        try:
            response = self.table.insert(issue_record).execute()
            if response.data:
                return response.data[0]
            return issue_record
        except Exception as e:
            print(f"Error storing issue: {e}")
            return issue_record

    async def find_similar_issues(
        self,
        issue_text: str,
        similarity_threshold: float = 0.7,
        limit: int = 5,
        exclude_test_id: Optional[str] = None,
        days_back: int = 30
    ) -> List[Dict[str, Any]]:
        """
        Find similar historical issues using text similarity.
        
        Args:
            issue_text: The issue text to match against
            similarity_threshold: Minimum similarity score (0.0 to 1.0)
            limit: Maximum number of similar issues to return
            exclude_test_id: Exclude issues from this test run
            days_back: Only look at issues from the last N days
            
        Returns:
            List of similar issues with similarity scores
        """
        try:
            # Get recent issues from database
            cutoff_date = (datetime.utcnow() - timedelta(days=days_back)).isoformat()
            
            query = self.table.select("*").gte("created_at", cutoff_date)
            
            if exclude_test_id:
                query = query.neq("test_id", exclude_test_id)
            
            response = query.order("created_at", desc=True).limit(500).execute()
            
            if not response.data:
                return []
            
            # Calculate similarity for each issue
            similar_issues = []
            for issue in response.data:
                similarity = self._calculate_similarity(
                    issue_text, 
                    issue.get("issue_text", "")
                )
                
                if similarity >= similarity_threshold:
                    issue["similarity_score"] = round(similarity, 2)
                    similar_issues.append(issue)
            
            # Sort by similarity score (descending) and limit
            similar_issues.sort(key=lambda x: x["similarity_score"], reverse=True)
            return similar_issues[:limit]
            
        except Exception as e:
            print(f"Error finding similar issues: {e}")
            return []

    async def get_issue_by_id(self, issue_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific issue by its ID."""
        try:
            response = self.table.select("*").eq("id", issue_id).execute()
            if response.data:
                return response.data[0]
            return None
        except Exception as e:
            print(f"Error getting issue {issue_id}: {e}")
            return None

    async def increment_occurrence(self, issue_id: str) -> bool:
        """
        Increment the occurrence count for an issue.
        
        Called when a similar issue is detected again.
        """
        try:
            # Get current count
            issue = await self.get_issue_by_id(issue_id)
            if not issue:
                return False
            
            current_count = issue.get("occurrence_count", 1)
            
            # Update count
            self.table.update({
                "occurrence_count": current_count + 1,
                "last_occurrence": datetime.utcnow().isoformat()
            }).eq("id", issue_id).execute()
            
            return True
        except Exception as e:
            print(f"Error incrementing occurrence for {issue_id}: {e}")
            return False

    async def mark_resolved(
        self, 
        issue_id: str, 
        resolution_notes: str = None
    ) -> bool:
        """Mark an issue as resolved."""
        try:
            self.table.update({
                "resolved_at": datetime.utcnow().isoformat(),
                "resolution_notes": resolution_notes
            }).eq("id", issue_id).execute()
            return True
        except Exception as e:
            print(f"Error marking issue {issue_id} as resolved: {e}")
            return False

<<<<<<< HEAD
    async def reopen_issue(self, issue_id: str) -> bool:
        """Reopen a resolved issue."""
        try:
            self.table.update({
                "resolved_at": None,
                "resolution_notes": None
            }).eq("id", issue_id).execute()
            return True
        except Exception as e:
            print(f"Error reopening issue {issue_id}: {e}")
            return False

=======
>>>>>>> 33854f7 (feat: Add historical issue linking to RCA)
    async def get_recurring_issues(
        self, 
        min_occurrences: int = 3,
        days_back: int = 7
    ) -> List[Dict[str, Any]]:
        """
        Get issues that have occurred multiple times recently.
        
        Useful for identifying persistent problems.
        """
        try:
            cutoff_date = (datetime.utcnow() - timedelta(days=days_back)).isoformat()
            
            response = self.table.select("*")\
                .gte("occurrence_count", min_occurrences)\
                .gte("created_at", cutoff_date)\
                .is_("resolved_at", "null")\
                .order("occurrence_count", desc=True)\
                .execute()
            
            return response.data if response.data else []
        except Exception as e:
            print(f"Error getting recurring issues: {e}")
            return []

    async def get_issue_trends(self, days_back: int = 7) -> Dict[str, Any]:
        """
        Get issue statistics and trends.
        
        Returns:
            Dict with counts by team, severity, and daily breakdown
        """
        try:
            cutoff_date = (datetime.utcnow() - timedelta(days=days_back)).isoformat()
            
            response = self.table.select("*")\
                .gte("created_at", cutoff_date)\
                .execute()
            
            if not response.data:
                return {"total": 0, "by_team": {}, "by_severity": {}}
            
            issues = response.data
            
            # Count by team
            by_team = {}
            for issue in issues:
                team = issue.get("team", "Unknown")
                by_team[team] = by_team.get(team, 0) + 1
            
            # Count by severity
            by_severity = {}
            for issue in issues:
                severity = issue.get("severity", "P2")
                by_severity[severity] = by_severity.get(severity, 0) + 1
            
            # Unresolved count
            unresolved = len([i for i in issues if not i.get("resolved_at")])
            
            return {
                "total": len(issues),
                "unresolved": unresolved,
                "by_team": by_team,
                "by_severity": by_severity
            }
            
        except Exception as e:
            print(f"Error getting issue trends: {e}")
            return {"total": 0, "by_team": {}, "by_severity": {}}

    async def list_issues(
        self,
        team: Optional[str] = None,
        severity: Optional[str] = None,
        resolved: Optional[bool] = None,
        days_back: int = 30,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        List issues with optional filters.
        
        Args:
            team: Filter by team
            severity: Filter by severity (P0, P1, P2)
            resolved: Filter by resolution status
            days_back: Only include issues from last N days
            limit: Maximum number of issues to return
            
        Returns:
            List of issue records
        """
        try:
            cutoff_date = (datetime.utcnow() - timedelta(days=days_back)).isoformat()
            
            query = self.table.select("*").gte("created_at", cutoff_date)
            
            if team:
                query = query.eq("team", team)
            
            if severity:
                query = query.eq("severity", severity)
            
            if resolved is not None:
                if resolved:
                    query = query.not_.is_("resolved_at", "null")
                else:
                    query = query.is_("resolved_at", "null")
            
            response = query.order("created_at", desc=True).limit(limit).execute()
            
            return response.data if response.data else []
            
        except Exception as e:
            print(f"Error listing issues: {e}")
            return []

