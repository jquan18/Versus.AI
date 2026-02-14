"""Entry point for running the investigation pipeline on detected issues."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from langgraph.checkpoint.memory import MemorySaver

try:
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    _HAS_POSTGRES_CHECKPOINTER = True
except ImportError:
    _HAS_POSTGRES_CHECKPOINTER = False

from backend.config import get_settings
from backend.investigation.graph import build_investigation_graph
from backend.investigation.state import InvestigationState

logger = logging.getLogger(__name__)


async def _get_checkpointer():
    """Return an AsyncPostgresSaver if SUPABASE_DB_URL is configured, else MemorySaver.

    The Postgres checkpointer persists pipeline state to the database so that
    investigations can be resumed after a crash or restart.  When no DB URL is
    provided (local dev, tests) we fall back to an in-memory saver that still
    satisfies the LangGraph checkpointer interface but does not survive restarts.
    """
    settings = get_settings()
    db_url = settings.SUPABASE_DB_URL

    if db_url and _HAS_POSTGRES_CHECKPOINTER:
        try:
            checkpointer = AsyncPostgresSaver.from_conn_string(db_url)
            await checkpointer.setup()
            logger.info("Using AsyncPostgresSaver for investigation checkpointing")
            return checkpointer
        except Exception as exc:
            logger.warning(
                "Failed to initialize Postgres checkpointer, falling back to MemorySaver: %s",
                exc,
            )

    logger.info("Using MemorySaver for investigation checkpointing")
    return MemorySaver()


class InvestigationRunner:
    """Runs the LangGraph investigation pipeline for detected issues."""

    def __init__(self, repo_path: str, repo_info: dict):
        self._repo_path = repo_path
        self._repo_info = repo_info
        self._graph_builder = build_investigation_graph()
        # Compiled graph is created lazily via _get_compiled_graph() so the
        # async checkpointer can be initialised inside an event loop.
        self._compiled_graph = None

    async def _get_compiled_graph(self):
        """Compile the graph with a checkpointer (created once, cached)."""
        if self._compiled_graph is None:
            checkpointer = await _get_checkpointer()
            self._compiled_graph = self._graph_builder.compile(
                checkpointer=checkpointer,
            )
        return self._compiled_graph

    async def investigate_issue(
        self,
        issue_id: str,
        issue_text: str,
        issue_category: str,
        cdp_evidence: dict,
    ) -> dict:
        """Run investigation pipeline for a single issue."""
        initial_state: InvestigationState = {
            "issue_id": issue_id,
            "issue_text": issue_text,
            "issue_category": issue_category,
            "cdp_evidence": cdp_evidence,
            "repo_path": self._repo_path,
            "repo_info": self._repo_info,
            "search_plan": {},
            "agents_to_invoke": [],
            "tracer_results": [],
            "verified_location": None,
            "fix_proposal": None,
            "memory_recall": None,
            "memory_context": None,
            "developer_decision": None,
            "pr_url": None,
            "regression_result": None,
            "auto_merged": False,
            "memory_stored": False,
            "test_id": None,
            "errors": [],
            "retry_count": 0,
        }

        config = {"configurable": {"thread_id": issue_id}}

        try:
            graph = await self._get_compiled_graph()
            # 10-minute timeout prevents runaway investigations from blocking
            result = await asyncio.wait_for(
                graph.ainvoke(initial_state, config=config),
                timeout=600,
            )
            return {
                "issue_id": issue_id,
                "verified_location": result.get("verified_location"),
                "fix_proposal": result.get("fix_proposal"),
                "developer_decision": result.get("developer_decision"),
                "pr_url": result.get("pr_url"),
                "memory_stored": result.get("memory_stored"),
                "errors": result.get("errors", []),
            }
        except asyncio.TimeoutError:
            logger.error("Investigation timed out for %s after 600s", issue_id)
            return {
                "issue_id": issue_id,
                "verified_location": None,
                "fix_proposal": None,
                "errors": ["Investigation timed out after 10 minutes"],
            }
        except Exception as e:
            logger.error("Investigation failed for %s: %s", issue_id, e)
            return {
                "issue_id": issue_id,
                "verified_location": None,
                "fix_proposal": None,
                "errors": [str(e)],
            }

    async def investigate_batch(
        self, issues: list[dict], *, batch_timeout: float = 900
    ) -> list[dict]:
        """Run investigation pipeline for multiple issues in parallel.

        Args:
            issues: List of issue dicts with issue_id, issue_text, etc.
            batch_timeout: Max seconds for the entire batch (default 15 min).
        """
        tasks = [
            self.investigate_issue(
                issue_id=issue["issue_id"],
                issue_text=issue["issue_text"],
                issue_category=issue["issue_category"],
                cdp_evidence=issue.get("cdp_evidence", {}),
            )
            for issue in issues
        ]
        try:
            results = await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=True),
                timeout=batch_timeout,
            )
        except asyncio.TimeoutError:
            logger.error("Batch investigation timed out after %ss for %d issues", batch_timeout, len(issues))
            return [
                {
                    "issue_id": issue.get("issue_id", "unknown"),
                    "verified_location": None,
                    "fix_proposal": None,
                    "errors": [f"Batch timed out after {batch_timeout}s"],
                }
                for issue in issues
            ]
        # Convert exceptions to error dicts so one failure doesn't kill the batch
        cleaned = []
        for i, r in enumerate(results):
            if isinstance(r, Exception):
                logger.error("Batch issue %s failed: %s", issues[i].get("issue_id"), r)
                cleaned.append({
                    "issue_id": issues[i].get("issue_id", "unknown"),
                    "verified_location": None,
                    "fix_proposal": None,
                    "errors": [str(r)],
                })
            else:
                cleaned.append(r)
        return cleaned
