"""
Test execution configuration and result models.
"""
import uuid
from enum import Enum
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from pydantic import BaseModel, Field, HttpUrl, ConfigDict, model_validator


class NetworkProfile(str, Enum):
    """Network throttling profiles."""
    FOUR_G = "4G"
    THREE_G = "3G"
    SLOW_3G = "Slow3G"
    NO_THROTTLE = "NoThrottle"


class TestStatus(str, Enum):
    """Test execution status."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    STOPPED = "stopped"


class TestTarget(BaseModel):
    """A single test target (URL) in an A/B/n comparison."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    name: Optional[str] = None
    url: HttpUrl
    type: str = Field("url", description="Target type: 'url' or 'branch'")
    branch: Optional[str] = None
    is_control: bool = False


class TestConfig(BaseModel):
    """Configuration for a competitive test run."""

    targets: List[TestTarget] = Field(..., min_length=1, description="List of target URLs to test")
    control_target_id: Optional[str] = Field(None, description="ID of the control target for delta comparisons")
    network_profile: NetworkProfile = Field(NetworkProfile.FOUR_G, description="Network throttling profile")
    device_profile: str = Field("Mobile", description="Device emulation profile: 'Mobile', 'Desktop', 'Tablet', 'LowEndAndroid', or 'Pixel'")
    enabled_persona_ids: List[str] = Field(..., description="List of persona IDs to run")
    locale: str = Field("en-US", description="Browser locale for multi-language testing (e.g., 'en-US', 'zh-CN', 'ar-SA', 'pt-BR', 'ms-MY')")
    ai_instruction: Optional[str] = Field(
        None,
        description="Custom AI instruction override. Defaults to signup flow testing if not provided."
    )
    user_id: Optional[str] = Field(None, description="Authenticated user ID from Supabase Auth")
    ci_project_id: Optional[str] = Field(
        None,
        description="Project ID for CI mode (enables visual regression detection)."
    )

    @model_validator(mode="after")
    def validate_targets(self):
        # Unique IDs
        ids = [t.id for t in self.targets]
        if len(ids) != len(set(ids)):
            raise ValueError("Target IDs must be unique")
        # At most one control
        controls = [t for t in self.targets if t.is_control]
        if len(controls) > 1:
            raise ValueError("At most one target can be marked as control")
        if self.control_target_id and controls:
            control_ids = {t.id for t in controls}
            if self.control_target_id not in control_ids:
                raise ValueError("control_target_id conflicts with is_control target")
        # control_target_id must reference an existing target
        if self.control_target_id:
            if self.control_target_id not in ids:
                raise ValueError(f"control_target_id '{self.control_target_id}' does not match any target ID")
        return self

    model_config = ConfigDict(
        use_enum_values=True,
        json_schema_extra={
            "example": {
                "targets": [
                    {"url": "https://deriv.com/signup", "name": "Deriv", "is_control": True},
                    {"url": "https://my.exness.com/accounts/sign-up", "name": "Exness"},
                ],
                "network_profile": "4G",
                "device_profile": "Mobile",
                "locale": "en-US",
                "enabled_persona_ids": ["margaret_67_retiree", "alex_32_trader", "david_45_compliance"],
                "ai_instruction": "Complete the signup process on the website"
            }
        }
    )


class AgentThoughtEntry(BaseModel):
    """A single entry in the agent's thought history log."""

    step_number: int = Field(..., ge=1, description="Step number")
    timestamp: str = Field(..., description="ISO timestamp")
    current_url: str = Field("", description="Current page URL")
    thought: str = Field("", description="Agent's inner monologue")
    evaluation: str = Field("", description="Agent's evaluation of the current state")
    memory: str = Field("", description="Agent's memory note")
    next_goal: str = Field("", description="Agent's next goal")
    action: str = Field("", description="Action taken")
    metric_value: int = Field(0, ge=0, le=10, description="Metric value at this step")
    issue_detected: Optional[str] = Field(None, description="Issue detected at this step")
    screenshot: str = Field("", description="Base64-encoded screenshot at this step")
    is_summary: bool = Field(False, description="Whether this is a final summary entry")
    emotional_state: Optional[str] = Field(None, description="Emotional state at this step")


