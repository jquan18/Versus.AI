"""
Checkpoint Repository - Manages agent_checkpoints table for crash resilience.

Provides:
- Upsert checkpoint (periodic save during agent run)
- Load checkpoint (for retry after crash)
- Update status (running/crashed/retrying/completed)
- Conditional cleanup (only clear if no issues)
"""
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class CheckpointRepository:
    """CRUD operations for the agent_checkpoints table."""

    def __init__(self):
        from backend.supabase_client import supabase
        self._sb = supabase

    async def upsert_checkpoint(
        self,
        test_id: str,
        persona: str,
        site: str,
        *,
        step_number: int = 0,
        status: str = "running",
        retry_count: int = 0,
        thought_history: List[Dict] = None,
        action_history: List[Dict] = None,
        issues_detected: List[str] = None,
        issue_evidence: List[Dict] = None,
        current_metric_value: int = 0,
        emotional_state: str = "calm",
        network_summary: Dict = None,
        performance_summary: Dict = None,
        accessibility_summary: Dict = None,
        last_error: str = None,
    ) -> None:
        """Upsert a checkpoint for a specific agent (test_id + persona + site).

        Uses ON CONFLICT on the unique index to update existing rows.
        """
        row = {
            "test_id": test_id,
            "persona": persona,
            "site": site,
            "step_number": step_number,
            "status": status,
            "retry_count": retry_count,
            "thought_history": thought_history or [],
            "action_history": action_history or [],
            "issues_detected": issues_detected or [],
            "issue_evidence": issue_evidence or [],
            "current_metric_value": current_metric_value,
            "emotional_state": emotional_state,
            "network_summary": network_summary,
            "performance_summary": performance_summary,
            "accessibility_summary": accessibility_summary,
            "last_error": last_error,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            self._sb.table("agent_checkpoints").upsert(
                row,
                on_conflict="test_id,persona,site",
            ).execute()
        except Exception as e:
            logger.warning("Checkpoint upsert failed for %s/%s/%s: %s", test_id, persona, site, e)

    async def mark_crashed(
        self,
        test_id: str,
        persona: str,
        site: str,
        error: str,
    ) -> None:
        """Mark a checkpoint as crashed and append to error_history."""
        try:
            # Fetch current error_history
            resp = (
                self._sb.table("agent_checkpoints")
                .select("error_history, retry_count")
                .eq("test_id", test_id)
                .eq("persona", persona)
                .eq("site", site)
                .maybe_single()
                .execute()
            )
            existing = resp.data or {}
            error_history = existing.get("error_history", [])
            error_history.append({
                "error": error[:2000],
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "retry": existing.get("retry_count", 0),
            })

            self._sb.table("agent_checkpoints").update({
                "status": "crashed",
                "last_error": error[:2000],
                "error_history": error_history,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }).eq("test_id", test_id).eq("persona", persona).eq("site", site).execute()
        except Exception as e:
            logger.warning("mark_crashed failed for %s/%s/%s: %s", test_id, persona, site, e)

    async def mark_retrying(self, test_id: str, persona: str, site: str) -> None:
        """Increment retry_count and set status to retrying."""
        try:
            resp = (
                self._sb.table("agent_checkpoints")
                .select("retry_count")
                .eq("test_id", test_id)
                .eq("persona", persona)
                .eq("site", site)
                .maybe_single()
                .execute()
            )
            current = (resp.data or {}).get("retry_count", 0)
            self._sb.table("agent_checkpoints").update({
                "status": "retrying",
                "retry_count": current + 1,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }).eq("test_id", test_id).eq("persona", persona).eq("site", site).execute()
        except Exception as e:
            logger.warning("mark_retrying failed for %s/%s/%s: %s", test_id, persona, site, e)

    async def mark_completed(self, test_id: str, persona: str, site: str) -> None:
        """Mark checkpoint as completed."""
        try:
            self._sb.table("agent_checkpoints").update({
                "status": "completed",
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }).eq("test_id", test_id).eq("persona", persona).eq("site", site).execute()
        except Exception as e:
            logger.warning("mark_completed failed for %s/%s/%s: %s", test_id, persona, site, e)

    async def load_checkpoint(
        self, test_id: str, persona: str, site: str
    ) -> Optional[Dict[str, Any]]:
        """Load checkpoint data for a crashed agent to enable retry."""
        try:
            resp = (
                self._sb.table("agent_checkpoints")
                .select("*")
                .eq("test_id", test_id)
                .eq("persona", persona)
                .eq("site", site)
                .maybe_single()
                .execute()
            )
            return resp.data
        except Exception as e:
            logger.warning("load_checkpoint failed for %s/%s/%s: %s", test_id, persona, site, e)
            return None

    async def get_retry_count(self, test_id: str, persona: str, site: str) -> int:
        """Get current retry count for an agent."""
        try:
            resp = (
                self._sb.table("agent_checkpoints")
                .select("retry_count")
                .eq("test_id", test_id)
                .eq("persona", persona)
                .eq("site", site)
                .maybe_single()
                .execute()
            )
            return (resp.data or {}).get("retry_count", 0)
        except Exception:
            return 0

    async def cleanup_test_checkpoints(
        self, test_id: str, *, force: bool = False
    ) -> int:
        """Delete checkpoints for a test.

        Args:
            test_id: Test identifier.
            force: If True, delete regardless of issues. If False (default),
                   only delete checkpoints where issues_detected is empty.

        Returns:
            Number of rows deleted.
        """
        try:
            if force:
                resp = (
                    self._sb.table("agent_checkpoints")
                    .delete()
                    .eq("test_id", test_id)
                    .execute()
                )
            else:
                # Only delete checkpoints with zero issues
                resp = (
                    self._sb.table("agent_checkpoints")
                    .delete()
                    .eq("test_id", test_id)
                    .eq("issues_detected", "[]")
                    .execute()
                )
            deleted = len(resp.data) if resp.data else 0
            logger.info(
                "Cleaned up %d checkpoints for test %s (force=%s)",
                deleted, test_id, force,
            )
            return deleted
        except Exception as e:
            logger.warning("cleanup_test_checkpoints failed for %s: %s", test_id, e)
            return 0

    async def get_test_checkpoints(self, test_id: str) -> List[Dict[str, Any]]:
        """Get all checkpoints for a test (for debugging/audit)."""
        try:
            resp = (
                self._sb.table("agent_checkpoints")
                .select("*")
                .eq("test_id", test_id)
                .execute()
            )
            return resp.data or []
        except Exception as e:
            logger.warning("get_test_checkpoints failed for %s: %s", test_id, e)
            return []
