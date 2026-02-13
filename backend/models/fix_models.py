"""
Data models for AI-generated code fixes and GitHub integration.
"""
import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class CodeFix(BaseModel):
    """A single code change that fixes a detected UX issue."""

    file_path: str = Field(..., description="File to modify (e.g. 'styles/signup.css')")
    language: str = Field(..., description="Language: css, html, or javascript")
    code_before: str = Field(..., description="Problematic code snippet")
    code_after: str = Field(..., description="Fixed code snippet")
    explanation: str = Field(..., description="Why this change fixes the issue")


class FixProposal(BaseModel):
    """A complete fix proposal linking a detected issue to code changes."""

    proposal_id: str = Field(
        default_factory=lambda: f"FIX-{uuid.uuid4().hex[:8].upper()}",
        description="Unique proposal ID (e.g. FIX-ABC12345)",
    )
    test_id: str = Field(..., description="Test run that detected the issue")
    issue_id: str = Field("", description="Links to historical_issues")
    issue_text: str = Field(..., description="Human-readable issue description")
    severity: str = Field(..., description="P0 / P1 / P2")
    affected_component: str = Field(..., description="Component with the issue")
    code_fixes: list[CodeFix] = Field(default_factory=list)
    verification_steps: list[str] = Field(default_factory=list)
    github_issue_url: Optional[str] = None
    github_pr_url: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
