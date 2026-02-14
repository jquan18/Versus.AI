import { API_BASE_URL } from './constants';
import type {
  Persona,
  TestConfig,
  TestStatusData,
  StartTestResponse,
  StopTestResponse,
  FlowRunsResponse,
} from './types';

// ============================================
// Error Handling
// ============================================

class APIError extends Error {
  constructor(
    message: string,
    public statusCode?: number,
    public responseData?: unknown
  ) {
    super(message);
    this.name = 'APIError';
  }
}

async function handleResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const errorData = await response.json().catch(() => null);
    throw new APIError(
      errorData?.message || `HTTP error! status: ${response.status}`,
      response.status,
      errorData
    );
  }
  return response.json();
}

// ============================================
// Personas API
// ============================================

/**
 * Fetch all personas from the API
 */
export async function fetchPersonas(): Promise<Persona[]> {
  try {
    const url = `${API_BASE_URL}/api/personas`;
    const response = await fetch(url, { cache: 'no-store' });
    return handleResponse<Persona[]>(response);
  } catch (error) {
    console.error('[API] fetchPersonas - Fetch failed:', error);
    console.error('[API] API_BASE_URL:', API_BASE_URL);
    throw new APIError(
      `Failed to connect to backend: ${error instanceof Error ? error.message : String(error)}. Check if backend is running on ${API_BASE_URL}`,
      0,
      { originalError: error }
    );
  }
}

/**
 * Toggle a persona's enabled status
 */
export async function togglePersona(id: string, enabled: boolean): Promise<Persona> {
  try {
    const url = `${API_BASE_URL}/api/personas/${id}`;
    console.log('[API] togglePersona - URL:', url, 'enabled:', enabled);

    const response = await fetch(url, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled }),
      cache: 'no-store',
    });

    console.log('[API] togglePersona - Response status:', response.status);
    return handleResponse<Persona>(response);
  } catch (error) {
    console.error('[API] togglePersona - Fetch failed:', error);
    console.error('[API] API_BASE_URL:', API_BASE_URL);
    throw new APIError(
      `Failed to connect to backend: ${error instanceof Error ? error.message : String(error)}. Check if backend is running on ${API_BASE_URL}`,
      0,
      { originalError: error }
    );
  }
}

/**
 * Create a new custom persona
 */
export async function createPersona(persona: Omit<Persona, 'id'>): Promise<Persona> {
  const response = await fetch(`${API_BASE_URL}/api/personas`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(persona),
  });
  return handleResponse<Persona>(response);
}

/**
 * Delete a custom persona
 */
