from enum import Enum
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class CaptchaType(str, Enum):
    """Detected CAPTCHA types."""
    CLOUDFLARE_TURNSTILE = "cloudflare_turnstile"
    CLOUDFLARE_CHALLENGE = "cloudflare_challenge"
    RECAPTCHA_V2 = "recaptcha_v2"
    RECAPTCHA_V3 = "recaptcha_v3"
    HCAPTCHA = "hcaptcha"
    IMAGE_CAPTCHA = "image_captcha"
    SLIDER_PUZZLE = "slider_puzzle"
    CUSTOM = "custom"
    UNKNOWN = "unknown"


class CaptchaProviderName(str, Enum):
    """Available CAPTCHA solving providers."""
    BROWSERLESS_STEALTH = "browserless_stealth"
    FLARESOLVERR = "flaresolverr"
    CAPSOLVER = "capsolver"
    TWO_CAPTCHA = "2captcha"
    ANTI_CAPTCHA = "anti_captcha"
    AI_VISION = "ai_vision"
    SKYVERN = "skyvern"


class CaptchaChallenge(BaseModel):
    """Detected CAPTCHA challenge info."""
    captcha_type: CaptchaType
    site_url: str
    site_key: Optional[str] = None  # reCAPTCHA/hCaptcha site key
    page_html: Optional[str] = None  # Relevant HTML snippet
    screenshot_b64: Optional[str] = None  # Screenshot for AI solving
    iframe_src: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None  # Turnstile action/cdata, reCAPTCHA action, etc.
    detected_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")


class CaptchaSolution(BaseModel):
    """Solution from a CAPTCHA provider."""
    success: bool
    provider_used: CaptchaProviderName
    captcha_type: CaptchaType
    token: Optional[str] = None  # CAPTCHA token (reCAPTCHA, hCaptcha, Turnstile)
    cookies: Optional[List[Dict[str, Any]]] = None  # Session cookies (FlareSolverr)
    user_agent: Optional[str] = None  # User agent from solver
    solve_time_seconds: float = 0.0
    cost_usd: float = 0.0
    error: Optional[str] = None
    solved_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")


class SolveRequest(BaseModel):
    """API request to solve a CAPTCHA."""
    url: str = Field(..., description="URL with CAPTCHA")
    captcha_type: Optional[CaptchaType] = Field(None, description="Type if known, auto-detect if None")
    site_key: Optional[str] = Field(None, description="reCAPTCHA/hCaptcha site key")
    preferred_provider: Optional[CaptchaProviderName] = Field(None, description="Force specific provider")
    max_timeout_seconds: int = Field(300, description="Max time to wait for solve (generous for human fallback)")
    pre_solve: bool = Field(False, description="Is this a pre-solve before agent starts?")


class SolveResponse(BaseModel):
    """API response for CAPTCHA solve."""
    success: bool
    solution: Optional[CaptchaSolution] = None
    attempts: List[Dict[str, Any]] = Field(default_factory=list, description="Log of provider attempts")
    total_time_seconds: float = 0.0
    error: Optional[str] = None


class ProviderStatus(BaseModel):
    """Health/status of a CAPTCHA provider."""
    name: CaptchaProviderName
    enabled: bool
    healthy: bool
    avg_solve_time_seconds: float = 0.0
    success_rate: float = 0.0
    total_solves: int = 0
    total_cost_usd: float = 0.0
    balance_usd: Optional[float] = None  # Current account balance (paid providers only)
    supported_types: List[CaptchaType] = Field(default_factory=list)
