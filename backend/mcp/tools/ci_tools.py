"""
MCP CI/CD Developer Tools — IDE-driven CI/CD workflow.

Provides tools for:
- Connecting GitHub repos
- Configuring project test settings
- Triggering CI tests
- Viewing CI run results
"""
from typing import Optional, List

from backend.mcp.server import mcp
from backend.supabase_client import supabase
from backend.utils.github_repo import normalize_github_repo


@mcp.tool()
async def connect_repo(
    github_repo: str,
    target_path: str = "/signup",
    name: Optional[str] = None,
) -> dict:
    """Connect a GitHub repository for CI/CD testing.

    Args:
        github_repo: Repository in "owner/repo" format.
        target_path: URL path to test (e.g., "/signup", "/register").
        name: Optional project name (defaults to repo name).

    Returns:
        Project ID and setup instructions.
    """
    import secrets

    github_repo = normalize_github_repo(github_repo)
    project_name = name or github_repo.split("/")[-1]
    webhook_secret = secrets.token_hex(32)

    result = supabase.table("projects").insert({
        "name": project_name,
        "github_repo": github_repo,
        "github_webhook_secret": webhook_secret,
        "target_path": target_path,
        "trigger_on_push": True,
        "trigger_on_pr": True,
        "trigger_branches": ["main", "master"],
    }).execute()

    if not result.data:
        return {"error": "Failed to create project"}

    project = result.data[0]
    return {
        "project_id": project["id"],
        "name": project_name,
        "github_repo": github_repo,
        "webhook_url": "/api/webhooks/github",
        "webhook_secret": webhook_secret,
        "instructions": (
            f"Project '{project_name}' created. To complete setup:\n"
            f"1. Go to https://github.com/{github_repo}/settings/hooks\n"
            f"2. Add webhook URL: https://your-domain.com/api/webhooks/github\n"
            f"3. Set content type to application/json\n"
            f"4. Set secret to: {webhook_secret}\n"
            f"5. Select events: Pushes, Pull requests, Releases"
        ),
    }


@mcp.tool()
async def configure_project(
    project_id: str,
    persona_ids: Optional[List[str]] = None,
    network_profile: str = "4G",
    device_profile: str = "Mobile",
    locale: str = "en-US",
    targets: Optional[List[dict]] = None,
    control_target_id: Optional[str] = None,
    trigger_on_push: Optional[bool] = None,
    trigger_on_pr: Optional[bool] = None,
    target_path: Optional[str] = None,
) -> dict:
    """Configure test settings for a connected project.

    Args:
        project_id: Project ID from connect_repo.
        persona_ids: Persona IDs to use in tests (e.g., ["margaret_67_retiree"]).
        network_profile: Network throttling profile (4G, 3G, Slow3G).
        device_profile: Device emulation profile (Mobile, Desktop, Tablet).
        locale: Browser locale (e.g., "en-US", "zh-CN").
        targets: Optional list of target configs (id, name, url, is_control).
        control_target_id: Optional target ID to use as control.
        trigger_on_push: Auto-test on push to main.
        trigger_on_pr: Auto-test on PR open/update.
        target_path: URL path to test (e.g., "/signup").
    """
    update = {}
    if persona_ids is not None:
        update["enabled_persona_ids"] = persona_ids
    if targets is not None:
        update["targets"] = targets
    if control_target_id is not None:
        update["control_target_id"] = control_target_id
    if trigger_on_push is not None:
        update["trigger_on_push"] = trigger_on_push
    if trigger_on_pr is not None:
        update["trigger_on_pr"] = trigger_on_pr
    if target_path is not None:
        update["target_path"] = target_path

    # Store non-persona config as default_test_config
    update["default_test_config"] = {
        "network_profile": network_profile,
        "device_profile": device_profile,
        "locale": locale,
    }

    if not update:
        return {"error": "No configuration provided"}

    result = supabase.table("projects").update(update).eq("id", project_id).execute()
    if not result.data:
        return {"error": "Project not found"}

    return {
        "project_id": project_id,
        "updated": list(update.keys()),
        "message": "Project configuration updated",
    }


@mcp.tool()
async def trigger_ci_test(project_id: str, ref: str = "main") -> dict:
    """Manually trigger a CI test for a project.

    Args:
        project_id: Project ID.
        ref: Git ref to test (branch name, tag, or SHA).

    Returns:
        CI run ID and status.
    """
    # Get project
    project_result = supabase.table("projects").select("*").eq("id", project_id).execute()
    if not project_result.data:
        return {"error": "Project not found"}

    project = project_result.data[0]

    # Create CI run
    ci_run = supabase.table("ci_runs").insert({
        "project_id": project_id,
        "github_event": "manual",
        "github_ref": f"refs/heads/{ref}",
        "github_sha": ref,
        "status": "queued",
    }).execute()

    if not ci_run.data:
        return {"error": "Failed to create CI run"}

    run_id = ci_run.data[0]["id"]

    # Start pipeline in background
    import asyncio
    from backend.utils.ci_pipeline import CIPipeline
    pipeline = CIPipeline()
    asyncio.create_task(pipeline.run(run_id, project, ref))

    return {
        "ci_run_id": run_id,
        "status": "queued",
        "project": project["github_repo"],
        "ref": ref,
        "message": f"CI test triggered for {project['github_repo']}@{ref}",
    }


@mcp.tool()
async def get_ci_runs(project_id: str, limit: int = 10) -> dict:
    """List recent CI test runs for a project.

    Args:
        project_id: Project ID.
        limit: Max number of runs to return (default 10).

    Returns:
        List of CI runs with status and results summary.
    """
    result = supabase.table("ci_runs").select(
        "id, github_event, github_ref, github_sha, status, "
        "target_results, control_target_id, "
        "started_at, completed_at, error_message"
    ).eq("project_id", project_id).order(
        "started_at", desc=True
    ).limit(min(limit, 50)).execute()

    runs = []
    for r in result.data:
        runs.append({
            "id": r["id"],
            "event": r.get("github_event"),
            "ref": r.get("github_ref", "").replace("refs/heads/", ""),
            "sha": (r.get("github_sha", "") or "")[:8],
            "status": r["status"],
            "target_results": r.get("target_results"),
            "control_target_id": r.get("control_target_id"),
            "started_at": r.get("started_at"),
            "completed_at": r.get("completed_at"),
            "error": r.get("error_message"),
        })

    return {
        "project_id": project_id,
        "total": len(runs),
        "runs": runs,
    }


@mcp.tool()
async def get_ci_results(ci_run_id: str) -> dict:
    """Get detailed results for a specific CI test run.

    Args:
        ci_run_id: CI run ID.

    Returns:
        Full test results including root causes, agent results, and completion rates.
    """
    result = supabase.table("ci_runs").select("*").eq("id", ci_run_id).execute()

    if not result.data:
        return {"error": "CI run not found"}

    run = result.data[0]

    return {
        "id": run["id"],
        "status": run["status"],
        "event": run.get("github_event"),
        "ref": run.get("github_ref"),
        "sha": run.get("github_sha"),
        "pr_number": run.get("github_pr_number"),
        "target_results": run.get("target_results"),
        "control_target_id": run.get("control_target_id"),
        "root_causes": run.get("root_causes", []),
        "agent_results": run.get("agent_results", []),
        "build_log": run.get("build_log", ""),
        "error": run.get("error_message"),
        "started_at": run.get("started_at"),
        "completed_at": run.get("completed_at"),
    }
