"""
Google Auth router - Pre-login endpoints for CAPTCHA bypass.

Follows the same pattern as captcha.py (global instance + init function).
"""
from typing import Optional
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from backend.utils.google_auth import GoogleAuthManager

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Global instance (initialized in main.py lifespan)
_auth_manager: Optional[GoogleAuthManager] = None


def init_auth_router(auth_manager: GoogleAuthManager):
    """Initialize auth router with manager instance. Called from main.py lifespan."""
    global _auth_manager
    _auth_manager = auth_manager


def _get_auth_manager() -> GoogleAuthManager:
    if _auth_manager is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Auth not initialized (GOOGLE_AUTH_ENABLED=false?)",
        )
    return _auth_manager


class GoogleAuthRequest(BaseModel):
    url: str = "https://my.exness.com/accounts/sign-up"


class GoogleAuthResponse(BaseModel):
    success: bool
    cookies_count: int = 0
    error: Optional[str] = None


class AuthStatusResponse(BaseModel):
    authenticated: bool
    cookies_count: int = 0
    age_hours: Optional[float] = None


@router.post("/google", response_model=GoogleAuthResponse)
async def start_google_auth(request: GoogleAuthRequest):
    """Launch auth browser for Google sign-in.

    Opens Chrome with a persistent profile so the user can sign in.
    Long-polls up to 180s waiting for auth completion.
    Extracts and saves all cookies on success.
    """
    mgr = _get_auth_manager()

    try:
        # Launch browser and navigate
        await mgr.start_auth(request.url)

        # Wait for user to complete auth (long-poll)
        completed = await mgr.wait_for_completion(timeout=180)

        if completed:
            # Extract and save cookies
            cookies = await mgr.extract_cookies()
            mgr.save_cookies(cookies)
            await mgr.close()
            return GoogleAuthResponse(success=True, cookies_count=len(cookies))
        else:
            # Timed out — still extract what we have
            cookies = await mgr.extract_cookies()
            if cookies:
                mgr.save_cookies(cookies)
            await mgr.close()
            return GoogleAuthResponse(
                success=len(cookies) > 0,
                cookies_count=len(cookies),
                error="Auth timed out after 180s" if not cookies else None,
            )
    except Exception as e:
        await mgr.close()
        return GoogleAuthResponse(success=False, error=str(e))


@router.post("/google/complete", response_model=GoogleAuthResponse)
async def complete_google_auth():
    """Manual 'I'm done' trigger for when auto-detect doesn't fire.

    Call this after you've signed in and see the target page.
    Extracts cookies and saves them immediately.
    """
    mgr = _get_auth_manager()

    # Signal completion
    mgr.mark_complete()

    # Give the wait loop a moment to pick up the signal, then extract
    try:
        cookies = await mgr.extract_cookies()
        if cookies:
            mgr.save_cookies(cookies)
        await mgr.close()
        return GoogleAuthResponse(success=len(cookies) > 0, cookies_count=len(cookies))
    except Exception as e:
        await mgr.close()
        return GoogleAuthResponse(success=False, error=str(e))


@router.get("/status", response_model=AuthStatusResponse)
async def get_auth_status():
    """Check if valid auth cookies exist."""
    status_data = GoogleAuthManager.get_status()
    return AuthStatusResponse(**status_data)
