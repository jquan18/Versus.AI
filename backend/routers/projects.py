"""
Projects Router — CRUD for GitHub-connected projects.

Each project links to a GitHub repository and stores test configuration.
When a project is created, a webhook is installed on the GitHub repo.
"""
import logging
import secrets
from typing import Optional, List

import httpx
from fastapi import APIRouter, HTTPException, status, Depends
from pydantic import BaseModel, Field, field_validator

from backend.supabase_client import supabase
from backend.utils.auth_middleware import get_current_user
from backend.utils.github_repo import normalize_github_repo

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/projects", tags=["projects"])


# ── Request/Response Models ──


class CreateProjectRequest(BaseModel):
    name: Optional[str] = None
    github_repo: str = Field(..., description="Repository in owner/repo format")
    target_path: str = Field("/", description="URL path to test (e.g., /signup)")
    target_paths: Optional[List[str]] = Field(None, description="Multiple paths to test (e.g., ['/signin', '/signup'])")
    targets: Optional[List[dict]] = None
    control_target_id: Optional[str] = None
    build_command: Optional[str] = None
    start_command: Optional[str] = None
    enabled_persona_ids: Optional[List[str]] = None
    trigger_on_push: bool = True
    trigger_on_pr: bool = True
    trigger_on_release: bool = True
    trigger_branches: List[str] = Field(default_factory=lambda: ["main", "master"])

    @field_validator("github_repo")
    @classmethod
    def _normalize_repo(cls, v: str) -> str:
        normalized = normalize_github_repo(v)
        if not normalized or "/" not in normalized:
            raise ValueError("github_repo must be a GitHub repository like 'owner/repo' or a GitHub URL")
        return normalized


class UpdateProjectRequest(BaseModel):
    name: Optional[str] = None
    target_path: Optional[str] = None
    target_paths: Optional[List[str]] = None
    targets: Optional[List[dict]] = None
    control_target_id: Optional[str] = None
    build_command: Optional[str] = None
    start_command: Optional[str] = None
    enabled_persona_ids: Optional[List[str]] = None
    trigger_on_push: Optional[bool] = None
    trigger_on_pr: Optional[bool] = None
    trigger_on_release: Optional[bool] = None
    trigger_branches: Optional[List[str]] = None


class ProjectResponse(BaseModel):
    id: str
    name: str
    github_repo: str
    target_path: str
    target_paths: Optional[List[str]] = None
    targets: Optional[List[dict]] = None
    control_target_id: Optional[str] = None
    build_command: Optional[str] = None
    start_command: Optional[str] = None
    enabled_persona_ids: Optional[List[str]] = None
    trigger_on_push: bool = True
    trigger_on_pr: bool = True
    trigger_on_release: bool = True
    trigger_branches: Optional[List[str]] = None
    created_at: Optional[str] = None


# ── Helpers ──


async def _get_github_token(user_id: str) -> str:
    """Retrieve user's GitHub access token from Supabase."""
    result = supabase.table("users").select("github_access_token").eq("id", user_id).execute()
    if not result.data or not result.data[0].get("github_access_token"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="GitHub access token not found. Please re-authenticate.",
        )
    return result.data[0]["github_access_token"]


async def _install_webhook(github_repo: str, github_token: str, webhook_secret: str, webhook_url: str) -> Optional[int]:
    """Install a webhook on the GitHub repository.

    Returns:
        GitHub webhook ID if successful, None on failure.
    """
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"https://api.github.com/repos/{github_repo}/hooks",
                json={
                    "name": "web",
                    "active": True,
                    "events": ["push", "pull_request", "release"],
                    "config": {
                        "url": webhook_url,
                        "content_type": "json",
                        "secret": webhook_secret,
                        "insecure_ssl": "0",
                    },
                },
                headers={
                    "Authorization": f"Bearer {github_token}",
                    "Accept": "application/vnd.github.v3+json",
                },
                timeout=15,
            )
            if resp.status_code == 201:
                hook = resp.json()
                logger.info(f"Webhook installed on {github_repo}: ID={hook['id']}")
                return hook["id"]
            else:
                logger.warning(f"Webhook install failed ({resp.status_code}): {resp.text[:200]}")
                return None
    except Exception as e:
        logger.error(f"Webhook install error: {e}")
        return None


async def _remove_webhook(github_repo: str, github_token: str, webhook_id: int) -> bool:
    """Remove a webhook from the GitHub repository."""
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.delete(
                f"https://api.github.com/repos/{github_repo}/hooks/{webhook_id}",
                headers={
                    "Authorization": f"Bearer {github_token}",
                    "Accept": "application/vnd.github.v3+json",
                },
                timeout=10,
            )
            return resp.status_code == 204
    except Exception:
        return False


# ── Endpoints ──


