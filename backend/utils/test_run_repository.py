"""
Test Run Repository - Persist test runs to Supabase for history tracking.
"""
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional

from backend.utils.supabase_client import get_supabase_client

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
        record = {
            "id": test_id,
            "user_id": user_id,
            "status": "running",
            "deriv_url": config.get("deriv_url", ""),
            "competitor_url": config.get("competitor_url", ""),
            "network_profile": config.get("network_profile", "4G"),
            "device_profile": config.get("device_profile", "Mobile"),
            "ai_instruction": config.get("ai_instruction"),
            "locale": config.get("locale", "en-US"),
            "enabled_persona_ids": config.get("enabled_persona_ids", []),
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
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
            "deriv_completion_rate": results.get("deriv_completion_rate", 0.0),
            "competitor_completion_rate": results.get("competitor_completion_rate", 0.0),
            "agent_results": results.get("agent_results", []),
            "root_causes": results.get("root_causes", []),
            "evaluation": results.get("evaluation"),
            "deriv_composite_score": results.get("deriv_composite_score"),
            "competitor_composite_score": results.get("competitor_composite_score"),
            "deriv_evaluation": results.get("deriv_evaluation"),
            "competitor_evaluation": results.get("competitor_evaluation"),
            "stopped": results.get("stopped", False),
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            self.table.update(update).eq("id", test_id).execute()
        except Exception as e:
            logger.error(f"Failed to finalize test run {test_id}: {e}")
