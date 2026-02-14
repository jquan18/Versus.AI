"""Security specialist tracer — locates security vulnerabilities in source."""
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
CODE_GLOBS = [
    "**/*.ts",
    "**/*.tsx",
    "**/*.js",
    "**/*.jsx",
    "**/*.py",
]

CONFIG_GLOBS = [
    "**/nginx.conf",
    "**/.env*",
    "**/config/**",
]

ALL_GLOBS = CODE_GLOBS + CONFIG_GLOBS


# ---------------------------------------------------------------------------
# Internal candidate data
# ---------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A potential source-code location for a security issue."""

    file: str
    line_number: int
    line_content: str
    confidence: float
    strategy: str
    match: str = ""


# ---------------------------------------------------------------------------
# SecurityTracer
# ---------------------------------------------------------------------------
class SecurityTracer(BaseTracer):
    """Finds security vulnerabilities in source code.

    Strategies (executed in order, highest confidence first):
    1. XSS vectors (dangerouslySetInnerHTML, v-html, innerHTML)
    2. Insecure forms and mixed content (http: in forms/resources)
    3. Missing Content Security Policy (CSP)
    4. Exposed secrets in client code
    5. Authentication and session security
    """

    name: str = "security_tracer"
    description: str = "Locates security vulnerabilities in source files"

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

        console_errors: list[str] = cdp_evidence.get("console_errors", [])
        network_errors: list[dict] = cdp_evidence.get("network_errors", [])
        element_selector: str = cdp_evidence.get("element_selector", "")
        element_attributes: dict[str, str] = cdp_evidence.get("element_attributes", {})

        # Strategy 1 — XSS vectors
        candidates.extend(self._search_xss_vectors())

        # Strategy 2 — insecure forms and mixed content
        candidates.extend(self._search_insecure_content(console_errors))

        # Strategy 3 — missing CSP
        candidates.extend(self._search_csp_config())

        # Strategy 4 — exposed secrets in client code
        candidates.extend(self._search_exposed_secrets())

        # Strategy 5 — authentication and session security
        candidates.extend(self._search_auth_security(console_errors))

        if not candidates:
            return self._make_result(
                confidence=0.0,
                explanation="No security source locations found for the reported issue.",
            )

        # Pick the best candidate
        best = max(candidates, key=lambda c: c.confidence)

        # Build alternative locations from remaining candidates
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

        # Read a snippet around the best hit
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

    def _search_xss_vectors(self) -> list[_Candidate]:
        """Strategy 1: Search for XSS-vulnerable patterns."""
        candidates: list[_Candidate] = []

        xss_patterns = [
            # React
            (r"dangerouslySetInnerHTML", 0.90),
            # Vue
            (r"v-html\s*=", 0.90),
            # Raw DOM
            (r"\.innerHTML\s*=", 0.85),
            (r"\.outerHTML\s*=", 0.85),
            # Document.write
            (r"document\.write\s*\(", 0.80),
            # eval and similar
            (r"\beval\s*\(", 0.85),
            (r"new\s+Function\s*\(", 0.80),
            # jQuery
            (r"\$\s*\(\s*['\"]<", 0.75),
            (r"\.html\s*\(\s*[^)]*\+", 0.70),
        ]

        for pattern, conf in xss_patterns:
            for glob_pattern in CODE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy="xss_vector_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_insecure_content(self, console_errors: list[str]) -> list[_Candidate]:
        """Strategy 2: Search for insecure forms and mixed content."""
        candidates: list[_Candidate] = []

        # Search for HTTP URLs in form actions
        insecure_patterns = [
            (r'action\s*=\s*["\']http://', 0.85),
            (r'src\s*=\s*["\']http://', 0.75),
            (r'href\s*=\s*["\']http://', 0.65),
            (r'["\']http://[^"\']*api', 0.80),
            (r'fetch\s*\(\s*["\']http://', 0.85),
            (r'axios\.[a-z]+\s*\(\s*["\']http://', 0.85),
        ]

        for pattern, conf in insecure_patterns:
            for glob_pattern in CODE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    # Exclude localhost references (common in dev)
                    if "localhost" in hit["line_content"] or "127.0.0.1" in hit["line_content"]:
                        conf_adj = conf * 0.3
                    else:
                        conf_adj = conf
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf_adj,
                            strategy="insecure_content_search",
                            match=hit["match"],
                        )
                    )

        # Check for mixed content warnings in console errors
        has_mixed_content = any(
            "mixed content" in str(e).lower() for e in console_errors
        )
        if has_mixed_content:
            pattern = r"http://"
            for glob_pattern in CODE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    if "localhost" not in hit["line_content"] and "127.0.0.1" not in hit["line_content"]:
                        candidates.append(
                            _Candidate(
                                file=hit["file"],
                                line_number=hit["line_number"],
                                line_content=hit["line_content"],
                                confidence=0.70,
                                strategy="mixed_content_search",
                                match=hit["match"],
                            )
                        )

        return candidates

    def _search_csp_config(self) -> list[_Candidate]:
        """Strategy 3: Search for Content Security Policy configuration."""
        candidates: list[_Candidate] = []

        csp_patterns = [
            r"Content-Security-Policy",
            r"(csp|CSP)\s*[=:]",
            r"(helmet|contentSecurityPolicy)",
            r"meta\s+http-equiv\s*=\s*['\"]Content-Security-Policy",
        ]

        for pattern in csp_patterns:
            for glob_pattern in ALL_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    # Check for unsafe directives
                    has_unsafe = any(
                        kw in hit["line_content"]
                        for kw in ("unsafe-inline", "unsafe-eval", "*")
                    )
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=0.75 if has_unsafe else 0.50,
                            strategy="csp_config_search",
                            match=hit["match"],
                        )
                    )

        return candidates

    def _search_exposed_secrets(self) -> list[_Candidate]:
        """Strategy 4: Search for exposed secrets in client-side code."""
        candidates: list[_Candidate] = []

        # Search for hardcoded secrets/keys in client code
        secret_patterns = [
            (r"(api[_-]?key|apiKey)\s*[=:]\s*['\"][^'\"]{10,}", 0.85),
            (r"(secret|SECRET)\s*[=:]\s*['\"][^'\"]{10,}", 0.90),
            (r"(password|PASSWORD)\s*[=:]\s*['\"][^'\"]{4,}", 0.90),
            (r"(private[_-]?key|privateKey)\s*[=:]\s*['\"]", 0.90),
            (r"(aws_access_key|AWS_ACCESS_KEY)", 0.85),
            (r"(token|TOKEN)\s*[=:]\s*['\"][a-zA-Z0-9]{20,}", 0.80),
        ]

        # Only search client-side code (not .env files which are expected to have secrets)
        client_globs = [g for g in CODE_GLOBS]

        for pattern, conf in secret_patterns:
            for glob_pattern in client_globs:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    # Lower confidence if it looks like an env var reference
                    if "process.env" in hit["line_content"] or \
                       "os.environ" in hit["line_content"] or \
                       "import.meta.env" in hit["line_content"]:
                        conf_adj = conf * 0.3
                    else:
                        conf_adj = conf
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf_adj,
                            strategy="exposed_secret_search",
                            match=hit["match"],
                        )
                    )

        # Search for .env files checked into version control (config globs)
        env_patterns = [
            r"(DB_PASSWORD|DATABASE_URL|PRIVATE_KEY|SECRET_KEY)\s*=",
        ]
        for pattern in env_patterns:
            hits = self.grep(pattern, glob="**/.env*", max_results=5)
            for hit in hits:
                candidates.append(
                    _Candidate(
                        file=hit["file"],
                        line_number=hit["line_number"],
                        line_content=hit["line_content"],
                        confidence=0.70,
                        strategy="env_secret_search",
                        match=hit["match"],
                    )
                )

        return candidates

    def _search_auth_security(self, console_errors: list[str]) -> list[_Candidate]:
        """Strategy 5: Search for authentication and session security issues."""
        candidates: list[_Candidate] = []

        auth_patterns = [
            # Insecure cookie settings
            (r"(httpOnly|HttpOnly)\s*:\s*false", 0.80),
            (r"(secure|Secure)\s*:\s*false", 0.80),
            (r"(sameSite|SameSite)\s*:\s*['\"]none['\"]", 0.70),
            # Storing tokens in localStorage (XSS-vulnerable)
            (r"localStorage\.(setItem|getItem)\s*\(\s*['\"].*(token|auth|session|jwt)", 0.75),
            # Missing CSRF protection
            (r"(csrf|CSRF|xsrf|XSRF)\s*[=:]", 0.55),
            # SQL injection patterns
            (r"(query|execute)\s*\(\s*['\"].*\+\s*\w+", 0.80),
            (r"f['\"].*SELECT.*\{", 0.85),
        ]

        for pattern, conf in auth_patterns:
            for glob_pattern in CODE_GLOBS:
                hits = self.grep(pattern, glob=glob_pattern, max_results=10)
                for hit in hits:
                    candidates.append(
                        _Candidate(
                            file=hit["file"],
                            line_number=hit["line_number"],
                            line_content=hit["line_content"],
                            confidence=conf,
                            strategy="auth_security_search",
                            match=hit["match"],
                        )
                    )

        return candidates
