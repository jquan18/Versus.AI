"""
Test Run Repository - Persist test runs to Supabase for history tracking.
"""
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional

from backend.utils.supabase_client import get_supabase_client
from backend.utils.test_run_mappers import build_test_run_record

logger = logging.getLogger(__name__)


class TestRunRepository:
    """Repository for persisting test runs in Supabase."""

    def __init__(self):
        self.client = get_supabase_client()
        self.table = self.client.table("test_runs")

    async def create_test_run(
        self,
        test_id: str,
        config: Dict[str, Any],
        user_id: Optional[str] = None,
    ) -> None:
        """Insert a new test run row at test start."""
        record = build_test_run_record(test_id, config, user_id=user_id)
        try:
            self.table.insert(record).execute()
        except Exception as e:
            # Some Supabase deployments wire `test_runs.user_id` to a different users table
            # (e.g. auth.users) than the one this app writes to. If that FK is misaligned,
            # we still want to persist the run rather than fail the whole test.
            msg = str(e)
            if ("user_id" in msg and "foreign key" in msg) or ("23503" in msg and "user_id" in msg):
                logger.warning(
                    f"Failed to create test run {test_id} with user_id={user_id} (FK mismatch). Retrying without user_id. Error: {e}"
                )
                try:
                    record["user_id"] = None
                    self.table.insert(record).execute()
                    return
                except Exception as e2:
                    logger.error(f"Retry without user_id also failed for test run {test_id}: {e2}")
                    return

            logger.error(f"Failed to create test run {test_id}: {e}")

    async def finalize_test_run(
        self,
        test_id: str,
        results: Dict[str, Any],
    ) -> None:
        """Update test run row with final results."""
        update = {
            "status": results.get("status", "completed"),
            "target_results": results.get("target_results", {}),
            "agent_results": results.get("agent_results", []),
            "root_causes": results.get("root_causes", []),
            "evaluation": results.get("evaluation"),
            "stopped": results.get("stopped", False),
            "summary": results.get("summary"),
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            self.table.update(update).eq("id", test_id).execute()
        except Exception as e:
            logger.error(f"Failed to finalize test run {test_id}: {e}")
