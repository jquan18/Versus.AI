"""
GitHub OAuth Router — User authentication via GitHub OAuth flow.

Endpoints:
- GET  /api/auth/github          → Redirect to GitHub OAuth authorize
- GET  /api/auth/github/callback → Exchange code for token, create/update user, return JWT
- GET  /api/auth/me              → Return current user from JWT
"""
import logging
import secrets
from typing import Optional

import httpx
from fastapi import APIRouter, HTTPException, status, Depends, Response, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from backend.config import get_settings
from backend.supabase_client import supabase
from backend.utils.auth_middleware import create_jwt, get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth-github"])

# In-memory CSRF state store (adequate for single-instance; use Redis for multi-instance)
_oauth_states: dict[str, bool] = {}


class UserResponse(BaseModel):
    id: str
    github_username: str
    github_avatar_url: Optional[str] = None
    email: Optional[str] = None


@router.get("/github")
async def github_oauth_start(request: Request):
    """Redirect user to GitHub OAuth authorization page."""
    settings = get_settings()
    if not settings.GITHUB_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GITHUB_CLIENT_ID not configured",
        )

    state = secrets.token_urlsafe(32)
    _oauth_states[state] = True

    # Cap state store size to prevent memory leak
    if len(_oauth_states) > 1000:
        oldest_keys = list(_oauth_states.keys())[:500]
        for k in oldest_keys:
            _oauth_states.pop(k, None)

    # Build callback URL — prefer BACKEND_PUBLIC_URL for ngrok/production,
    # fall back to request-derived URL for local dev
    if settings.BACKEND_PUBLIC_URL:
        callback_url = f"{settings.BACKEND_PUBLIC_URL}/api/auth/github/callback"
    else:
        callback_url = str(request.url_for("github_oauth_callback"))

    github_url = (
        f"https://github.com/login/oauth/authorize"
        f"?client_id={settings.GITHUB_CLIENT_ID}"
        f"&redirect_uri={callback_url}"
        f"&scope=repo,read:user,user:email"
        f"&state={state}"
    )
    return RedirectResponse(url=github_url)


@router.get("/github/callback")
async def github_oauth_callback(code: str, state: str, response: Response):
    """Handle GitHub OAuth callback — exchange code for token, create/update user."""
    settings = get_settings()

    # Verify CSRF state
    if state not in _oauth_states:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OAuth state")
    _oauth_states.pop(state, None)

    if not settings.GITHUB_CLIENT_ID or not settings.GITHUB_CLIENT_SECRET:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub OAuth not configured",
        )

    # Exchange code for access token
    async with httpx.AsyncClient() as client:
        token_resp = await client.post(
            "https://github.com/login/oauth/access_token",
            json={
                "client_id": settings.GITHUB_CLIENT_ID,
                "client_secret": settings.GITHUB_CLIENT_SECRET,
                "code": code,
            },
            headers={"Accept": "application/json"},
            timeout=15,
        )
        token_data = token_resp.json()

    access_token = token_data.get("access_token")
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"GitHub OAuth failed: {token_data.get('error_description', 'no access token')}",
        )

    # Fetch user profile from GitHub
    async with httpx.AsyncClient() as client:
        user_resp = await client.get(
            "https://api.github.com/user",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github.v3+json",
            },
            timeout=10,
        )
        github_user = user_resp.json()

        # Fetch primary email
        email = github_user.get("email")
        if not email:
            try:
                emails_resp = await client.get(
                    "https://api.github.com/user/emails",
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Accept": "application/vnd.github.v3+json",
                    },
                    timeout=10,
                )
                emails = emails_resp.json()
                primary = next((e for e in emails if e.get("primary")), None)
                if primary:
                    email = primary["email"]
            except Exception:
                pass

    github_id = github_user["id"]
    github_username = github_user["login"]
    avatar_url = github_user.get("avatar_url", "")

    # Upsert user in Supabase
    existing = supabase.table("users").select("id").eq("github_id", github_id).execute()

    if existing.data:
        user_id = existing.data[0]["id"]
        supabase.table("users").update({
            "github_username": github_username,
            "github_avatar_url": avatar_url,
            "github_access_token": access_token,
            "email": email,
        }).eq("id", user_id).execute()
    else:
        result = supabase.table("users").insert({
            "github_id": github_id,
            "github_username": github_username,
            "github_avatar_url": avatar_url,
            "github_access_token": access_token,
            "email": email,
        }).execute()
        user_id = result.data[0]["id"]

    # Create JWT
    jwt_token = create_jwt(
        user_id=user_id,
        github_username=github_username,
        github_id=github_id,
    )

    # Redirect to frontend with token as query param.
    # Cookie can't be set here because the response comes from ngrok domain,
    # but the frontend runs on localhost — different domain = cookie won't stick.
    # Frontend will read the token from URL and store it as a cookie on localhost.
    frontend_url = settings.FRONTEND_URL or "http://localhost:3000"
    redirect_url = f"{frontend_url}/auth/github?token={jwt_token}"
    return RedirectResponse(url=redirect_url, status_code=302)


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(user: dict = Depends(get_current_user)):
    """Return current authenticated user info."""
    result = supabase.table("users").select(
        "id, github_username, github_avatar_url, email"
    ).eq("id", user["sub"]).execute()

    if not result.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    return UserResponse(**result.data[0])


@router.post("/logout")
async def logout(response: Response):
    """Clear auth cookie."""
    response.delete_cookie("versus_token")
    return {"message": "Logged out"}