class AgentUpdate(BaseModel):
    """Real-time agent update message sent via WebSocket."""

    type: Literal["agent_update"] = "agent_update"
    persona: str = Field(..., description="Persona name")
    site: str = Field(..., description="Site URL being tested")
    timestamp: str = Field(..., description="ISO timestamp")
    current_url: str = Field(..., description="Current page URL")
    screenshot: str = Field(..., description="Base64-encoded screenshot")
    thought: str = Field(..., description="Persona's inner monologue")
    metric_value: int = Field(..., ge=0, le=10, description="Current metric value (0-10)")
    metric_name: str = Field(..., description="Metric being tracked")
    issue_detected: Optional[str] = Field(None, description="Description of UX issue or null")
    step_number: int = Field(..., ge=1, description="Current step number")
    thought_history: List[Dict[str, Any]] = Field(default_factory=list, description="Full thought history up to this step")
    is_done: bool = Field(False, description="Whether the agent has finished its task")

    # Multi-target fields
    target_id: str = Field(..., description="Target ID this agent is testing")
    target_name: Optional[str] = Field(None, description="Target display name")

    # Phase 2: Persona Engine fields (additive, won't break existing frontend)
    emotional_state: Optional[str] = Field(None, description="Emotional state (calm/uneasy/frustrated/distressed/breaking)")
    compressed_progress: Optional[str] = Field(None, description="<500 token progress summary")
    objective_metric: Optional[float] = Field(None, description="Objective metric from DOM signals (0-10)")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "type": "agent_update",
                "persona": "Margaret",
                "site": "https://deriv.com/signup",
                "timestamp": "2026-02-07T10:23:45Z",
                "current_url": "https://deriv.com/signup/step-2",
                "screenshot": "data:image/png;base64,iVBORw0KG...",
                "thought": "This text is too small for me to read comfortably",
                "metric_value": 7,
                "metric_name": "frustration",
                "issue_detected": "Text under 16px detected",
                "step_number": 12
            }
        }
    )


class FlowPolicyDecision(BaseModel):
    """Policy evaluation metadata for flow gate decisions."""

    decision: Optional[str] = Field(None, description="Gate decision (allow/requires_confirmation/policy_blocked)")
    policy_id: Optional[str] = Field(None, description="Policy identifier")
    trace_id: Optional[str] = Field(None, description="Trace ID for policy evaluation")
    rationale: Optional[str] = Field(None, description="Policy rationale")
    confidence: Optional[float] = Field(None, description="Policy confidence (0-1)")


class FlowToolMeta(BaseModel):
    """Tool execution metadata for execute phase."""

    name: Optional[str] = Field(None, description="Tool name")
    action_index: Optional[int] = Field(None, description="Action index inside step")
    status: Optional[str] = Field(None, description="Tool result status")
    latency_ms: Optional[int] = Field(None, description="Tool latency in milliseconds")
    page_before_url: Optional[str] = Field(None, description="URL before tool execution")
    page_after_url: Optional[str] = Field(None, description="URL after tool execution")
    observation_before_hash: Optional[str] = Field(None, description="Observation fingerprint before execution")
    observation_after_hash: Optional[str] = Field(None, description="Observation fingerprint after execution")


class FlowVersionMeta(BaseModel):
    """Version boundaries around commit operations."""

    persona_before: Optional[int] = Field(None, description="Persona version before commit")
    persona_after: Optional[int] = Field(None, description="Persona version after commit")
    task_before: Optional[int] = Field(None, description="Task version before commit")
    task_after: Optional[int] = Field(None, description="Task version after commit")


class FlowErrorMeta(BaseModel):
    """Structured error metadata for flow events."""

    code: Optional[str] = Field(None, description="Error code")
    message: Optional[str] = Field(None, description="Error message")


