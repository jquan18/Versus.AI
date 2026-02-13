import asyncio
import time
import logging
from typing import List, Optional, Dict, Any
from .models import (
    CaptchaType, CaptchaChallenge, CaptchaSolution,
    SolveRequest, SolveResponse, ProviderStatus, CaptchaProviderName
)
from .base_provider import BaseCaptchaProvider
from .detector import CaptchaDetector
from .cost_tracker import CaptchaCostTracker

# Errors that indicate a transient failure worth retrying
TRANSIENT_ERROR_KEYWORDS = [
    "timeout", "timed out", "network", "connection",
    "temporary", "rate limit", "429", "503", "502",
    "CAPTCHA_LOADING", "ERROR_CAPTCHA_UNSOLVABLE",
]

# Errors that should NOT be retried (permanent failures)
NON_RETRYABLE_KEYWORDS = [
    "unsupported type", "invalid key", "insufficient balance",
    "wrong api key", "account suspended",
]


def _is_transient_error(error: str) -> bool:
    """Check if an error message indicates a transient/retryable failure."""
    if not error:
        return False
    error_lower = error.lower()
    # If it matches a non-retryable pattern, don't retry
    for keyword in NON_RETRYABLE_KEYWORDS:
        if keyword in error_lower:
            return False
    # If it matches a transient pattern, retry
    for keyword in TRANSIENT_ERROR_KEYWORDS:
        if keyword in error_lower:
            return True
    # Default: don't retry unknown errors
    return False


