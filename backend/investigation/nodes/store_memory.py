"""Store memory node: persists investigation results for future recall."""
import asyncio
import logging
from typing import Any

from openai import AsyncOpenAI

from backend.config import get_settings
from backend.investigation.state import InvestigationState
from backend.utils.supabase_client import get_supabase_client

logger = logging.getLogger(__name__)


async def store_memory(state: InvestigationState) -> dict[str, Any]:
    """Store the full investigation lifecycle in bug_resolutions table.

    1. Store full lifecycle in bug_resolutions
    2. Embed issue_text and store embedding
    3. Extract pattern/rule via LLM after successful resolution
    4. Store tracer execution logs in investigation_traces
    """
    issue_id = state.get("issue_id", "")
    issue_text = state.get("issue_text", "")
    test_id = state.get("test_id", "")

    if not issue_text:
        return {"memory_stored": False}

    settings = get_settings()
    supabase = get_supabase_client()

    try:
        # Extract location info
        loc = state.get("verified_location")
        root_cause_file = None
        root_cause_line = None
        root_cause_code = None
        tracer_source = None
        confidence = 0.0

        if loc:
            if hasattr(loc, "file_path"):
                root_cause_file = loc.file_path
                root_cause_line = loc.line_number
                root_cause_code = loc.code_snippet
                tracer_source = loc.tracer_source
                confidence = loc.confidence
            elif isinstance(loc, dict):
                root_cause_file = loc.get("file_path")
                root_cause_line = loc.get("line_number")
                root_cause_code = loc.get("code_snippet")
                tracer_source = loc.get("tracer_source")
                confidence = loc.get("confidence", 0)

        # Extract fix info
        fix = state.get("fix_proposal")
        fix_file = None
        fix_before = None
        fix_after = None
        fix_source = "ai_generated"

        if state.get("memory_recall"):
            fix_source = "memory_recall"

        if fix:
            if hasattr(fix, "file_path"):
                fix_file = fix.file_path
                fix_before = fix.code_before
                fix_after = fix.code_after
            elif isinstance(fix, dict):
                fix_file = fix.get("file_path")
                fix_before = fix.get("code_before")
                fix_after = fix.get("code_after")

        # Build the record
        record = {
            "issue_id": issue_id or None,
            "test_id": test_id,
            "issue_text": issue_text,
            "issue_category": state.get("issue_category", "unknown"),
            "root_cause_file": root_cause_file,
            "root_cause_line": root_cause_line,
            "root_cause_code": root_cause_code,
            "tracer_source": tracer_source,
            "confidence": confidence,
            "fix_source": fix_source,
            "fix_file": fix_file,
            "fix_before": fix_before,
            "fix_after": fix_after,
            "developer_decision": state.get("developer_decision"),
            "regression_passed": (
                state.get("regression_result", {}).get("passed")
                if isinstance(state.get("regression_result"), dict)
                else None
            ),
            "auto_merged": state.get("auto_merged", False),
            "pr_url": state.get("pr_url"),
        }

        # 1. Insert into bug_resolutions
        result = await asyncio.to_thread(
            lambda: supabase.table("bug_resolutions").insert(record).execute()
        )
        resolution_id = result.data[0]["id"] if result.data else None
        logger.info(f"Stored bug resolution: {resolution_id}")

        # 2. Generate and store embedding
        if settings.OPENAI_API_KEY:
            try:
                client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
                embed_resp = await client.embeddings.create(
                    model=settings.EMBEDDING_MODEL,
                    input=issue_text,
                )
                embedding = embed_resp.data[0].embedding

                if resolution_id:
                    await asyncio.to_thread(
                        lambda: supabase.table("bug_resolutions")
                        .update({"embedding": embedding})
                        .eq("id", resolution_id)
                        .execute()
                    )
                    logger.info(f"Stored embedding for resolution {resolution_id}")
            except Exception as e:
                logger.warning(f"Failed to store embedding: {e}")

        # 3. Extract pattern via LLM (best-effort)
        if settings.OPENAI_API_KEY and fix_before and fix_after:
            try:
                pattern_result = await _extract_pattern(
                    issue_text, root_cause_file, fix_before, fix_after, settings
                )
                if resolution_id and pattern_result:
                    await asyncio.to_thread(
                        lambda: supabase.table("bug_resolutions")
                        .update(pattern_result)
                        .eq("id", resolution_id)
                        .execute()
                    )
            except Exception as e:
                logger.warning(f"Failed to extract pattern: {e}")

        # 4. Store tracer execution logs
        tracer_results = state.get("tracer_results", [])
        if tracer_results:
            traces = []
            for tr in tracer_results:
                if isinstance(tr, dict):
                    traces.append({
                        "issue_id": issue_id,
                        "test_id": test_id,
                        "tracer_name": tr.get("tracer_name", "unknown"),
                        "file_path": tr.get("file_path"),
                        "line_number": tr.get("line_number"),
                        "code_snippet": tr.get("code_snippet"),
                        "confidence": tr.get("confidence", 0),
                        "explanation": tr.get("explanation"),
                        "error": tr.get("error"),
                    })
                elif hasattr(tr, "tracer_name"):
                    traces.append({
                        "issue_id": issue_id,
                        "test_id": test_id,
                        "tracer_name": tr.tracer_name,
                        "file_path": tr.file_path,
                        "line_number": tr.line_number,
                        "code_snippet": tr.code_snippet,
                        "confidence": tr.confidence,
                        "explanation": tr.explanation,
                        "error": tr.error,
                    })

            if traces:
                await asyncio.to_thread(
                    lambda: supabase.table("investigation_traces")
                    .insert(traces)
                    .execute()
                )
                logger.info(f"Stored {len(traces)} tracer execution logs")

        return {"memory_stored": True}

    except Exception as e:
        logger.error(f"Failed to store memory: {e}")
        return {"memory_stored": False, "errors": [f"Store memory: {e}"]}


async def _extract_pattern(
    issue_text: str,
    file_path: str | None,
    fix_before: str,
    fix_after: str,
    settings: Any,
) -> dict | None:
    """Use LLM to extract a reusable pattern/rule from the fix."""
    client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

    prompt = f"""Analyze this bug fix and extract a reusable pattern.

Issue: {issue_text}
File: {file_path or 'unknown'}

Before:
```
{fix_before[:500]}
```

After:
```
{fix_after[:500]}
```

Respond in exactly this format:
PATTERN: <one-line pattern description>
RULE: <one-line rule to prevent this>
PREVENTION: <one-line hint for future prevention>"""

    response = await client.chat.completions.create(
        model=settings.MEMORY_SCORING_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=200,
        temperature=0,
    )

    text = response.choices[0].message.content or ""
    result = {}
    for line in text.strip().split("\n"):
        if line.startswith("PATTERN:"):
            result["pattern"] = line[8:].strip()
        elif line.startswith("RULE:"):
            result["rule"] = line[5:].strip()
        elif line.startswith("PREVENTION:"):
            result["prevention_hint"] = line[11:].strip()

    return result if result else None
