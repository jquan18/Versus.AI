"""
Network Monitor — CDP-based HTTP request/response interception.

Attaches to the browser's CDP session and captures:
- HTTP 4xx/5xx errors with response bodies
- Failed network requests (net::ERR_* errors, CORS, DNS failures)
- Slow requests (>3s response time)

Each captured error is classified into a team (Backend, Frontend, Infrastructure)
and converted into a structured issue for the agent's issue pipeline.
"""
import logging
import time
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

# Team routing rules for network errors
TEAM_ROUTING = {
    "5xx": "Backend",
    "4xx_api": "Backend",
    "4xx_asset": "Frontend",
    "cors": "Infrastructure",
    "dns": "Infrastructure",
    "connection": "Infrastructure",
    "ssl": "Infrastructure",
    "timeout": "Backend",
}

# Error text patterns for classification
CORS_PATTERNS = ["cors", "cross-origin", "access-control"]
DNS_PATTERNS = ["dns", "name not resolved", "err_name_not_resolved"]
CONNECTION_PATTERNS = ["connection refused", "err_connection_refused", "err_connection_reset"]
SSL_PATTERNS = ["ssl", "certificate", "err_cert"]
TIMEOUT_PATTERNS = ["err_timed_out", "err_connection_timed_out"]


class NetworkError:
    """A captured network error with classification metadata."""

    __slots__ = (
        "url", "method", "status", "error_text", "error_body",
        "duration_ms", "error_type", "team", "timestamp",
    )

    def __init__(
        self,
        url: str,
        method: str = "GET",
        status: int = 0,
        error_text: str = "",
        error_body: str = "",
        duration_ms: float = 0,
        error_type: str = "unknown",
        team: str = "Backend",
        timestamp: float = 0,
    ):
        self.url = url
        self.method = method
        self.status = status
        self.error_text = error_text
        self.error_body = error_body
        self.duration_ms = duration_ms
        self.error_type = error_type
        self.team = team
        self.timestamp = timestamp or time.time()

    def to_issue_text(self) -> str:
        """Convert to human-readable issue description."""
        if self.status >= 500:
            return f"HTTP {self.status} on {self.method} {self._short_url()} — Server error ({self.team} issue)"
        elif self.status >= 400:
            return f"HTTP {self.status} on {self.method} {self._short_url()} — Client error ({self.team} issue)"
        elif self.error_text:
            return f"Network failure: {self.error_text} on {self._short_url()} — {self.team} issue"
        else:
            return f"Network error on {self._short_url()} — {self.team} issue"

    def to_dict(self) -> dict:
        return {
            "url": self.url,
            "method": self.method,
            "status": self.status,
            "error_text": self.error_text,
            "error_body": self.error_body[:500] if self.error_body else "",
            "duration_ms": round(self.duration_ms, 1),
            "error_type": self.error_type,
            "team": self.team,
            "timestamp": self.timestamp,
        }

    def _short_url(self) -> str:
        """Truncate URL for display."""
        if len(self.url) > 80:
            return self.url[:77] + "..."
        return self.url


