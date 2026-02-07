import { API_BASE_URL } from './constants';
import type { 
  Persona, 
  TestConfig, 
  TestStatusData, 
  StartTestResponse,
  StopTestResponse 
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
  const response = await fetch(`${API_BASE_URL}/api/personas`);
  return handleResponse<Persona[]>(response);
}

/**
 * Toggle a persona's enabled status
 */
export async function togglePersona(id: string, enabled: boolean): Promise<Persona> {
  const response = await fetch(`${API_BASE_URL}/api/personas/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enabled }),
  });
  return handleResponse<Persona>(response);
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

// ============================================
// API Client Object
// ============================================

export const apiClient = {
  getPersonas: fetchPersonas,
  togglePersona,
  startTest,
  stopTest,
};

// ============================================
// Re-export types for convenience
// ============================================
export type { APIError };
