"""
CI/CD Router — GitHub webhook receiver + CI run management.

Endpoints:
- POST /api/webhooks/github       → Receive GitHub webhook events
- GET  /api/projects/{id}/runs    → List CI runs for a project
- GET  /api/projects/{id}/runs/{run_id} → Get CI run details
- POST /api/projects/{id}/trigger → Manual trigger
"""
import hmac
import hashlib
import logging
from typing import Optional, List

from fastapi import APIRouter, HTTPException, Request, status, Depends
from pydantic import BaseModel, Field

from backend.supabase_client import supabase
from backend.utils.auth_middleware import get_current_user
from backend.utils.github_repo import normalize_github_repo

logger = logging.getLogger(__name__)

router = APIRouter(tags=["ci"])


# ── Response Models ──


class CIRunResponse(BaseModel):
    id: str
    project_id: str
    test_id: Optional[str] = None
    github_event: Optional[str] = None
    github_ref: Optional[str] = None
    github_sha: Optional[str] = None
    github_pr_number: Optional[int] = None
    status: str = "queued"
    build_log: Optional[str] = None
    target_results: Optional[dict] = None
    control_target_id: Optional[str] = None
    root_causes: Optional[list] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    error_message: Optional[str] = None


class TriggerRequest(BaseModel):
    ref: str = Field("main", description="Git ref to test (branch, tag, or SHA)")
    targets: Optional[List[dict]] = Field(
        None,
        description="Optional target list to compare for this run. If omitted, uses project setting.",
    )
    target_paths: Optional[List[str]] = Field(
        None,
        description="Optional target paths (e.g. ['/signin', '/signup']) to test on the CI build. If omitted, uses project setting.",
    )
    control_target_id: Optional[str] = Field(
        None,
        description="Optional control target ID for this run.",
    )
    enabled_persona_ids: Optional[List[str]] = Field(
        None,
        description="Optional persona IDs to run for this trigger. If omitted, uses project setting or defaults.",
    )


# ── Webhook Verification ──


