"""LangGraph state definitions for the investigation pipeline."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Annotated, Any, Optional, TypedDict

from operator import add


@dataclass
class TracerResult:
    """Result from a single specialist tracer agent."""
    tracer_name: str
    file_path: str | None = None
    line_number: int | None = None
    code_snippet: str | None = None
    confidence: float = 0.0
    explanation: str = ""
    alternative_locations: list[dict] = field(default_factory=list)
    error: str | None = None


@dataclass
class CodeLocation:
    """Verified source code location for an issue."""
    file_path: str
    line_number: int
    code_snippet: str
    confidence: float
    explanation: str
    tracer_source: str
    alternative_locations: list[dict] = field(default_factory=list)


@dataclass
class FixProposalData:
    """Generated code fix for the verified location."""
    file_path: str
    line_number: int
    code_before: str
    code_after: str
    language: str
    explanation: str
    verification_steps: list[str] = field(default_factory=list)


class InvestigationState(TypedDict):
    """Full state for the investigation graph."""
    # Input
    issue_id: str
    issue_text: str
    issue_category: str
    cdp_evidence: dict
    repo_path: str
    repo_info: dict  # owner, repo, sha, framework

    # Investigation plan (from supervisor)
    search_plan: dict
    agents_to_invoke: list[str]

    # Tracer outputs (accumulated via reducer)
    tracer_results: Annotated[list, add]

    # Verification
    verified_location: Optional[CodeLocation]

    # Fix generation
    fix_proposal: Optional[FixProposalData]

    # Memory recall
    memory_recall: Optional[Any]       # Memory recall data (high-confidence match)
    memory_context: Optional[list]     # Medium-confidence memory matches for context

    # Human decision
    developer_decision: Optional[str]  # "accept" | "refuse"

    # Post-decision
    pr_url: Optional[str]
    regression_result: Optional[dict]
    auto_merged: bool                  # Whether PR was auto-merged
    memory_stored: bool

    # Metadata
    test_id: Optional[str]            # Parent test ID

    # Error tracking
    errors: Annotated[list, add]
    retry_count: int
