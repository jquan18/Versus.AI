// ============================================
// Persona Types
// ============================================

export type Archetype = 'accessibility_focused' | 'speed_focused' | 'security_focused' | 'custom';
export type MetricName = 'frustration' | 'impatience' | 'alarm_level';
export type EmotionalState = 'calm' | 'uneasy' | 'frustrated' | 'distressed' | 'breaking';
export type LLMProvider = 'GOOGLE' | 'OPENAI' | 'ANTHROPIC' | 'OLLAMA';

export interface LLMConfig {
  provider: LLMProvider;
  model: string;
  temperature?: number;
  max_tokens?: number;
  api_key_encrypted?: string;
}

export interface BrowserConfig {
  step_timeout: number;
  max_steps: number;
  max_failures: number;
}

export interface Persona {
  id: string;
  name: string;
  age: number;
  archetype: Archetype;
  icon: string;
  enabled: boolean;
  quit_threshold: number;
  metric_name: MetricName;
  traits: string;
  triggers: string[];
  browser_config: BrowserConfig;
  llm_config?: LLMConfig | null;
}

// ============================================
// Test Types
// ============================================

export type NetworkProfile = '4G' | '3G' | 'Slow3G' | 'NoThrottle';
export type DeviceProfile = 'Mobile' | 'Desktop';
export type TestStatus = 'pending' | 'running' | 'completed' | 'failed' | 'stopped';
export type Site = string;

export interface TestTarget {
  id: string;
  name?: string;
  url: string;
  type?: 'url' | 'branch';
  branch?: string;
  is_control?: boolean;
}

export interface TestTargetResult {
  target_id: string;
  target_name?: string;
  url: string;
  is_control: boolean;
  completion_rate: number;
  composite_score?: number;
  evaluation?: EvaluationMetrics | null;
  agent_results?: TestCompleteAgentResult[];
  delta_vs_control?: number;
}

export interface TestConfig {
  targets: TestTarget[];
  control_target_id?: string;
  network_profile: NetworkProfile;
  device_profile?: DeviceProfile;
  enabled_persona_ids: string[];
  ai_instruction?: string;
  user_id?: string;
  locale?: string;
}

export interface AgentResult {
  persona_id: string;
  site: Site;
  completed: boolean;
  quit_reason?: string;
  final_metric: number;
  issues_detected: string[];
  steps_completed: number;
}

export interface TestStatusData {
  test_id: string;
  status: TestStatus;
  started_at?: string;
  config: TestConfig;
  personas: Persona[];
  agent_results: AgentResult[];
}

export interface StartTestResponse {
  test_id: string;
  status: string;
  message: string;
}

export interface StopTestResponse {
  test_id: string;
  status: string;
  message: string;
}

// ============================================
// WebSocket Message Types
// ============================================

export type Severity = 'P0' | 'P1' | 'P2';

export interface RootCause {
  issue_id?: string;
  root_cause: string;
  team: string;
  severity: Severity;
  affected_component: string;
  reproduction_steps: string[];
  suggested_fix: string;
  affected_sites?: string[];
  target_ids?: string[];
  occurrence_count: number;
  is_recurring: boolean;
  historical_context?: string | null;
  related_issues?: RelatedIssue[];
}

export interface RelatedIssue {
  issue_id: string;
  issue_text: string;
  similarity_score: number;
  team: string;
  severity: string;
  created_at: string;
  occurrence_count: number;
  resolved: boolean;
}

export interface TestCompleteAgentResult {
  persona: string;
  site: string;
  target_id?: string;
  target_name?: string;
  completed: boolean;
  quit_reason?: string | null;
  steps_taken: number;
  final_metric_value: number;
  issues_detected: string[];
}

export interface AgentThoughtEntry {
  step_number: number;
  timestamp: string;
  current_url: string;
  thought: string;
  evaluation: string;
  memory: string;
  next_goal: string;
  action: string;
  metric_value: number;
  issue_detected?: string;
  screenshot?: string;
  is_summary?: boolean;
  emotional_state?: EmotionalState | null;
}

export interface AgentUpdate {
  type: 'agent_update';
  persona: string;
  site: string;
  target_id: string;
  target_name?: string;
  timestamp: string;
  current_url: string;
  screenshot?: string;
  thought: string;
  metric_value: number;
  metric_name: string;
  issue_detected?: string;
  step_number: number;
  thought_history: AgentThoughtEntry[];
  is_done?: boolean;
  emotional_state?: EmotionalState | null;
  compressed_progress?: string | null;
  objective_metric?: number | null;
}

export type FlowPhase = 'plan' | 'gate' | 'execute' | 'commit' | 'refine';
export type FlowPhaseStatus = 'start' | 'progress' | 'end' | 'error';
export type FlowRunStatus =
  | 'running'
  | 'completed'
  | 'terminated_refusal'
  | 'terminated_error'
  | 'terminated_abandoned'
  | 'terminated_policy_block'
  | 'terminated_confirmation_required';
export type FlowPlanStepStatus =
  | 'not_started'
  | 'in_progress'
  | 'completed'
  | 'blocked'
  | 'failed'
  | 'refused'
  | 'abandoned';

export interface FlowPolicyDecision {
  decision?: string | null;
  policy_id?: string | null;
  trace_id?: string | null;
  rationale?: string | null;
  confidence?: number | null;
}

export interface FlowToolMeta {
  name?: string | null;
  action_index?: number | null;
  status?: string | null;
  latency_ms?: number | null;
  page_before_url?: string | null;
  page_after_url?: string | null;
  observation_before_hash?: string | null;
  observation_after_hash?: string | null;
}