def _verify_signature(payload_body: bytes, signature: str, secret: str) -> bool:
    """Verify GitHub webhook HMAC-SHA256 signature."""
    if not signature or not signature.startswith("sha256="):
        return False
    expected = hmac.new(
        secret.encode("utf-8"),
        payload_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(f"sha256={expected}", signature)


# ── Webhook Endpoint ──


@router.post("/api/webhooks/github", status_code=202)
async def receive_github_webhook(request: Request):
    """Receive and process GitHub webhook events.

    Verifies HMAC signature, creates ci_run record, and enqueues build.
    """
    body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256", "")
    event_type = request.headers.get("X-GitHub-Event", "")
    delivery_id = request.headers.get("X-GitHub-Delivery", "")

    if not event_type:
        raise HTTPException(status_code=400, detail="Missing X-GitHub-Event header")

    # Parse payload
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    # Determine repo from payload
    repo_full_name = payload.get("repository", {}).get("full_name", "")
    if not repo_full_name:
        raise HTTPException(status_code=400, detail="Missing repository in payload")

    # Find project by repo
    normalized = normalize_github_repo(repo_full_name)
    candidate_keys = [
        repo_full_name,
        normalized,
        f"https://github.com/{normalized}",
        f"https://github.com/{normalized}.git",
    ]
    project_result = None
    for key in candidate_keys:
        project_result = supabase.table("projects").select("*").eq("github_repo", key).execute()
        if project_result.data:
            break

    if not project_result.data:
        logger.info(f"Webhook for unregistered repo: {repo_full_name}")
        return {"status": "ignored", "reason": "repo not registered"}

    project = project_result.data[0]

    # Verify signature
    webhook_secret = project.get("github_webhook_secret", "")
    if webhook_secret and not _verify_signature(body, signature, webhook_secret):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    # Process event
    github_ref = ""
    github_sha = ""
    pr_number = None

    if event_type == "push":
        github_ref = payload.get("ref", "")
        github_sha = payload.get("after", "")

        # Check branch filter
        branch = github_ref.replace("refs/heads/", "")
        trigger_branches = project.get("trigger_branches", ["main", "master"])
        if not project.get("trigger_on_push", True):
            return {"status": "ignored", "reason": "push triggers disabled"}
        if branch not in trigger_branches:
            return {"status": "ignored", "reason": f"branch '{branch}' not in trigger list"}

    elif event_type == "pull_request":
        action = payload.get("action", "")
        if action not in ("opened", "synchronize", "reopened"):
            return {"status": "ignored", "reason": f"PR action '{action}' not tracked"}
        if not project.get("trigger_on_pr", True):
            return {"status": "ignored", "reason": "PR triggers disabled"}

        pr = payload.get("pull_request", {})
        pr_number = pr.get("number")
        github_sha = pr.get("head", {}).get("sha", "")
        github_ref = f"refs/pull/{pr_number}/head"

    elif event_type == "release":
        if not project.get("trigger_on_release", True):
            return {"status": "ignored", "reason": "release triggers disabled"}
        release = payload.get("release", {})
        github_ref = f"refs/tags/{release.get('tag_name', '')}"
        github_sha = release.get("target_commitish", "")

    elif event_type == "ping":
        return {"status": "pong", "zen": payload.get("zen", "")}

    else:
        return {"status": "ignored", "reason": f"event '{event_type}' not handled"}

    # Create CI run record
    ci_run_data = {
        "project_id": project["id"],
        "github_event": event_type,
        "github_ref": github_ref,
        "github_sha": github_sha,
        "github_pr_number": pr_number,
        "status": "queued",
    }
    run_result = supabase.table("ci_runs").insert(ci_run_data).execute()
    ci_run = run_result.data[0]

    logger.info(
        f"CI run created: {ci_run['id']} for {repo_full_name} "
        f"({event_type}, sha={github_sha[:8]})"
    )

    # Enqueue build pipeline (async — don't block webhook response)
    import asyncio
    asyncio.create_task(_start_pipeline(ci_run["id"], project, github_sha))

    return {
        "status": "queued",
        "ci_run_id": ci_run["id"],
        "event": event_type,
        "sha": github_sha[:8],
    }


async def _start_pipeline(ci_run_id: str, project: dict, github_sha: str):
    """Start the CI build pipeline in the background."""
    try:
        from backend.utils.ci_pipeline import CIPipeline
        from backend import services as svc
        pipeline = CIPipeline(notifier=svc.notifier)
        await pipeline.run(ci_run_id, project, github_sha)
    except Exception as e:
        logger.error(f"CI pipeline failed for run {ci_run_id}: {e}", exc_info=True)
        supabase.table("ci_runs").update({
            "status": "failed",
            "error_message": str(e)[:500],
        }).eq("id", ci_run_id).execute()


# ── CI Run Management Endpoints ──


@router.get("/api/projects/{project_id}/runs", response_model=List[CIRunResponse])
async def list_ci_runs(
    project_id: str,
    limit: int = 20,
    user: dict = Depends(get_current_user),
):
    """List CI runs for a project."""
    # Verify project ownership
    project = supabase.table("projects").select("id").eq(
        "id", project_id
    ).eq("user_id", user["sub"]).execute()
    if not project.data:
        raise HTTPException(status_code=404, detail="Project not found")

    result = supabase.table("ci_runs").select("*").eq(
        "project_id", project_id
    ).order("started_at", desc=True).limit(min(limit, 100)).execute()

    return [CIRunResponse(**{k: r.get(k) for k in CIRunResponse.model_fields}) for r in result.data]


@router.get("/api/projects/{project_id}/runs/{run_id}", response_model=CIRunResponse)
async def get_ci_run(
    project_id: str,
    run_id: str,
    user: dict = Depends(get_current_user),
):
    """Get details for a specific CI run."""
    project = supabase.table("projects").select("id").eq(
        "id", project_id
    ).eq("user_id", user["sub"]).execute()
    if not project.data:
        raise HTTPException(status_code=404, detail="Project not found")

    result = supabase.table("ci_runs").select("*").eq(
        "id", run_id
    ).eq("project_id", project_id).execute()
    if not result.data:
        raise HTTPException(status_code=404, detail="CI run not found")

    r = result.data[0]
    return CIRunResponse(**{k: r.get(k) for k in CIRunResponse.model_fields})


@router.post("/api/projects/{project_id}/trigger", response_model=CIRunResponse, status_code=202)
async def trigger_ci_run(
    project_id: str,
    request: TriggerRequest,
    user: dict = Depends(get_current_user),
):
    """Manually trigger a CI test run."""
    project_result = supabase.table("projects").select("*").eq(
        "id", project_id
    ).eq("user_id", user["sub"]).execute()
    if not project_result.data:
        raise HTTPException(status_code=404, detail="Project not found")

    project = project_result.data[0]

    # Apply per-run overrides (do not persist to project)
    if request.targets is not None:
        project = {**project, "targets": request.targets}
    if request.target_paths is not None:
        project = {**project, "target_paths": request.target_paths}
    if request.control_target_id is not None:
        project = {**project, "control_target_id": request.control_target_id}
    if request.enabled_persona_ids is not None:
        project = {**project, "enabled_persona_ids": request.enabled_persona_ids}

    # Create CI run
    ci_run_data = {
        "project_id": project_id,
        "github_event": "manual",
        "github_ref": f"refs/heads/{request.ref}",
        "github_sha": request.ref,
        "status": "queued",
    }
    run_result = supabase.table("ci_runs").insert(ci_run_data).execute()
    ci_run = run_result.data[0]

    # Start pipeline
    import asyncio
    asyncio.create_task(_start_pipeline(ci_run["id"], project, request.ref))

    r = ci_run
    return CIRunResponse(**{k: r.get(k) for k in CIRunResponse.model_fields})
