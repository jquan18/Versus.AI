"""
JWT Auth Middleware — FastAPI dependencies for GitHub OAuth authentication.

Provides:
- get_current_user: Decode JWT token from Authorization header or cookie
- get_current_project: Verify project ownership
"""
import logging
from typing import Optional
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from backend.config import get_settings

logger = logging.getLogger(__name__)

# Optional bearer token extractor (doesn't raise on missing)
_bearer = HTTPBearer(auto_error=False)


def _decode_jwt(token: str) -> dict:
    """Decode and verify a JWT token.

    Returns:
        Dict with user claims (user_id, github_username, etc.)

    Raises:
        HTTPException 401 on invalid/expired token.
    """
    settings = get_settings()
    if not settings.JWT_SECRET_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="JWT_SECRET_KEY not configured",
        )

    try:
        from jose import jwt, JWTError
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        if payload.get("exp") and datetime.fromtimestamp(payload["exp"], tz=timezone.utc) < datetime.now(tz=timezone.utc):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")
        return payload
    except ImportError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="python-jose not installed",
        )
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
        )


def create_jwt(user_id: str, github_username: str, github_id: int) -> str:
    """Create a JWT token for a user.

    Args:
        user_id: Supabase user UUID.
        github_username: GitHub username.
        github_id: GitHub numeric user ID.

    Returns:
        Encoded JWT string.
    """
    settings = get_settings()
    if not settings.JWT_SECRET_KEY:
        raise ValueError("JWT_SECRET_KEY not configured")

    from jose import jwt
    now = datetime.now(tz=timezone.utc)
    payload = {
        "sub": user_id,
        "github_username": github_username,
        "github_id": github_id,
        "iat": now,
        "exp": now + timedelta(hours=settings.JWT_EXPIRY_HOURS),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> dict:
    """FastAPI dependency: extract and validate current user from JWT.

    Checks:
    1. Authorization: Bearer <token> header
    2. versus_token cookie (for dashboard)

    Returns:
        Dict with user_id, github_username, github_id.

    Raises:
        HTTPException 401 if no valid token found.
    """
    token = None

    # Try bearer token first
    if credentials:
        token = credentials.credentials

    # Fallback to cookie
    if not token:
        token = request.cookies.get("versus_token")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )

    return _decode_jwt(token)


async def get_current_user_optional(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> Optional[dict]:
    """Like get_current_user but returns None instead of 401."""
    token = None
    if credentials:
        token = credentials.credentials
    if not token:
        token = request.cookies.get("versus_token")
    if not token:
        return None
    try:
        return _decode_jwt(token)
    except HTTPException:
        return None


async def get_current_project(project_id: str, user: dict = Depends(get_current_user)) -> dict:
    """FastAPI dependency: load project and verify ownership.

    Args:
        project_id: Project UUID.
        user: Current user from JWT.

    Returns:
        Project dict from Supabase.

    Raises:
        HTTPException 404 if project not found or not owned by user.
    """
    from backend.supabase_client import supabase

    result = supabase.table("projects").select("*").eq("id", project_id).eq("user_id", user["sub"]).execute()

    if not result.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    return result.data[0]