export interface FlowVersionMeta {
  persona_before?: number | null;
  persona_after?: number | null;
  task_before?: number | null;
  task_after?: number | null;
}

export interface FlowErrorMeta {
  code?: string | null;
  message?: string | null;
}

export interface FlowEvent {
  type: 'flow_event';
  test_id?: string | null;
  run_id: string;
  persona?: string | null;
  site?: string | null;
  event_id: string;
  ts: string;
  phase: FlowPhase;
  phase_status: FlowPhaseStatus;
  step_id?: string | null;
  step_order?: number | null;
  plan_revision?: number | null;
  plan_step_status?: FlowPlanStepStatus | string | null;
  run_status?: FlowRunStatus | string | null;
  summary?: string | null;
  policy?: FlowPolicyDecision | null;
  tool?: FlowToolMeta | null;
  versions?: FlowVersionMeta | null;
  error?: FlowErrorMeta | null;
  evidence_bundle_id?: string | null;
}

export interface PersistedFlowRun {
  run_id: string;
  test_id?: string | null;
  persona?: string | null;
  site?: string | null;
  goal?: string | null;
  plan_id?: string | null;
  plan_revision?: number | null;
  current_step_id?: string | null;
  status?: FlowRunStatus | string | null;
  persona_version?: number | null;
  task_version?: number | null;
  terminal_reason?: string | null;
  policy_trace_id?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface PersistedFlowStep {
  run_id: string;
  step_id: string;
  step_order?: number | null;
  step_text?: string | null;
  status?: FlowPlanStepStatus | string | null;
  summary?: string | null;
  policy_id?: string | null;
  safety_decision?: string | null;
  policy_trace_id?: string | null;
  updated_at?: string | null;
}

export interface PersistedFlowRunState {
  run: PersistedFlowRun;
  steps: PersistedFlowStep[];
  resumable: boolean;
}

export interface FlowRunsResponse {
  test_id: string;
  runs: PersistedFlowRunState[];
}

export interface EvaluationMetrics {
  completion_rate: number;
  issue_detection_rate: number;
  behavioral_diversity: number;
  metric_consistency: number;
  persona_distinctiveness: number;
}

export interface TestComplete {
  type: 'test_complete';
  test_id: string;
  stopped?: boolean;
  error?: string;
  target_results: Record<string, TestTargetResult>;
  root_causes: RootCause[];
  agent_results: TestCompleteAgentResult[];
  evaluation?: EvaluationMetrics | null;
  summary?: string | null;
}

export interface AlertSent {
  type: 'alert_sent';
  channel: string;
  severity: string;
  team: string;
  timestamp: number;
}

export type WebSocketMessage = AgentUpdate | TestComplete | AlertSent | FlowEvent;

// ============================================
// Fix Proposal Types
// ============================================

export interface CodeFix {
  file_path: string;
  language: string;
  code_before: string;
  code_after: string;
  explanation: string;
}

export interface FixProposal {
  proposal_id: string;
  test_id: string;
  issue_id: string;
  issue_text: string;
  severity: Severity;
  affected_component: string;
  code_fixes: CodeFix[];
  verification_steps: string[];
  github_issue_url?: string | null;
  github_pr_url?: string | null;
  created_at: string;
}

// ============================================
// CI/CD Types (Sprint 2+)
// ============================================

export type CIRunStatus = 'queued' | 'cloning' | 'building' | 'serving' | 'testing' | 'completed' | 'failed';
export type CIPipelinePhase = 'idle' | 'queued' | 'cloning' | 'building' | 'serving' | 'testing' | 'completed' | 'failed';

export interface Project {
  id: string;
  name: string;
  github_repo: string;
  target_path: string;
  target_paths?: string[] | null;
  targets?: TestTarget[] | null;
  control_target_id?: string | null;
  build_command?: string | null;
  start_command?: string | null;
  enabled_persona_ids?: string[] | null;
  trigger_on_push: boolean;
  trigger_on_pr: boolean;
  trigger_on_release: boolean;
  trigger_branches?: string[] | null;
  created_at?: string;
}

export interface CIRun {
  id: string;
  project_id: string;
  test_id?: string | null;
  github_event?: string | null;
  github_ref?: string | null;
  github_sha?: string | null;
  github_pr_number?: number | null;
  status: CIRunStatus;
  build_log?: string | null;
  target_results?: Record<string, TestTargetResult> | null;
  control_target_id?: string | null;
  root_causes?: RootCause[] | null;
  agent_results?: TestCompleteAgentResult[] | null;
  started_at?: string | null;
  completed_at?: string | null;
  error_message?: string | null;
}

export interface UserInfo {
  id: string;
  github_username: string;
  github_avatar_url?: string | null;
  email?: string | null;
}

// ============================================
// Investigation Review Types
// ============================================

export interface TracerReport {
  tracer_name: string;
  file_path: string | null;
  line_number: number | null;
  code_snippet: string | null;
  confidence: number;
  explanation: string;
}

export interface CodeFixDiff {
  file_path: string;
  language: string;
  code_before: string;
  code_after: string;
  explanation: string;
}

export type ReviewStatus = 'pending' | 'accepted' | 'refused' | 'regression_running' | 'merged';

export interface IssueReviewData {
  proposal_id: string;
  issue_id: string;
  issue_text: string;
  severity: string;
  category: string;
  tracer_reports: TracerReport[];
  code_fixes: CodeFixDiff[];
  screenshots: string[];
  reproduction_steps: string[];
  status: ReviewStatus;
}
