'use client';

import { useState, useEffect, useRef } from 'react';
import { apiClient } from '@/app/lib/api';
import { WS_URL } from '@/app/lib/constants';
import type { Persona, AgentUpdate, TestConfig, AgentThoughtEntry } from '@/app/lib/types';

/** Strip trailing slashes so keys match regardless of Pydantic HttpUrl normalization */
function normalizeUrl(url: string): string {
  return url.replace(/\/+$/, '');
}

export default function Dashboard() {
  const [personas, setPersonas] = useState<Persona[]>([]);
  const [agentUpdates, setAgentUpdates] = useState<Record<string, AgentUpdate>>({});
  const [testRunning, setTestRunning] = useState(false);
  const [testId, setTestId] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  // Accumulate per-step screenshots across WebSocket updates
  // Key: agentKey (persona-site), Value: Map of stepNumber -> screenshot
  const screenshotMapRef = useRef<Record<string, Record<number, string>>>({});

  // URLs
  const [derivUrl, setDerivUrl] = useState('https://deriv.com/signup');
  const [competitorUrl, setCompetitorUrl] = useState('https://plus500.com/signup');
  const [networkProfile, setNetworkProfile] = useState<'4G' | '3G' | 'Slow3G'>('4G');

  // Load personas on mount
  useEffect(() => {
    loadPersonas();
  }, []);

  // WebSocket connection
  useEffect(() => {
    const ws = new WebSocket(WS_URL);

    ws.onopen = () => {
      console.log('WebSocket connected');
    };

    ws.onmessage = (event) => {
      try {
        const message = JSON.parse(event.data);
        if (message.type === 'agent_update') {
          const update = message as AgentUpdate;
          const key = `${update.persona}-${normalizeUrl(update.site)}`;

          // Accumulate screenshot for this step
          if (update.screenshot) {
            if (!screenshotMapRef.current[key]) {
              screenshotMapRef.current[key] = {};
            }
            screenshotMapRef.current[key][update.step_number] = update.screenshot;
          }

          setAgentUpdates(prev => ({ ...prev, [key]: update }));
        } else if (message.type === 'test_complete') {
          setTestRunning(false);
        }
      } catch (e) {
        console.error('Failed to parse WebSocket message:', e);
      }
    };

    ws.onerror = (error) => {
      console.error('WebSocket error:', error);
    };

    ws.onclose = () => {
      console.log('WebSocket disconnected');
    };

    wsRef.current = ws;

    return () => {
      ws.close();
    };
  }, []);

  const loadPersonas = async () => {
    try {
      const data = await apiClient.getPersonas();
      setPersonas(data);
    } catch (error) {
      console.error('Failed to load personas:', error);
    }
  };

  const togglePersona = async (id: string, enabled: boolean) => {
    try {
      const updated = await apiClient.togglePersona(id, enabled);
      setPersonas(prev => prev.map(p => p.id === id ? updated : p));
    } catch (error) {
      console.error('Failed to toggle persona:', error);
    }
  };

  const startTest = async () => {
    const enabledPersonaIds = personas.filter(p => p.enabled).map(p => p.id);

    if (enabledPersonaIds.length === 0) {
      alert('Please enable at least one persona');
      return;
    }

    const config: TestConfig = {
      deriv_url: derivUrl,
      competitor_url: competitorUrl,
      network_profile: networkProfile,
      enabled_persona_ids: enabledPersonaIds
    };

    try {
      const result = await apiClient.startTest(config);
      setTestId(result.test_id);
      setTestRunning(true);
      setAgentUpdates({});
      screenshotMapRef.current = {};
    } catch (error) {
      console.error('Failed to start test:', error);
      alert('Failed to start test');
    }
  };

  const stopTest = async () => {
    if (!testId) return;

    try {
      await apiClient.stopTest(testId);
      setTestRunning(false);
    } catch (error) {
      console.error('Failed to stop test:', error);
    }
  };

  const enabledPersonas = personas.filter(p => p.enabled);

  // Log viewer modal state
  const [logModalOpen, setLogModalOpen] = useState(false);
  const [logModalTitle, setLogModalTitle] = useState('');
  const [logModalEntries, setLogModalEntries] = useState<AgentThoughtEntry[]>([]);

  const openLogModal = (personaName: string, siteLabel: string, key: string) => {
    const update = agentUpdates[key];
    if (update && update.thought_history && update.thought_history.length > 0) {
      // Merge accumulated screenshots into thought_history entries
      const screenshots = screenshotMapRef.current[key] || {};
      const enrichedHistory = update.thought_history.map(entry => ({
        ...entry,
        screenshot: screenshots[entry.step_number] || entry.screenshot || '',
      }));
      setLogModalTitle(`${personaName} - ${siteLabel}`);
      setLogModalEntries(enrichedHistory);
      setLogModalOpen(true);
    }
  };

  return (
    <div className="min-h-screen bg-slate-900 text-white p-8">
      <div className="max-w-7xl mx-auto">
        <h1 className="text-4xl font-bold mb-8">Versus.AI Dashboard</h1>

        {/* Test Controls */}
        <div className="bg-slate-800 rounded-lg p-6 mb-8">
          <h2 className="text-2xl font-semibold mb-4">Test Configuration</h2>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
            <div>
              <label className="block text-sm font-medium mb-2">Deriv URL</label>
              <input
                type="text"
                value={derivUrl}
                onChange={(e) => setDerivUrl(e.target.value)}
                className="w-full px-4 py-2 bg-slate-700 rounded border border-slate-600 focus:outline-none focus:border-purple-500"
                disabled={testRunning}
              />
            </div>

            <div>
              <label className="block text-sm font-medium mb-2">Competitor URL</label>
              <input
                type="text"
                value={competitorUrl}
                onChange={(e) => setCompetitorUrl(e.target.value)}
                className="w-full px-4 py-2 bg-slate-700 rounded border border-slate-600 focus:outline-none focus:border-purple-500"
                disabled={testRunning}
              />
            </div>
          </div>

          <div className="mb-4">
            <label className="block text-sm font-medium mb-2">Network Profile</label>
            <select
              value={networkProfile}
              onChange={(e) => setNetworkProfile(e.target.value as any)}
              className="px-4 py-2 bg-slate-700 rounded border border-slate-600 focus:outline-none focus:border-purple-500"
              disabled={testRunning}
            >
              <option value="4G">4G (4 Mbps)</option>
              <option value="3G">3G (1.6 Mbps)</option>
              <option value="Slow3G">Slow 3G (500 Kbps)</option>
            </select>
          </div>

          <div className="mb-6">
            <h3 className="text-lg font-medium mb-3">Select Personas</h3>
            <div className="flex gap-4">
              {personas.map(persona => (
                <label key={persona.id} className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={persona.enabled}
                    onChange={(e) => togglePersona(persona.id, e.target.checked)}
                    disabled={testRunning}
                    className="w-5 h-5"
                  />
                  <span>{persona.icon} {persona.name}</span>
                </label>
              ))}
            </div>
          </div>

          <button
            onClick={testRunning ? stopTest : startTest}
            className={`px-6 py-3 rounded-lg font-semibold ${
              testRunning
                ? 'bg-red-600 hover:bg-red-700'
                : 'bg-purple-600 hover:bg-purple-700'
            } transition-colors`}
          >
            {testRunning ? 'Stop Test' : 'Start Test'}
          </button>
        </div>

        {/* Agent Views */}
        {testRunning && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {enabledPersonas.flatMap(persona => {
              const derivKey = `${persona.name}-${normalizeUrl(derivUrl)}`;
              const competitorKey = `${persona.name}-${normalizeUrl(competitorUrl)}`;
              return [
                <div key={`${persona.id}-deriv`} className="bg-slate-800 rounded-lg p-4">
                  <div className="flex items-center justify-between mb-2">
                    <h3 className="text-xl font-semibold">
                      {persona.icon} {persona.name} - Deriv
                    </h3>
                    {agentUpdates[derivKey]?.thought_history?.length > 0 && (
                      <button
                        onClick={() => openLogModal(persona.name, 'Deriv', derivKey)}
                        className="px-3 py-1.5 text-xs font-medium bg-indigo-600 hover:bg-indigo-700 rounded-md transition-colors flex items-center gap-1.5"
                        title="View agent thought history"
                      >
                        <svg xmlns="http://www.w3.org/2000/svg" className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                          <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                        </svg>
                        View Logs
                      </button>
                    )}
                  </div>
                  {agentUpdates[derivKey] ? (
                    <AgentView update={agentUpdates[derivKey]} />
                  ) : (
                    <div className="text-slate-400 text-center py-8">Waiting for updates...</div>
                  )}
                </div>,

                <div key={`${persona.id}-competitor`} className="bg-slate-800 rounded-lg p-4">
                  <div className="flex items-center justify-between mb-2">
                    <h3 className="text-xl font-semibold">
                      {persona.icon} {persona.name} - Competitor
                    </h3>
                    {agentUpdates[competitorKey]?.thought_history?.length > 0 && (
                      <button
                        onClick={() => openLogModal(persona.name, 'Competitor', competitorKey)}
                        className="px-3 py-1.5 text-xs font-medium bg-indigo-600 hover:bg-indigo-700 rounded-md transition-colors flex items-center gap-1.5"
                        title="View agent thought history"
                      >
                        <svg xmlns="http://www.w3.org/2000/svg" className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                          <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                        </svg>
                        View Logs
                      </button>
                    )}
                  </div>
                  {agentUpdates[competitorKey] ? (
                    <AgentView update={agentUpdates[competitorKey]} />
                  ) : (
                    <div className="text-slate-400 text-center py-8">Waiting for updates...</div>
                  )}
                </div>
              ];
            })}
          </div>
        )}

        {!testRunning && Object.keys(agentUpdates).length === 0 && (
          <div className="text-center text-slate-400 py-16">
            <p className="text-xl">Configure your test and click "Start Test" to begin</p>
          </div>
        )}
      </div>
      {/* Thought History Log Modal */}
      {logModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
          <div className="bg-slate-800 rounded-xl shadow-2xl w-full max-w-3xl max-h-[85vh] flex flex-col border border-slate-700">
            {/* Modal Header */}
            <div className="flex items-center justify-between px-6 py-4 border-b border-slate-700">
              <h2 className="text-lg font-semibold text-white flex items-center gap-2">
                <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 text-indigo-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>
                Thought History — {logModalTitle}
              </h2>
              <button
                onClick={() => setLogModalOpen(false)}
                className="text-slate-400 hover:text-white transition-colors p-1"
              >
                <svg xmlns="http://www.w3.org/2000/svg" className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>

            {/* Modal Body */}
            <div className="overflow-y-auto flex-1 px-6 py-4 space-y-3">
              {logModalEntries.length === 0 ? (
                <div className="text-slate-400 text-center py-8">No thought history recorded yet.</div>
              ) : (
                logModalEntries.map((entry, idx) => (
                  <div key={idx} className="bg-slate-900 rounded-lg p-4 border border-slate-700">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-xs font-bold text-indigo-400">Step {entry.step_number}</span>
                      <span className="text-xs text-slate-500">{new Date(entry.timestamp).toLocaleTimeString()}</span>
                    </div>
                    <div className="text-xs text-slate-500 mb-2 truncate">{entry.current_url}</div>

                    {entry.screenshot && (
                      <div className="mb-3">
                        <img
                          src={entry.screenshot}
                          alt={`Step ${entry.step_number} screenshot`}
                          className="w-full rounded border border-slate-700"
                        />
                      </div>
                    )}

                    {entry.evaluation && (
                      <div className="mb-1.5">
                        <span className="text-xs font-semibold text-yellow-400">❔ Eval: </span>
                        <span className="text-xs text-slate-300">{entry.evaluation}</span>
                      </div>
                    )}
                    {entry.thought && (
                      <div className="mb-1.5">
                        <span className="text-xs font-semibold text-purple-400">💭 Thought: </span>
                        <span className="text-xs text-slate-300">{entry.thought}</span>
                      </div>
                    )}
                    {entry.memory && (
                      <div className="mb-1.5">
                        <span className="text-xs font-semibold text-blue-400">🧠 Memory: </span>
                        <span className="text-xs text-slate-300">{entry.memory}</span>
                      </div>
                    )}
                    {entry.next_goal && (
                      <div className="mb-1.5">
                        <span className="text-xs font-semibold text-green-400">🎯 Next Goal: </span>
                        <span className="text-xs text-slate-300">{entry.next_goal}</span>
                      </div>
                    )}
                    {entry.action && (
                      <div className="mb-1.5">
                        <span className="text-xs font-semibold text-cyan-400">▶️ Action: </span>
                        <span className="text-xs text-slate-300 font-mono">{entry.action}</span>
                      </div>
                    )}

                    <div className="flex items-center gap-3 mt-2 pt-2 border-t border-slate-700">
                      <span className="text-xs text-slate-400">Metric: {entry.metric_value}/10</span>
                      {entry.issue_detected && (
                        <span className="text-xs text-red-400">⚠ {entry.issue_detected}</span>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>

            {/* Modal Footer */}
            <div className="px-6 py-3 border-t border-slate-700 flex justify-between items-center">
              <span className="text-xs text-slate-500">{logModalEntries.length} steps recorded</span>
              <button
                onClick={() => setLogModalOpen(false)}
                className="px-4 py-2 text-sm font-medium bg-slate-700 hover:bg-slate-600 rounded-md transition-colors"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}    </div>
  );
}

function AgentView({ update }: { update: AgentUpdate }) {
  return (
    <div>
      <div className="mb-3">
        <div className="text-sm text-slate-400 mb-1">Step {update.step_number}</div>
        <div className="text-sm text-slate-400 truncate">{update.current_url}</div>
      </div>

      {update.screenshot && (
        <div className="mb-3">
          <img
            src={update.screenshot}
            alt="Agent screenshot"
            className="w-full rounded border border-slate-700"
          />
        </div>
      )}

      <div className="bg-slate-700 rounded p-3 mb-3">
        <div className="text-sm font-medium text-purple-300 mb-1">Thought:</div>
        <div className="text-sm">{update.thought}</div>
      </div>

      <div className="flex items-center gap-4">
        <div className="flex-1">
          <div className="text-sm text-slate-400 mb-1">{update.metric_name}</div>
          <div className="flex items-center gap-2">
            <div className="flex-1 bg-slate-700 rounded-full h-2">
              <div
                className={`h-2 rounded-full ${
                  update.metric_value >= 7 ? 'bg-red-500' :
                  update.metric_value >= 4 ? 'bg-yellow-500' :
                  'bg-blue-500'
                }`}
                style={{ width: `${update.metric_value * 10}%` }}
              />
            </div>
            <span className="text-sm font-medium">{update.metric_value}/10</span>
          </div>
        </div>
      </div>

      {update.issue_detected && (
        <div className="mt-3 bg-red-900/30 border border-red-700 rounded p-3">
          <div className="text-sm font-medium text-red-300">Issue Detected:</div>
          <div className="text-sm text-red-200">{update.issue_detected}</div>
        </div>
      )}
    </div>
  );
}
