"""GitHub PR watcher: learns from human fixes on refused issues."""
import asyncio
import logging
from typing import Any, Optional

from github import Github

from backend.config import get_settings
from backend.utils.supabase_client import get_supabase_client

logger = logging.getLogger(__name__)


async def handle_pr_merged(pr_data: dict) -> Optional[dict]:
    """Handle a merged PR that may reference a Versus.AI issue.

    Called from a GitHub webhook handler when a PR is merged.
    Checks if the PR references an ISSUE-{id} and updates the
    bug_resolutions record with the human fix.
    """
    pr_title = pr_data.get("title", "")
    pr_body = pr_data.get("body", "")
    pr_url = pr_data.get("html_url", "")
    pr_number = pr_data.get("number")
    merged_by = pr_data.get("merged_by", {}).get("login", "unknown")

    # Extract ISSUE-{id} references from title or body
    import re
    issue_refs = re.findall(r"ISSUE-([A-Za-z0-9]+)", f"{pr_title} {pr_body}")

    if not issue_refs:
        return None

    settings = get_settings()
    supabase = get_supabase_client()

    results = []
    for issue_id in set(issue_refs):
        full_issue_id = f"ISSUE-{issue_id}"
        try:
            # Find the refused bug_resolutions record
            query_result = await asyncio.to_thread(
                lambda iid=full_issue_id: supabase.table("bug_resolutions")
                .select("*")
                .eq("issue_id", iid)
                .eq("developer_decision", "refuse")
                .order("created_at", desc=True)
                .limit(1)
                .execute()
            )

            if not query_result.data:
                logger.debug(f"No refused resolution found for {full_issue_id}")
                continue

            record = query_result.data[0]
            resolution_id = record["id"]

            # Get the PR diff
            diff = await _get_pr_diff(pr_data, settings)

            # Update the resolution record
            update_data = {
                "human_fix_pr_url": pr_url,
                "human_fix_diff": diff,
                "fix_source": "human_manual",
                "resolved_at": "now()",
            }

            await asyncio.to_thread(
                lambda: supabase.table("bug_resolutions")
                .update(update_data)
                .eq("id", resolution_id)
                .execute()
            )

            logger.info(
                f"Updated resolution {resolution_id} with human fix from PR #{pr_number}"
            )

            # Extract pattern from human fix
            if diff and settings.OPENAI_API_KEY:
                try:
                    pattern = await _extract_human_fix_pattern(
                        record["issue_text"], diff, settings
                    )
                    if pattern:
                        await asyncio.to_thread(
                            lambda: supabase.table("bug_resolutions")
                            .update(pattern)
                            .eq("id", resolution_id)
                            .execute()
                        )
                except Exception as e:
                    logger.warning(f"Failed to extract pattern from human fix: {e}")

            results.append({
                "issue_id": full_issue_id,
                "resolution_id": resolution_id,
                "pr_url": pr_url,
            })

        except Exception as e:
            logger.error(f"Error processing PR for {full_issue_id}: {e}")

    return {"updated": results} if results else None


async def _get_pr_diff(pr_data: dict, settings: Any) -> Optional[dict]:
    """Fetch the PR diff from GitHub API."""
    try:
        repo_name = pr_data.get("base", {}).get("repo", {}).get("full_name")
        pr_number = pr_data.get("number")

        if not repo_name or not pr_number or not settings.GITHUB_TOKEN:
            return None

        gh = Github(settings.GITHUB_TOKEN)
        repo = gh.get_repo(repo_name)
        pr = repo.get_pull(pr_number)

        files_changed = []
        for f in pr.get_files():
            files_changed.append({
                "filename": f.filename,
                "status": f.status,
                "additions": f.additions,
                "deletions": f.deletions,
                "patch": f.patch[:2000] if f.patch else None,
            })

        return {
            "files_changed": files_changed,
            "total_additions": sum(f["additions"] for f in files_changed),
            "total_deletions": sum(f["deletions"] for f in files_changed),
        }

    except Exception as e:
        logger.warning(f"Failed to fetch PR diff: {e}")
        return None


async def _extract_human_fix_pattern(
    issue_text: str, diff: dict, settings: Any
) -> Optional[dict]:
    """Extract pattern from human's fix approach."""
    from openai import AsyncOpenAI

    files_summary = "\n".join(
        f"- {f['filename']}: +{f['additions']}/-{f['deletions']}"
        for f in diff.get("files_changed", [])[:10]
    )

    patches = "\n\n".join(
        f"### {f['filename']}\n```\n{f['patch']}\n```"
        for f in diff.get("files_changed", [])[:5]
        if f.get("patch")
    )

    prompt = f"""A developer manually fixed this issue (they refused our AI fix and did it themselves).
Analyze their approach and extract a pattern.

Issue: {issue_text}

Files changed:
{files_summary}

Key patches:
{patches[:2000]}

Respond in exactly this format:
PATTERN: <one-line pattern description>
RULE: <one-line rule for future>
PREVENTION: <one-line prevention hint>"""

    client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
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