export async function deletePersona(id: string): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/personas/${id}`, {
    method: 'DELETE',
  });
  await handleResponse<void>(response);
}

// ============================================
// Tests API
// ============================================

/**
 * Start a new competitive test
 */
export async function startTest(config: TestConfig): Promise<StartTestResponse> {
  const response = await fetch(`${API_BASE_URL}/api/tests/start`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  });
  return handleResponse<StartTestResponse>(response);
}

/**
 * Get the status of a running or completed test
 */
export async function getTestStatus(testId: string): Promise<TestStatusData> {
  const response = await fetch(`${API_BASE_URL}/api/tests/${testId}/status`);
  return handleResponse<TestStatusData>(response);
}

/**
 * Stop a running test
 */
export async function stopTest(testId: string): Promise<StopTestResponse> {
  const response = await fetch(`${API_BASE_URL}/api/tests/${testId}/stop`, {
    method: 'POST',
  });
  return handleResponse<StopTestResponse>(response);
}

/**
 * Get complete test results (available after test completes/stops/fails).
 * Used as a polling fallback when WebSocket misses the test_complete message.
 */
export async function getTestResults(testId: string): Promise<Record<string, unknown>> {
  const response = await fetch(`${API_BASE_URL}/api/tests/${testId}/results`, {
    cache: 'no-store',
  });
  return handleResponse<Record<string, unknown>>(response);
}

/**
 * Get persisted flow runtime state for all runs in a test.
 */
export async function getFlowRuns(testId: string): Promise<FlowRunsResponse> {
  const response = await fetch(`${API_BASE_URL}/api/tests/${testId}/flow-runs`, {
    cache: 'no-store',
  });
  return handleResponse<FlowRunsResponse>(response);
}

// ============================================
// Population Engine API
// ============================================

/**
 * Generate diverse personas from a demographic specification
 */
export async function generatePersonas(
  demographicSpec: string,
  n: number = 7,
  useLlm: boolean = false
): Promise<Persona[]> {
  const params = new URLSearchParams({
    demographic_spec: demographicSpec,
    n: String(n),
    use_llm: String(useLlm),
  });
  const response = await fetch(
    `${API_BASE_URL}/api/personas/generate?${params}`,
    { method: 'POST' }
  );
  return handleResponse<Persona[]>(response);
}

/**
 * Save user-confirmed generated personas to Supabase
 */
export async function saveGeneratedPersonas(personas: Persona[]): Promise<Persona[]> {
  const response = await fetch(`${API_BASE_URL}/api/personas/save-generated`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ personas }),
  });
  return handleResponse<Persona[]>(response);
}

// ============================================
// API Client Object
// ============================================

export const apiClient = {
  getPersonas: fetchPersonas,
  togglePersona,
  startTest,
  getTestStatus,
  getTestResults,
  stopTest,
  getFlowRuns,
  generatePersonas,
  saveGeneratedPersonas,
};

// ============================================
// CI/CD API (Sprint 2+)
// ============================================

export async function getCurrentUser() {
  const response = await fetch(`${API_BASE_URL}/api/auth/me`, { credentials: 'include' });
  return handleResponse<import('./types').UserInfo>(response);
}

export async function getProjects() {
  try {
    const response = await fetch(`${API_BASE_URL}/api/projects`, { credentials: 'include' });
    return handleResponse<import('./types').Project[]>(response);
  } catch {
    // Backend unreachable — return empty list so dashboard still loads
    return [] as import('./types').Project[];
  }
}

export async function createProject(data: {
  github_repo: string;
  target_path?: string;
  target_paths?: string[];
  name?: string;
  targets?: import('./types').TestTarget[];
  control_target_id?: string;
  enabled_persona_ids?: string[];
}) {
  const response = await fetch(`${API_BASE_URL}/api/projects`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(data),
  });
  return handleResponse<import('./types').Project>(response);
}

export async function updateProject(
  projectId: string,
  data: {
    name?: string;
    target_path?: string;
    targets?: import('./types').TestTarget[];
    control_target_id?: string;
    build_command?: string;
    start_command?: string;
    enabled_persona_ids?: string[];
    trigger_on_push?: boolean;
    trigger_on_pr?: boolean;
    trigger_on_release?: boolean;
    trigger_branches?: string[];
  }
) {
  const response = await fetch(`${API_BASE_URL}/api/projects/${projectId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(data),
  });
  return handleResponse<import('./types').Project>(response);
}

export async function getProjectRuns(projectId: string, limit = 20) {
  const response = await fetch(
    `${API_BASE_URL}/api/projects/${projectId}/runs?limit=${limit}`,
    { credentials: 'include' },
  );
  return handleResponse<import('./types').CIRun[]>(response);
}

export async function getProjectBranches(projectId: string) {
  const response = await fetch(
    `${API_BASE_URL}/api/projects/${projectId}/branches`,
    { credentials: 'include' },
  );
  return handleResponse<{ project_id: string; branches: { name: string; sha?: string }[] }>(response);
}

export async function getCIRunResults(projectId: string, runId: string) {
  const response = await fetch(
    `${API_BASE_URL}/api/projects/${projectId}/runs/${runId}`,
    { credentials: 'include' },
  );
  return handleResponse<import('./types').CIRun>(response);
}

export async function triggerCITest(
  projectId: string,
  ref: string = 'master',
  options?: {
    targets?: import('./types').TestTarget[];
    target_paths?: string[];
    control_target_id?: string;
    enabled_persona_ids?: string[];
  }
) {
  const response = await fetch(
    `${API_BASE_URL}/api/projects/${projectId}/trigger`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify({
        ref,
        targets: options?.targets,
        target_paths: options?.target_paths,
        control_target_id: options?.control_target_id,
        enabled_persona_ids: options?.enabled_persona_ids,
      }),
    },
  );
  return handleResponse<import('./types').CIRun>(response);
}

// ============================================
// Re-export types for convenience
// ============================================
export type { APIError };