@router.post("", response_model=ProjectResponse, status_code=201)
async def create_project(
    request: CreateProjectRequest,
    user: dict = Depends(get_current_user),
):
    """Create a new project and install GitHub webhook."""
    user_id = user["sub"]
    
    # Try to get GitHub token, but proceed without it if unavailable (e.g., for public repos or quick demo projects)
    github_token = None
    try:
        github_token = await _get_github_token(user_id)
    except HTTPException:
        logger.warning(f"No GitHub token for user {user_id}, webhook installation will be skipped")

    # Generate webhook secret
    webhook_secret = secrets.token_hex(32)

    # Determine project name
    name = request.name or request.github_repo.split("/")[-1]

    # Insert project
    project_data = {
        "user_id": user_id,
        "name": name,
        "github_repo": request.github_repo,
        "github_webhook_secret": webhook_secret,
        "target_path": request.target_path,
        "target_paths": request.target_paths,
        "targets": request.targets,
        "control_target_id": request.control_target_id,
        "build_command": request.build_command,
        "start_command": request.start_command,
        "enabled_persona_ids": request.enabled_persona_ids,
        "trigger_on_push": request.trigger_on_push,
        "trigger_on_pr": request.trigger_on_pr,
        "trigger_on_release": request.trigger_on_release,
        "trigger_branches": request.trigger_branches,
    }

    result = supabase.table("projects").insert(project_data).execute()
    if not result.data:
        raise HTTPException(status_code=500, detail="Failed to create project")

    project = result.data[0]

    # Install webhook (best-effort — project still created if this fails)
    # Only attempt if we have a GitHub token
    if github_token:
        # TODO: webhook_url should be configurable (use ngrok for dev, production URL for prod)
        webhook_url = f"https://your-domain.com/api/webhooks/github"
        hook_id = await _install_webhook(
            request.github_repo, github_token, webhook_secret, webhook_url
        )
        if hook_id:
            supabase.table("projects").update(
                {"github_webhook_id": hook_id}
            ).eq("id", project["id"]).execute()

    return ProjectResponse(**{k: project.get(k) for k in ProjectResponse.model_fields})


@router.get("", response_model=List[ProjectResponse])
async def list_projects(user: dict = Depends(get_current_user)):
    """List all projects for the current user."""
    result = supabase.table("projects").select("*").eq(
        "user_id", user["sub"]
    ).order("created_at", desc=True).execute()

    return [
        ProjectResponse(**{k: p.get(k) for k in ProjectResponse.model_fields})
        for p in result.data
    ]


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(project_id: str, user: dict = Depends(get_current_user)):
    """Get a specific project."""
    result = supabase.table("projects").select("*").eq(
        "id", project_id
    ).eq("user_id", user["sub"]).execute()

    if not result.data:
        raise HTTPException(status_code=404, detail="Project not found")

    p = result.data[0]
    return ProjectResponse(**{k: p.get(k) for k in ProjectResponse.model_fields})


@router.get("/{project_id}/branches")
async def list_project_branches(project_id: str, user: dict = Depends(get_current_user)):
    """List GitHub branches for a project."""
    result = supabase.table("projects").select("id, github_repo, user_id").eq(
        "id", project_id
    ).eq("user_id", user["sub"]).execute()

    if not result.data:
        raise HTTPException(status_code=404, detail="Project not found")

    project = result.data[0]
    github_token = await _get_github_token(project["user_id"])

    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"https://api.github.com/repos/{project['github_repo']}/branches",
                headers={
                    "Authorization": f"Bearer {github_token}",
                    "Accept": "application/vnd.github.v3+json",
                },
                timeout=15,
            )
            if resp.status_code != 200:
                raise HTTPException(status_code=resp.status_code, detail="Failed to fetch branches")
            branches = [
                {"name": b.get("name"), "sha": b.get("commit", {}).get("sha")}
                for b in resp.json()
            ]
            return {"project_id": project_id, "branches": branches}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Branch list error: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch branches")


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: str,
    request: UpdateProjectRequest,
    user: dict = Depends(get_current_user),
):
    """Update project configuration."""
    # Verify ownership
    existing = supabase.table("projects").select("id").eq(
        "id", project_id
    ).eq("user_id", user["sub"]).execute()
    if not existing.data:
        raise HTTPException(status_code=404, detail="Project not found")

    # Build update dict (only non-None fields)
    update_data = {k: v for k, v in request.model_dump().items() if v is not None}
    if not update_data:
        raise HTTPException(status_code=400, detail="No fields to update")

    result = supabase.table("projects").update(update_data).eq("id", project_id).execute()
    p = result.data[0]
    return ProjectResponse(**{k: p.get(k) for k in ProjectResponse.model_fields})


@router.delete("/{project_id}", status_code=204)
async def delete_project(project_id: str, user: dict = Depends(get_current_user)):
    """Delete a project and remove its GitHub webhook."""
    result = supabase.table("projects").select("*").eq(
        "id", project_id
    ).eq("user_id", user["sub"]).execute()

    if not result.data:
        raise HTTPException(status_code=404, detail="Project not found")

    project = result.data[0]

    # Remove webhook from GitHub (best-effort)
    if project.get("github_webhook_id"):
        github_token = await _get_github_token(user["sub"])
        await _remove_webhook(
            project["github_repo"], github_token, project["github_webhook_id"]
        )

    # Delete project (cascades to ci_runs)
    supabase.table("projects").delete().eq("id", project_id).execute()