class CaptchaSolver:
    """
    Main CAPTCHA solving service with multi-strategy fallback.

    3-Layer Defense:
    Layer 1: CapSolver Browser Extension (auto-solves in-browser)
    Layer 2: CapSolver API + Token Injection (with retry logic)
    Layer 3: 2Captcha API (human-powered fallback)

    Each provider gets up to max_retries_per_provider attempts with
    exponential backoff before falling through to the next provider.
    """

    def __init__(self, max_retries_per_provider: int = 2):
        self.logger = logging.getLogger(__name__)
        self.detector = CaptchaDetector()
        self.cost_tracker = CaptchaCostTracker()
        self._providers: Dict[CaptchaProviderName, BaseCaptchaProvider] = {}
        self._max_retries = max_retries_per_provider

        # Provider priority order per CAPTCHA type
        # CapSolver is FIRST for Turnstile because token injection works in-browser
        # (unlike cookie transfer which fails due to fingerprint mismatch)
        self._priority: Dict[CaptchaType, List[CaptchaProviderName]] = {
            CaptchaType.CLOUDFLARE_TURNSTILE: [
                CaptchaProviderName.CAPSOLVER,  # Token injection (works in-browser!)
                CaptchaProviderName.TWO_CAPTCHA,
                CaptchaProviderName.SKYVERN,
                CaptchaProviderName.BROWSERLESS_STEALTH,
                CaptchaProviderName.FLARESOLVERR,
            ],
            CaptchaType.CLOUDFLARE_CHALLENGE: [
                CaptchaProviderName.CAPSOLVER,  # Most CF challenges are Turnstile under the hood (1-5s)
                CaptchaProviderName.TWO_CAPTCHA,  # Human-powered fallback
                CaptchaProviderName.FLARESOLVERR,  # Slow but handles raw interstitials
                CaptchaProviderName.BROWSERLESS_STEALTH,
                CaptchaProviderName.SKYVERN,
            ],
            CaptchaType.RECAPTCHA_V3: [
                CaptchaProviderName.CAPSOLVER,
                CaptchaProviderName.TWO_CAPTCHA,
                CaptchaProviderName.SKYVERN,
                CaptchaProviderName.BROWSERLESS_STEALTH,
            ],
            CaptchaType.RECAPTCHA_V2: [
                CaptchaProviderName.CAPSOLVER,
                CaptchaProviderName.TWO_CAPTCHA,
                CaptchaProviderName.SKYVERN,
                CaptchaProviderName.AI_VISION,
            ],
            CaptchaType.HCAPTCHA: [
                CaptchaProviderName.CAPSOLVER,
                CaptchaProviderName.TWO_CAPTCHA,
                CaptchaProviderName.SKYVERN,
            ],
            CaptchaType.IMAGE_CAPTCHA: [
                CaptchaProviderName.CAPSOLVER,
                CaptchaProviderName.TWO_CAPTCHA,
                CaptchaProviderName.AI_VISION,
            ],
            CaptchaType.SLIDER_PUZZLE: [
                CaptchaProviderName.CAPSOLVER,
            ],
        }

    def register_provider(self, provider: BaseCaptchaProvider) -> None:
        """Register a CAPTCHA solving provider."""
        self._providers[provider.name] = provider
        self.logger.info(f"Registered CAPTCHA provider: {provider.name.value}")

    async def solve(self, request: SolveRequest) -> SolveResponse:
        """
        Solve a CAPTCHA using the provider chain.

        Tries providers in priority order for the detected CAPTCHA type.
        Each provider gets up to max_retries_per_provider attempts with
        exponential backoff on transient errors before falling through.
        """
        start_time = time.time()
        attempts = []

        # Build challenge from request
        challenge = CaptchaChallenge(
            captcha_type=request.captcha_type or CaptchaType.UNKNOWN,
            site_url=request.url,
            site_key=request.site_key,
        )

        # Pre-solve mode: 0 retries per provider (try once, move on quickly)
        pre_solve_retries = 0 if request.pre_solve else None

        # If specific provider requested, use it directly (with retries)
        if request.preferred_provider:
            provider = self._providers.get(request.preferred_provider)
            if provider:
                solution = await self._solve_with_retries(
                    provider, challenge, request.max_timeout_seconds, attempts, start_time,
                    max_retries=pre_solve_retries,
                )
                if solution.success:
                    self.cost_tracker.record(solution)
                return SolveResponse(
                    success=solution.success,
                    solution=solution if solution.success else None,
                    attempts=attempts,
                    total_time_seconds=time.time() - start_time,
                    error=solution.error if not solution.success else None,
                )

        # Get provider priority for this CAPTCHA type
        captcha_type = challenge.captcha_type
        priority = self._priority.get(captcha_type, list(self._providers.keys()))

        # Try providers in order with per-provider retries
        for provider_name in priority:
            provider = self._providers.get(provider_name)
            if not provider or not provider.supports(captcha_type):
                continue

            self.logger.info(
                f"Trying {provider_name.value} for {captcha_type.value} on {request.url}"
            )

            remaining_timeout = request.max_timeout_seconds - (time.time() - start_time)
            if remaining_timeout <= 10:
                break  # Not enough time for another attempt

            solution = await self._solve_with_retries(
                provider, challenge, int(remaining_timeout), attempts, start_time,
                max_retries=pre_solve_retries,
            )

            if solution.success:
                self.cost_tracker.record(solution)
                self.logger.info(
                    f"CAPTCHA solved by {provider_name.value} in {solution.solve_time_seconds:.1f}s "
                    f"(cost: ${solution.cost_usd:.4f})"
                )
                return SolveResponse(
                    success=True,
                    solution=solution,
                    attempts=attempts,
                    total_time_seconds=time.time() - start_time,
                )

            self.logger.warning(
                f"{provider_name.value} failed after retries: {solution.error}. Trying next provider..."
            )

        # All providers failed
        return SolveResponse(
            success=False,
            attempts=attempts,
            total_time_seconds=time.time() - start_time,
            error="All CAPTCHA providers failed",
        )

    async def _solve_with_retries(
        self,
        provider: BaseCaptchaProvider,
        challenge: CaptchaChallenge,
        timeout: int,
        attempts: list,
        overall_start: float,
        max_retries: int = None,
    ) -> CaptchaSolution:
        """
        Try solving with a single provider, retrying on transient errors.

        Uses exponential backoff: 2s, 4s between retries.
        Only retries on transient errors (timeout, network). Does not retry
        on permanent failures (unsupported type, invalid key).

        Args:
            max_retries: Override per-provider retry count (default: self._max_retries)
        """
        last_solution = None
        backoff_base = 2  # seconds
        retries = max_retries if max_retries is not None else self._max_retries

        for attempt_num in range(1 + retries):
            remaining = timeout - (time.time() - overall_start)
            if remaining <= 10:
                break

            solution = await provider.solve(challenge, int(remaining))
            attempts.append({
                "provider": provider.name.value,
                "attempt": attempt_num + 1,
                "success": solution.success,
                "time": solution.solve_time_seconds,
                "cost": solution.cost_usd,
                "error": solution.error,
            })
            last_solution = solution

            if solution.success:
                return solution

            # Check if we should retry this error
            if attempt_num < retries and _is_transient_error(solution.error):
                backoff = backoff_base * (2 ** attempt_num)  # 2s, 4s
                self.logger.info(
                    f"Retrying {provider.name.value} in {backoff}s "
                    f"(attempt {attempt_num + 2}/{1 + retries}, "
                    f"error: {solution.error})"
                )
                await asyncio.sleep(backoff)
            else:
                # Non-transient error or max retries reached
                break

        return last_solution

    async def pre_solve(self, url: str, captcha_type: CaptchaType = None) -> SolveResponse:
        """
        Pre-solve a URL before agent starts.

        Uses aggressive timeouts (30s) and no retries — pre-solve should be
        fast or not at all. The agent's runtime CAPTCHA handler will catch
        anything missed.
        """
        requested_type = captcha_type or CaptchaType.CLOUDFLARE_CHALLENGE

        # URL-only pre-solve has no site key. For Cloudflare/Turnstile this
        # usually causes provider-side validation errors (e.g. websiteKey required).
        # Skip early and let runtime page-aware solving handle it.
        if requested_type in {CaptchaType.CLOUDFLARE_CHALLENGE, CaptchaType.CLOUDFLARE_TURNSTILE}:
            return SolveResponse(
                success=False,
                attempts=[],
                total_time_seconds=0.0,
                error=(
                    "Skipped pre-solve: Cloudflare site key is unavailable before page load; "
                    "runtime solver will handle it"
                ),
            )

        return await self.solve(SolveRequest(
            url=url,
            captcha_type=requested_type,
            pre_solve=True,
            max_timeout_seconds=30,  # Fast timeout — agent starts immediately anyway
        ))

    async def get_provider_statuses(self) -> List[ProviderStatus]:
        """Get health and stats for all registered providers."""
        statuses = []
        for name, provider in self._providers.items():
            healthy = await provider.check_health()

            # Get balance for providers that support it
            balance = None
            if hasattr(provider, 'get_balance'):
                try:
                    balance = await provider.get_balance()
                except Exception:
                    pass

            statuses.append(ProviderStatus(
                name=name,
                enabled=True,
                healthy=healthy,
                avg_solve_time_seconds=provider.avg_solve_time,
                success_rate=provider.success_rate,
                total_solves=provider._total_solves,
                total_cost_usd=provider._total_cost_usd,
                balance_usd=balance,
                supported_types=[t for t in CaptchaType if provider.supports(t)],
            ))
        return statuses

    async def detect_captcha_from_page(self, html: str, url: str) -> Optional[CaptchaChallenge]:
        """Detect CAPTCHA from page content (used during agent execution)."""
        return self.detector.detect_from_html(html, url)
