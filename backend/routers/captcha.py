from typing import Optional
from fastapi import APIRouter, HTTPException, Depends, status
from backend.utils.captcha.models import (
    SolveRequest, SolveResponse, ProviderStatus, CaptchaType
)
from backend.utils.captcha.solver import CaptchaSolver

router = APIRouter(prefix="/api/captcha", tags=["captcha"])

# Global instance (initialized in main.py lifespan)
_captcha_solver: CaptchaSolver = None


def get_captcha_solver() -> CaptchaSolver:
    """Dependency injection for CaptchaSolver."""
    if _captcha_solver is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CAPTCHA solver not initialized"
        )
    return _captcha_solver


def init_captcha_router(solver: CaptchaSolver):
    """Initialize captcha router with solver instance. Called from main.py lifespan."""
    global _captcha_solver
    _captcha_solver = solver


@router.post("/solve", response_model=SolveResponse)
async def solve_captcha(
    request: SolveRequest,
    solver: CaptchaSolver = Depends(get_captcha_solver),
):
    """
    Solve a CAPTCHA challenge.

    Tries providers in priority order based on CAPTCHA type.
    Returns solution with token or cookies, plus cost tracking.
    """
    response = await solver.solve(request)
    return response


@router.get("/providers", response_model=list)
async def get_providers(
    solver: CaptchaSolver = Depends(get_captcha_solver),
):
    """
    Get status of all registered CAPTCHA providers.

    Includes balance_usd for paid providers (CapSolver, 2Captcha)
    when available. Use this to monitor credit levels.
    """
    statuses = await solver.get_provider_statuses()
    return [s.model_dump() for s in statuses]


@router.get("/costs")
async def get_costs(
    hours: int = 24,
    solver: CaptchaSolver = Depends(get_captcha_solver),
):
    """Get CAPTCHA solving cost summary."""
    return solver.cost_tracker.get_summary(hours=hours)


@router.post("/detect")
async def detect_captcha(
    url: str,
    html: Optional[str] = None,
    solver: CaptchaSolver = Depends(get_captcha_solver),
):
    """Detect CAPTCHA type from URL or HTML content."""
    if html:
        challenge = await solver.detect_captcha_from_page(html, url)
        if challenge:
            return challenge.model_dump()
    return {"captcha_type": "unknown", "site_url": url}
