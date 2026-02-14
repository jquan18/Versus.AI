"""Memory agent node: checks if a similar issue was previously resolved."""
import asyncio
import logging
from typing import Any, Optional

from openai import AsyncOpenAI

from backend.config import get_settings
from backend.investigation.state import InvestigationState
from backend.utils.supabase_client import get_supabase_client

logger = logging.getLogger(__name__)


async def check_memory(state: InvestigationState) -> dict[str, Any]:
    """Check bug resolution memory for previously resolved similar issues.

    1. Embed issue_text via OpenAI embeddings
    2. Query match_bug_resolutions RPC
    3. If similarity > 0.9 AND regression_passed -> short-circuit with known fix
    4. If similarity > 0.7 -> include as context for tracers
    """
    issue_text = state.get("issue_text", "")
    if not issue_text:
        return {"memory_stored": False}

    settings = get_settings()
    if not settings.OPENAI_API_KEY:
        logger.warning("No OPENAI_API_KEY, skipping memory check")
        return {"memory_stored": False}

    try:
        # 1. Get embedding for current issue
        client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        embedding_response = await client.embeddings.create(
            model=settings.EMBEDDING_MODEL,
            input=issue_text,
        )
        query_embedding = embedding_response.data[0].embedding

        # 2. Query Supabase for similar past resolutions
        supabase = get_supabase_client()
        result = await asyncio.to_thread(
            lambda: supabase.rpc(
                "match_bug_resolutions",
                {
                    "query_embedding": query_embedding,
                    "match_threshold": 0.7,
                    "match_count": 5,
                },
            ).execute()
        )

        matches = result.data if result.data else []

        if not matches:
            logger.info(f"No memory matches for: {issue_text[:80]}")
            return {"memory_stored": False}

        best_match = matches[0]
        similarity = best_match.get("similarity", 0)

        logger.info(
            f"Memory match: similarity={similarity:.3f}, "
            f"file={best_match.get('root_cause_file')}, "
            f"decision={best_match.get('developer_decision')}"
        )

        # 3. High-confidence short-circuit
        if (
            similarity > 0.9
            and best_match.get("regression_passed") is True
            and best_match.get("fix_before")
            and best_match.get("fix_after")
        ):
            from backend.investigation.state import FixProposalData, CodeLocation

            logger.info(f"Memory recall! Reusing fix from {best_match['id']}")
            return {
                "memory_stored": False,
                "memory_recall": True,
                "verified_location": CodeLocation(
                    file_path=best_match.get("root_cause_file", ""),
                    line_number=best_match.get("root_cause_line", 0),
                    code_snippet=best_match.get("root_cause_code", ""),
                    confidence=similarity,
                    explanation=f"Memory recall: {best_match.get('pattern', 'Previously resolved issue')}",
                    tracer_source="memory_agent",
                ),
                "fix_proposal": FixProposalData(
                    file_path=best_match.get("root_cause_file", ""),
                    line_number=best_match.get("root_cause_line", 0),
                    code_before=best_match["fix_before"],
                    code_after=best_match["fix_after"],
                    language="",
                    explanation=f"Recalled from bug resolution memory (similarity: {similarity:.2f})",
                ),
            }

        # 4. Medium-confidence: include as context for tracers
        if similarity > 0.7:
            memory_context = [
                {
                    "issue_text": m.get("issue_text"),
                    "root_cause_file": m.get("root_cause_file"),
                    "root_cause_line": m.get("root_cause_line"),
                    "fix_before": m.get("fix_before"),
                    "fix_after": m.get("fix_after"),
                    "pattern": m.get("pattern"),
                    "similarity": m.get("similarity"),
                }
                for m in matches
                if m.get("similarity", 0) > 0.7
            ]
            return {
                "memory_stored": False,
                "memory_context": memory_context,
            }

        return {"memory_stored": False}

    except Exception as e:
        logger.error(f"Memory check failed: {e}")
        return {"memory_stored": False, "errors": [f"Memory check: {e}"]}