class FlowEvent(BaseModel):
    """Real-time PlanningFlow event message sent via WebSocket."""

    type: Literal["flow_event"] = "flow_event"
    test_id: Optional[str] = Field(None, description="Test run identifier")
    run_id: str = Field(..., description="Flow run identifier")
    persona: Optional[str] = Field(None, description="Persona display name")
    site: Optional[str] = Field(None, description="Site URL")
    event_id: str = Field(..., description="Unique event ID")
    ts: str = Field(..., description="Event timestamp (ISO UTC)")

    phase: Literal["plan", "gate", "execute", "commit", "refine"] = Field(..., description="Flow phase")
    phase_status: Literal["start", "progress", "end", "error"] = Field(
        ...,
        description="Phase event status",
    )

    step_id: Optional[str] = Field(None, description="Step ID")
    step_order: Optional[int] = Field(None, description="Step order in plan")
    plan_revision: Optional[int] = Field(None, description="Current plan revision")

    plan_step_status: Optional[str] = Field(None, description="Step status in plan store")
    run_status: Optional[str] = Field(None, description="Run status")
    summary: Optional[str] = Field(None, description="Human-readable event summary")

    policy: Optional[FlowPolicyDecision] = Field(None, description="Policy metadata")
    tool: Optional[FlowToolMeta] = Field(None, description="Tool metadata")
    versions: Optional[FlowVersionMeta] = Field(None, description="Version metadata")
    error: Optional[FlowErrorMeta] = Field(None, description="Structured error metadata")
    evidence_bundle_id: Optional[str] = Field(None, description="Issue evidence bundle ID")


class RelatedIssue(BaseModel):
    """Reference to a similar historical issue."""

    issue_id: str = Field(..., description="Historical issue ID (e.g., ISSUE-ABC12345)")
    issue_text: str = Field(..., description="Original issue description")
    similarity_score: float = Field(..., ge=0.0, le=1.0, description="Similarity score (0.0 to 1.0)")
    team: str = Field(..., description="Team that was assigned")
    severity: str = Field(..., description="Original severity")
    created_at: str = Field(..., description="When the issue was first detected")
    occurrence_count: int = Field(1, description="How many times this issue has occurred")
    resolved: bool = Field(False, description="Whether the issue was resolved")


class RootCause(BaseModel):
    """Root cause analysis result with historical context."""

    # Issue identification
    issue_id: Optional[str] = Field(None, description="Unique issue ID (e.g., ISSUE-ABC12345)")

    # Core analysis
    team: str = Field(..., description="Team responsible (Frontend/Backend/UX/Infrastructure/Mobile)")
    severity: str = Field(..., description="Severity level (P0/P1/P2)")
    root_cause: str = Field(..., description="Short description of root cause")
    affected_component: str = Field(..., description="Specific component affected")
    reproduction_steps: List[str] = Field(..., description="Steps to reproduce the issue")
    suggested_fix: str = Field(..., description="Recommended fix")

    # Site/target association
    affected_sites: List[str] = Field(default_factory=list, description="Site URLs where this issue was observed")
    target_ids: List[str] = Field(default_factory=list, description="Target IDs where this issue was observed")

    # Historical context (NEW)
    related_issues: List[RelatedIssue] = Field(
        default_factory=list,
        description="Similar issues from past test runs"
    )
    occurrence_count: int = Field(
        1,
        description="How many times this issue has been detected"
    )
    is_recurring: bool = Field(
        False,
        description="True if this issue has occurred 3+ times"
    )
    historical_context: Optional[str] = Field(
        None,
        description="AI-generated context about related issues"
    )

    # Team ownership mapping
    owner: Optional[str] = Field(
        None,
        description="Suggested owner/team lead for this issue"
    )
    suggested_channel: Optional[str] = Field(
        None,
        description="Suggested alert channel (e.g., #frontend-alerts)"
    )


class TestResult(BaseModel):
    """Final test results for a competitive test run."""

    test_id: str = Field(..., description="Unique test run identifier")
    status: TestStatus = Field(..., description="Test execution status")
    started_at: datetime = Field(..., description="Test start timestamp")
    completed_at: Optional[datetime] = Field(None, description="Test completion timestamp")
    target_results: Dict[str, Any] = Field(default_factory=dict, description="Per-target results keyed by target ID")
    agent_results: List[Dict[str, Any]] = Field(default_factory=list, description="Per-agent results")
    root_causes: List[RootCause] = Field(default_factory=list, description="Detected issues with root cause analysis")
    network_profile: NetworkProfile = Field(..., description="Network profile used")

    model_config = ConfigDict(use_enum_values=True)