class NetworkMonitor:
    """CDP-based network request/response monitor.

    Usage:
        monitor = NetworkMonitor()
        await monitor.attach(page)  # page = browser-use Page object
        # ... agent navigates ...
        errors = monitor.get_errors()
        issues = monitor.get_issues()
        await monitor.detach()
    """

    def __init__(self, slow_threshold_ms: float = 3000):
        """Initialize network monitor.

        Args:
            slow_threshold_ms: Requests slower than this are flagged (default 3s).
        """
        self._errors: List[NetworkError] = []
        self._request_timings: Dict[str, float] = {}  # requestId -> start time
        self._request_methods: Dict[str, str] = {}  # requestId -> HTTP method
        self._request_urls: Dict[str, str] = {}  # requestId -> URL
        self._slow_threshold_ms = slow_threshold_ms
        self._attached = False
        self._cdp_client = None
        self._session_id = None
        self._seen_urls: set = set()  # Dedup within a single monitor session

    async def attach(self, page) -> bool:
        """Attach to a browser-use Page's CDP session.

        Args:
            page: browser-use Page object (CDP-based, NOT Playwright).

        Returns:
            True if attached successfully.
        """
        try:
            self._session_id = await page.session_id
            self._cdp_client = page._client

            await self._cdp_client.send_raw(
                "Network.enable",
                {"maxResourceBufferSize": 10_000_000},
                session_id=self._session_id,
            )

            self._cdp_client.register.Network.requestWillBeSent(self._on_request)
            self._cdp_client.register.Network.responseReceived(self._on_response)
            self._cdp_client.register.Network.loadingFailed(self._on_loading_failed)

            self._attached = True
            logger.info("NetworkMonitor attached to CDP session")
            return True

        except Exception as e:
            logger.warning(f"NetworkMonitor attach failed: {e}")
            return False

    async def detach(self) -> None:
        """Detach from CDP session and clean up."""
        if not self._attached:
            return
        try:
            # CDP event listeners are cleaned up when the session closes;
            # we just mark ourselves as detached.
            self._attached = False
            logger.debug("NetworkMonitor detached")
        except Exception as e:
            logger.debug(f"NetworkMonitor detach error (non-fatal): {e}")

    def _on_request(self, params: dict, session_id: Optional[str] = None) -> None:
        """Handle Network.requestWillBeSent — track request start time."""
        request_id = params.get("requestId", "")
        request = params.get("request", {})
        self._request_timings[request_id] = time.time()
        self._request_methods[request_id] = request.get("method", "GET")
        self._request_urls[request_id] = request.get("url", "")

        # Cap tracking dict size to prevent memory growth
        if len(self._request_timings) > 500:
            oldest_keys = list(self._request_timings.keys())[:250]
            for k in oldest_keys:
                self._request_timings.pop(k, None)
                self._request_methods.pop(k, None)
                self._request_urls.pop(k, None)

    def _on_response(self, params: dict, session_id: Optional[str] = None) -> None:
        """Handle Network.responseReceived — check for HTTP errors."""
        response = params.get("response", {})
        status = response.get("status", 0)
        url = response.get("url", "")
        request_id = params.get("requestId", "")

        # Calculate duration
        duration_ms = 0
        start_time = self._request_timings.pop(request_id, None)
        if start_time:
            duration_ms = (time.time() - start_time) * 1000

        method = self._request_methods.pop(request_id, "GET")
        self._request_urls.pop(request_id, None)

        # Skip non-error responses (but track slow requests)
        if status < 400 and duration_ms < self._slow_threshold_ms:
            return

        # Dedup: skip if we've already captured this URL+status combo
        dedup_key = f"{status}:{url}"
        if dedup_key in self._seen_urls:
            return
        self._seen_urls.add(dedup_key)

        # Classify the error
        if status >= 500:
            error_type = "5xx"
            team = TEAM_ROUTING["5xx"]
        elif status >= 400:
            # API endpoints → Backend; assets → Frontend
            is_api = any(seg in url.lower() for seg in ["/api/", "/graphql", "/v1/", "/v2/"])
            error_type = "4xx_api" if is_api else "4xx_asset"
            team = TEAM_ROUTING[error_type]
        else:
            # Slow request (status < 400 but exceeded threshold)
            error_type = "slow"
            team = "Backend"

        error = NetworkError(
            url=url,
            method=method,
            status=status,
            error_type=error_type,
            team=team,
            duration_ms=duration_ms,
        )

        if error_type == "slow":
            error.error_text = f"Slow response: {duration_ms:.0f}ms"

        self._errors.append(error)
        logger.info(f"NetworkMonitor: {error.to_issue_text()}")

    def _on_loading_failed(self, params: dict, session_id: Optional[str] = None) -> None:
        """Handle Network.loadingFailed — catch net::ERR_* errors."""
        error_text = params.get("errorText", "").lower()
        request_id = params.get("requestId", "")
        url = self._request_urls.pop(request_id, params.get("request", {}).get("url", "unknown"))
        method = self._request_methods.pop(request_id, "GET")
        self._request_timings.pop(request_id, None)

        # Dedup
        dedup_key = f"fail:{url}:{error_text}"
        if dedup_key in self._seen_urls:
            return
        self._seen_urls.add(dedup_key)

        # Classify the failure
        error_type = "unknown"
        team = "Infrastructure"

        if any(p in error_text for p in CORS_PATTERNS):
            error_type = "cors"
            team = TEAM_ROUTING["cors"]
        elif any(p in error_text for p in DNS_PATTERNS):
            error_type = "dns"
            team = TEAM_ROUTING["dns"]
        elif any(p in error_text for p in CONNECTION_PATTERNS):
            error_type = "connection"
            team = TEAM_ROUTING["connection"]
        elif any(p in error_text for p in SSL_PATTERNS):
            error_type = "ssl"
            team = TEAM_ROUTING["ssl"]
        elif any(p in error_text for p in TIMEOUT_PATTERNS):
            error_type = "timeout"
            team = TEAM_ROUTING["timeout"]

        error = NetworkError(
            url=url,
            method=method,
            status=0,
            error_text=params.get("errorText", ""),
            error_type=error_type,
            team=team,
        )
        self._errors.append(error)
        logger.info(f"NetworkMonitor: {error.to_issue_text()}")

    def get_errors(self) -> List[NetworkError]:
        """Get all captured network errors."""
        return list(self._errors)

    def get_issues(self) -> List[str]:
        """Get all errors as human-readable issue strings (for agent pipeline)."""
        return [e.to_issue_text() for e in self._errors]

    def get_errors_as_dicts(self) -> List[dict]:
        """Get all errors as serializable dicts."""
        return [e.to_dict() for e in self._errors]

    def get_summary(self) -> Dict[str, Any]:
        """Get a summary of network health for this session."""
        if not self._errors:
            return {"total_errors": 0, "has_issues": False}

        by_type = {}
        for e in self._errors:
            by_type[e.error_type] = by_type.get(e.error_type, 0) + 1

        by_team = {}
        for e in self._errors:
            by_team[e.team] = by_team.get(e.team, 0) + 1

        return {
            "total_errors": len(self._errors),
            "has_issues": True,
            "by_type": by_type,
            "by_team": by_team,
            "errors": [e.to_dict() for e in self._errors[:20]],  # Cap at 20
        }

    def clear(self) -> None:
        """Clear all captured errors."""
        self._errors.clear()
        self._request_timings.clear()
        self._request_methods.clear()
        self._request_urls.clear()
        self._seen_urls.clear()
