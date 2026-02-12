import abc
import logging
from typing import Optional
from .models import CaptchaChallenge, CaptchaSolution, CaptchaType, CaptchaProviderName


class BaseCaptchaProvider(abc.ABC):
    """Abstract base class for CAPTCHA solving providers."""

    def __init__(self, name: CaptchaProviderName):
        self.name = name
        self.logger = logging.getLogger(f"{__name__}.{name.value}")
        self._total_solves = 0
        self._successful_solves = 0
        self._total_cost_usd = 0.0
        self._total_solve_time = 0.0

    @abc.abstractmethod
    async def solve(self, challenge: CaptchaChallenge, timeout: int = 120) -> CaptchaSolution:
        """Attempt to solve a CAPTCHA challenge."""
        ...

    @abc.abstractmethod
    async def check_health(self) -> bool:
        """Check if this provider is healthy and available."""
        ...

    @abc.abstractmethod
    def supports(self, captcha_type: CaptchaType) -> bool:
        """Check if this provider supports the given CAPTCHA type."""
        ...

    @property
    def success_rate(self) -> float:
        if self._total_solves == 0:
            return 0.0
        return self._successful_solves / self._total_solves

    @property
    def avg_solve_time(self) -> float:
        if self._successful_solves == 0:
            return 0.0
        return self._total_solve_time / self._successful_solves

    def record_attempt(self, solution: CaptchaSolution) -> None:
        """Record metrics from an attempt."""
        self._total_solves += 1
        if solution.success:
            self._successful_solves += 1
            self._total_solve_time += solution.solve_time_seconds
        self._total_cost_usd += solution.cost_usd
