"""WebSocket specialist tracer — locates WebSocket and real-time connection issues."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any

from backend.investigation.state import TracerResult
from backend.investigation.tracers.base import BaseTracer

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# File glob groups
# ---------------------------------------------------------------------------
JS_GLOBS = [
    "**/*.ts",
    "**/*.tsx",
    "**/*.js",
    "**/*.jsx",
]


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a WebSocket issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# WebSocketTracer
# ---------------------------------------------------------------------------
class WebSocketTracer(BaseTracer):
    """Finds WebSocket and real-time connection issues in source.

    Strategies (executed in order):
    1. WebSocket connection setup — new WebSocket, io.connect, socket.io
    2. Event handlers — onmessage, onerror, onclose, on('connect')
    3. Reconnection logic — reconnect, retry, backoff
    4. Message serialization — JSON.parse, JSON.stringify in WS context
    5. Connection state management — readyState, CONNECTING, OPEN, CLOSED
    """

    name: str = "websocket_tracer"
    description: str = "Locates WebSocket and real-time connection issues in source"

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    async def trace(
        self,
        issue_text: str,
        issue_category: str,
        cdp_evidence: dict[str, Any],
        search_plan: dict[str, Any],
    ) -> TracerResult:
        candidates: list[_Candidate] = []

        # Strategy 1 — WebSocket connection setup
        candidates.extend(self._search_connection_setup())

        # Strategy 2 — event handlers
        candidates.extend(self._search_event_handlers())

        # Strategy 3 — reconnection logic
        candidates.extend(self._search_reconnection_logic())

        # Strategy 4 — message serialization
        candidates.extend(self._search_message_serialization())

        # Strategy 5 — connection state management
        candidates.extend(self._search_connection_state())

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No WebSocket source locations found for the reported issue.",
            )

        best = max(candidates, key=lambda c: c.confidence)

        alternatives = [
            {
                "file": c.file,
                "line_number": c.line_number,
                "confidence": c.confidence,
                "strategy": c.strategy,
            }
            for c in sorted(candidates, key=lambda c: -c.confidence)
            if c is not best
        ][:10]

        snippet = self.read_file(
            best.file,
            start_line=max(1, best.line_number - 2),
            end_line=best.line_number + 2,
        )

        return self._make_result(
            file_path=best.file,
            line_number=best.line_number,
            code_snippet=snippet,
            confidence=best.confidence,
            explanation=(
                f"Found via {best.strategy}: "
                f"{best.file}:{best.line_number} — {best.line_content.strip()}"
            ),
            alternative_locations=alternatives,
        )

    # ------------------------------------------------------------------
    # Strategy helpers
    # ------------------------------------------------------------------

    def _search_connection_setup(self) -> list[_Candidate]:
        """Strategy 1: Find WebSocket connection creation and setup."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"new\s+WebSocket\s*\(", 0.90, "new_websocket"),
            (r"io\s*\(\s*['\"]", 0.85, "socketio_connect"),
            (r"io\.connect\s*\(", 0.85, "io_connect"),
            (r"from\s+['\"]socket\.io-client['\"]", 0.80, "socketio_import"),
            (r"require\s*\(\s*['\"]socket\.io", 0.80, "socketio_require"),
            (r"from\s+['\"]ws['\"]", 0.75, "ws_import"),
            (r"createWebSocket", 0.80, "create_websocket_helper"),
            (r"useWebSocket\s*\(", 0.85, "use_websocket_hook"),
            (r"SockJS|sockjs", 0.70, "sockjs"),
            (r"new\s+EventSource\s*\(", 0.70, "server_sent_events"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in JS_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"ws_setup_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_event_handlers(self) -> list[_Candidate]:
        """Strategy 2: Find WebSocket event handler registrations."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"\.onmessage\s*=", 0.85, "onmessage"),
            (r"\.onerror\s*=", 0.80, "onerror"),
            (r"\.onclose\s*=", 0.80, "onclose"),
            (r"\.onopen\s*=", 0.80, "onopen"),
            (r"\.on\s*\(\s*['\"]connect['\"]", 0.80, "on_connect"),
            (r"\.on\s*\(\s*['\"]disconnect['\"]", 0.75, "on_disconnect"),
            (r"\.on\s*\(\s*['\"]message['\"]", 0.80, "on_message"),
            (r"\.on\s*\(\s*['\"]error['\"]", 0.75, "on_error"),
            (r"\.on\s*\(\s*['\"]close['\"]", 0.75, "on_close"),
            (r"addEventListener\s*\(\s*['\"]message['\"]", 0.70, "add_event_message"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in JS_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"ws_handler_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_reconnection_logic(self) -> list[_Candidate]:
        """Strategy 3: Find WebSocket reconnection and retry logic."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"reconnect", 0.75, "reconnect"),
            (r"retry\s*(?:Count|Interval|Delay|Timeout)", 0.70, "retry_config"),
            (r"backoff|exponentialBackoff", 0.70, "backoff"),
            (r"maxRetries|max_retries", 0.65, "max_retries"),
            (r"reconnectAttempt|reconnect_attempt", 0.70, "reconnect_attempt"),
            (r"autoConnect|auto_connect", 0.65, "auto_connect"),
            (r"setTimeout.*reconnect", 0.75, "timeout_reconnect"),
            (r"ping|pong|heartbeat|keepAlive", 0.60, "heartbeat"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in JS_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"ws_reconnect_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_message_serialization(self) -> list[_Candidate]:
        """Strategy 4: Find message parsing and serialization in WS context."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"\.send\s*\(\s*JSON\.stringify", 0.80, "send_json_stringify"),
            (r"JSON\.parse\s*\(\s*(?:event|e|msg|message|data)\.data", 0.80, "parse_message_data"),
            (r"\.send\s*\(", 0.55, "ws_send"),
            (r"\.emit\s*\(\s*['\"]", 0.70, "socketio_emit"),
            (r"socket\.emit\s*\(", 0.75, "socket_emit"),
            (r"\.broadcast\s*\.", 0.65, "broadcast"),
            (r"MessageEvent|messageEvent", 0.60, "message_event_type"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in JS_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"ws_serialization_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_connection_state(self) -> list[_Candidate]:
        """Strategy 5: Find WebSocket connection state management."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"\.readyState", 0.75, "readyState"),
            (r"WebSocket\.CONNECTING", 0.70, "ws_connecting"),
            (r"WebSocket\.OPEN", 0.70, "ws_open"),
            (r"WebSocket\.CLOSING", 0.70, "ws_closing"),
            (r"WebSocket\.CLOSED", 0.70, "ws_closed"),
            (r"isConnected|is_connected", 0.65, "is_connected"),
            (r"connectionState|connection_state", 0.65, "connection_state"),
            (r"socketStatus|socket_status", 0.60, "socket_status"),
            (r"\.connected\b", 0.55, "connected_prop"),
            (r"\.disconnected\b", 0.55, "disconnected_prop"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in JS_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"ws_state_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates
