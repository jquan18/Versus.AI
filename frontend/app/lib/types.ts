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
export type Site = 'deriv' | 'competitor';

export interface TestConfig {
  deriv_url: string;
  competitor_url: string;
  network_profile: NetworkProfile;
  device_profile?: DeviceProfile;
  enabled_persona_ids: string[];
  ai_instruction?: string;
  user_id?: string;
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
  deriv_completion_rate: number;
  competitor_completion_rate: number;
  root_causes: RootCause[];
  agent_results: TestCompleteAgentResult[];
  evaluation?: EvaluationMetrics | null;
}

export type WebSocketMessage = AgentUpdate | TestComplete;
