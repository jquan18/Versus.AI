"""Abstract base class for all tracer agents."""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any, Optional

from backend.investigation.state import TracerResult
from backend.investigation.tracers.repo_tools import RepoTools

logger = logging.getLogger(__name__)


class BaseTracer(ABC):
    """Base class that every specialist tracer must inherit from.

    Subclasses set ``name`` and ``description`` class attributes and
    implement the ``trace`` coroutine.
    """

    name: str = "base_tracer"
    description: str = "Abstract base tracer"

    def __init__(
        self,
        repo_tools: RepoTools,
        llm_client: Any | None = None,
    ) -> None:
        self.repo_tools = repo_tools
        self.llm_client = llm_client

    # ------------------------------------------------------------------
    # Abstract interface
    # ------------------------------------------------------------------

    @abstractmethod
    async def trace(
        self,
        issue_text: str,
        issue_category: str,
        cdp_evidence: dict[str, Any],
        search_plan: dict[str, Any],
    ) -> TracerResult:
        """Run the tracer and return a ``TracerResult``."""
        ...

    # ------------------------------------------------------------------
    # Convenience delegates to RepoTools
    # ------------------------------------------------------------------

    def grep(
        self,
        pattern: str,
        glob: str = "**/*",
        max_results: int = 50,
    ) -> list[dict[str, Any]]:
        """Search for *pattern* across files matching *glob*."""
        return self.repo_tools.grep(pattern, glob=glob, max_results=max_results)

    def read_file(
        self,
        relative_path: str,
        start_line: int | None = None,
        end_line: int | None = None,
    ) -> str:
        """Read a file with optional line range."""
        return self.repo_tools.read_file(
            relative_path, start_line=start_line, end_line=end_line
        )

    def list_dir(self, relative_path: str = "") -> list[dict[str, Any]]:
        """List a directory's entries."""
        return self.repo_tools.list_directory(relative_path)

    def file_tree(self, max_depth: int = 4) -> str:
        """Get a tree representation of the repository."""
        return self.repo_tools.get_file_tree(max_depth=max_depth)

    # ------------------------------------------------------------------
    # Result factory
    # ------------------------------------------------------------------

    def _make_result(
        self,
        file_path: str | None = None,
        line_number: int | None = None,
        code_snippet: str | None = None,
        confidence: float = 0.0,
        explanation: str = "",
        alternative_locations: list[dict] | None = None,
        error: str | None = None,
    ) -> TracerResult:
        """Create a ``TracerResult`` pre-filled with this tracer's name."""
        return TracerResult(
            tracer_name=self.name,
            file_path=file_path,
            line_number=line_number,
            code_snippet=code_snippet,
            confidence=confidence,
            explanation=explanation,
            alternative_locations=alternative_locations or [],
            error=error,
        )
