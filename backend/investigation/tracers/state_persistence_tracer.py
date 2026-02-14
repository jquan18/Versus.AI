"""State persistence specialist tracer — locates storage and persistence issues."""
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
TS_GLOBS = [
    "**/*.ts",
    "**/*.tsx",
]

JS_GLOBS = [
    "**/*.js",
]

ALL_PERSISTENCE_GLOBS = TS_GLOBS + JS_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a state persistence issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# StatePersistenceTracer
# ---------------------------------------------------------------------------
class StatePersistenceTracer(BaseTracer):
    """Finds state persistence issues such as storage API misuse,
    persistence library config, service workers, and cross-tab sync.

    Strategies (executed in order):
    1. Storage APIs — localStorage, sessionStorage, IndexedDB usage
    2. Persistence libraries — redux-persist, zustand persist middleware
    3. Service workers — Workbox, service worker registration, cache strategies
    4. Cookie management — document.cookie, cookie libraries, server cookies
    5. Cross-tab synchronization — BroadcastChannel, storage events, SharedWorker
    """

    name: str = "state_persistence_tracer"
    description: str = "Locates state persistence and storage issues"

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

        # Strategy 1 — storage APIs
        candidates.extend(self._search_storage_apis())

        # Strategy 2 — persistence libraries
        candidates.extend(self._search_persistence_libs())

        # Strategy 3 — service workers
        candidates.extend(self._search_service_workers())

        # Strategy 4 — cookie management
        candidates.extend(self._search_cookie_management())

        # Strategy 5 — cross-tab sync
        candidates.extend(self._search_cross_tab_sync())

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No state persistence source locations found for the reported issue.",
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

    def _search_storage_apis(self) -> list[_Candidate]:
        """Strategy 1: Find localStorage, sessionStorage, and IndexedDB usage."""
        candidates: list[_Candidate] = []

        patterns = [
            # localStorage
            (r"localStorage\.getItem\s*\(", 0.80, "localStorage_get"),
            (r"localStorage\.setItem\s*\(", 0.80, "localStorage_set"),
            (r"localStorage\.removeItem\s*\(", 0.75, "localStorage_remove"),
            (r"localStorage\.clear\s*\(", 0.70, "localStorage_clear"),
            # sessionStorage
            (r"sessionStorage\.getItem\s*\(", 0.75, "sessionStorage_get"),
            (r"sessionStorage\.setItem\s*\(", 0.75, "sessionStorage_set"),
            (r"sessionStorage\.removeItem\s*\(", 0.70, "sessionStorage_remove"),
            (r"sessionStorage\.clear\s*\(", 0.65, "sessionStorage_clear"),
            # IndexedDB
            (r"indexedDB\.open\s*\(", 0.75, "indexedDB_open"),
            (r"\.createObjectStore\s*\(", 0.70, "indexedDB_createStore"),
            (r"\.transaction\s*\(\s*\[", 0.65, "indexedDB_transaction"),
            (r"IDBKeyRange\.", 0.60, "indexedDB_keyRange"),
            # Dexie (IndexedDB wrapper)
            (r"from\s+['\"]dexie['\"]", 0.70, "dexie_import"),
            (r"new\s+Dexie\(", 0.70, "dexie_init"),
            # idb (IndexedDB wrapper)
            (r"from\s+['\"]idb['\"]", 0.65, "idb_import"),
            (r"openDB\s*\(", 0.65, "idb_openDB"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_PERSISTENCE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=15)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"storage_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_persistence_libs(self) -> list[_Candidate]:
        """Strategy 2: Find persistence library usage (redux-persist, zustand, etc.)."""
        candidates: list[_Candidate] = []

        patterns = [
            # redux-persist
            (r"from\s+['\"]redux-persist", 0.85, "redux_persist_import"),
            (r"persistReducer\s*\(", 0.85, "persistReducer"),
            (r"persistStore\s*\(", 0.80, "persistStore"),
            (r"PersistGate", 0.80, "PersistGate"),
            (r"storage\s*:\s*(?:localStorage|sessionStorage|AsyncStorage)", 0.75, "persist_storage_config"),
            (r"whitelist\s*:\s*\[", 0.65, "persist_whitelist"),
            (r"blacklist\s*:\s*\[", 0.65, "persist_blacklist"),
            (r"REHYDRATE\b", 0.70, "rehydrate_action"),
            (r"PURGE\b", 0.65, "purge_action"),
            # Zustand persist
            (r"persist\s*\(\s*\(", 0.80, "zustand_persist"),
            (r"from\s+['\"]zustand/middleware['\"]", 0.75, "zustand_middleware_import"),
            (r"createJSONStorage\s*\(", 0.70, "zustand_json_storage"),
            (r"partialize\s*:", 0.65, "zustand_partialize"),
            # Jotai atomWithStorage
            (r"atomWithStorage\s*\(", 0.75, "jotai_atomWithStorage"),
            # Recoil persistence
            (r"recoilPersist\b", 0.70, "recoil_persist"),
            # TanStack Query persistence
            (r"persistQueryClient\s*\(", 0.70, "tanstack_persist"),
            (r"createSyncStoragePersister\s*\(", 0.70, "tanstack_persister"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_PERSISTENCE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"lib_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_service_workers(self) -> list[_Candidate]:
        """Strategy 3: Find service worker and Workbox configuration."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"serviceWorker\.register\s*\(", 0.80, "sw_register"),
            (r"navigator\.serviceWorker", 0.75, "navigator_sw"),
            (r"self\.addEventListener\s*\(\s*['\"](?:install|activate|fetch)['\"]", 0.80, "sw_event"),
            # Workbox
            (r"from\s+['\"]workbox", 0.80, "workbox_import"),
            (r"workbox\.\w+\.\w+", 0.75, "workbox_api"),
            (r"precacheAndRoute\s*\(", 0.80, "workbox_precache"),
            (r"registerRoute\s*\(", 0.75, "workbox_route"),
            (r"(?:CacheFirst|NetworkFirst|StaleWhileRevalidate|NetworkOnly|CacheOnly)\b",
             0.70, "workbox_strategy"),
            # Cache API
            (r"caches\.open\s*\(", 0.70, "cache_api_open"),
            (r"cache\.(?:put|add|addAll|match|delete)\s*\(", 0.65, "cache_api_ops"),
            # next-pwa / serwist
            (r"next-pwa", 0.65, "next_pwa"),
            (r"withPWA\s*\(", 0.65, "withPWA"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_PERSISTENCE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"sw_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_cookie_management(self) -> list[_Candidate]:
        """Strategy 4: Find cookie management patterns."""
        candidates: list[_Candidate] = []

        patterns = [
            (r"document\.cookie\s*=", 0.75, "document_cookie_set"),
            (r"document\.cookie\b", 0.60, "document_cookie_read"),
            # Cookie libraries
            (r"from\s+['\"]js-cookie['\"]", 0.75, "js_cookie_import"),
            (r"Cookies\.(?:get|set|remove)\s*\(", 0.75, "js_cookie_api"),
            (r"from\s+['\"]cookie['\"]", 0.65, "cookie_lib_import"),
            (r"from\s+['\"]cookies-next['\"]", 0.70, "cookies_next_import"),
            (r"setCookie\s*\(", 0.65, "setCookie_call"),
            (r"getCookie\s*\(", 0.65, "getCookie_call"),
            (r"deleteCookie\s*\(", 0.60, "deleteCookie_call"),
            # Next.js cookies
            (r"cookies\(\)\.(?:get|set|delete)\s*\(", 0.75, "next_cookies_api"),
            (r"from\s+['\"]next/headers['\"]", 0.60, "next_headers_import"),
            # HttpOnly / Secure flags
            (r"(?:httpOnly|HttpOnly)\s*[:=]", 0.65, "httpOnly_flag"),
            (r"(?:secure|Secure)\s*[:=]", 0.55, "secure_flag"),
            (r"sameSite\s*[:=]", 0.55, "sameSite_flag"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_PERSISTENCE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"cookie_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_cross_tab_sync(self) -> list[_Candidate]:
        """Strategy 5: Find cross-tab synchronization patterns."""
        candidates: list[_Candidate] = []

        patterns = [
            # BroadcastChannel
            (r"new\s+BroadcastChannel\s*\(", 0.80, "broadcast_channel"),
            (r"\.addEventListener\s*\(\s*['\"]message['\"]", 0.50, "message_listener"),
            (r"\.postMessage\s*\(", 0.45, "postMessage"),
            # Storage events
            (r"addEventListener\s*\(\s*['\"]storage['\"]", 0.80, "storage_event"),
            (r"onstorage\s*=", 0.75, "onstorage_handler"),
            # SharedWorker
            (r"new\s+SharedWorker\s*\(", 0.75, "shared_worker"),
            # Cross-tab libraries
            (r"from\s+['\"]broadcast-channel['\"]", 0.75, "broadcast_channel_lib"),
            (r"from\s+['\"]cross-tab['\"]", 0.70, "cross_tab_lib"),
            # Lock API
            (r"navigator\.locks\.request\s*\(", 0.65, "web_locks"),
            # Visibility API (often used with sync)
            (r"visibilitychange", 0.45, "visibilitychange"),
            (r"document\.hidden\b", 0.40, "document_hidden"),
        ]

        for pattern, conf, label in patterns:
            for glob_pattern in ALL_PERSISTENCE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy=f"sync_{label}",
                            match=hit["match"],
                        )
                    )

        return candidates
