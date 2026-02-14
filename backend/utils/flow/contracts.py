"""
Core contracts for flow-managed execution.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

EmotionalState = Literal["calm", "uneasy", "frustrated", "distressed", "breaking"]

PlanStepStatus = Literal[
    "not_started",
    "in_progress",
    "completed",
    "blocked",
    "failed",
    "refused",
    "abandoned",
]
RunStatus = Literal[
    "continue",
    "completed",
    "terminated_refusal",
    "terminated_error",
    "terminated_abandoned",
    "terminated_policy_block",
    "terminated_confirmation_required",
]

ToolStatus = Literal["ok", "error", "refusal", "skipped"]
RefusalType = Literal["rage_quit", "safety", "policy", "external_block", "resource_limit", "unknown"]
SafetyDecision = Literal["allow", "requires_confirmation", "policy_blocked"]


@dataclass(frozen=True)
class PersonaStateSnapshot:
    run_id: str
    version: int
    metric_name: str
    metric_value: float
    emotional_state: EmotionalState
    unresolved_issue_count: int
    compressed_progress: str


@dataclass(frozen=True)
class PersonaStateDelta:
    base_version: int
    metric_after: float
    emotional_state_after: EmotionalState
    new_issues: list[str]
    repeated_actions: dict[str, int]
    should_quit: bool
    quit_reason: str | None


@dataclass(frozen=True)
class TaskStateSnapshot:
    run_id: str
    version: int
    current_goal: str
    step_cursor: str
    current_url: str
    observation_hash: str
    completed_subgoals: tuple[str, ...]
    blocked_reason: str | None


@dataclass(frozen=True)
class TaskStateDelta:
    base_version: int
    next_step_cursor: str | None
    goal_progress_delta: float
    completed_subgoals_add: list[str]
    blocked_reason_after: str | None
    requires_replan: bool


class RefusalInfo(BaseModel):
    model_config = ConfigDict(validate_assignment=False)

    refusal_type: RefusalType
    reason: str
    metric_name: str
    metric_value: float
    threshold: float
    terminal: bool
    refusal_channel: Literal["SimulatedRefusal", "SystemRefusal"] | None = None


class SafetyCheck(BaseModel):
    model_config = ConfigDict(validate_assignment=False)

    decision: SafetyDecision
    policy_id: str
    rationale: str
    confidence: float
    trace_id: str | None = None


class ToolResult(BaseModel):
    model_config = ConfigDict(validate_assignment=False)

    run_id: str
    plan_id: str
    step_id: str
    action_index: int
    tool_call_id: str
    tool_name: str
    status: ToolStatus

    output: Any | None = None
    error_code: str | None = None
    error_message: str | None = None
    refusal: RefusalInfo | dict[str, Any] | None = None
    safety_check: SafetyCheck | dict[str, Any] | None = None

    page_before_url: str
    page_after_url: str
    page_changed: bool
    observation_before_hash: str
    observation_after_hash: str

    latency_ms: int
    timestamp_utc: str

    metric_delta: float = 0.0
    issue_tags: list[str] = Field(default_factory=list)
    issue_evidence_bundle_id: str | None = None
    requires_replan: bool = False


@dataclass
class StepExecutionRequest:
    run_id: str
    plan_id: str
    step_id: str
    step_text: str
    plan_revision: int
    persona_state: PersonaStateSnapshot
    task_state: TaskStateSnapshot
    max_actions_per_step: int
    step_timeout_sec: int
    safety_decision: SafetyDecision = "allow"
    safety_policy_id: str = "default"
    safety_trace_id: str | None = None
    safety_rationale: str = ""


@dataclass
class StepExecutionResult:
    run_id: str
    step_id: str
    plan_step_status: PlanStepStatus
    run_status: RunStatus
    summary: str
    tool_results: list[ToolResult] = field(default_factory=list)
    persona_delta: PersonaStateDelta | None = None
    task_delta: TaskStateDelta | None = None
    replan_required: bool = False
    replan_hint: str | None = None

    @classmethod
    def terminal_error(
        cls,
        *,
        run_id: str,
        step_id: str,
        summary: str,
        persona_delta: PersonaStateDelta,
        task_delta: TaskStateDelta,
    ) -> "StepExecutionResult":
        return cls(
            run_id=run_id,
            step_id=step_id,
            plan_step_status="failed",
            run_status="terminated_error",
            summary=summary,
            tool_results=[],
            persona_delta=persona_delta,
            task_delta=task_delta,
            replan_required=False,
            replan_hint=None,
        )
