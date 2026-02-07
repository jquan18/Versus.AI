'use client';

import { useState, useEffect, useRef } from 'react';
import { apiClient } from '@/app/lib/api';
import { WS_URL } from '@/app/lib/constants';
import type { Persona, AgentUpdate, TestConfig } from '@/app/lib/types';

export default function Dashboard() {
  const [personas, setPersonas] = useState<Persona[]>([]);
  const [agentUpdates, setAgentUpdates] = useState<Record<string, AgentUpdate>>({});
  const [testRunning, setTestRunning] = useState(false);
  const [testId, setTestId] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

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
          const key = `${update.persona}-${update.site}`;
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
            {enabledPersonas.map(persona => (
              <>
                {/* Deriv */}
                <div key={`${persona.id}-deriv`} className="bg-slate-800 rounded-lg p-4">
                  <h3 className="text-xl font-semibold mb-2">
                    {persona.icon} {persona.name} - Deriv
                  </h3>
                  {agentUpdates[`${persona.name}-${derivUrl}`] ? (
                    <AgentView update={agentUpdates[`${persona.name}-${derivUrl}`]} />
                  ) : (
                    <div className="text-slate-400 text-center py-8">Waiting for updates...</div>
                  )}
                </div>

                {/* Competitor */}
                <div key={`${persona.id}-competitor`} className="bg-slate-800 rounded-lg p-4">
                  <h3 className="text-xl font-semibold mb-2">
                    {persona.icon} {persona.name} - Competitor
                  </h3>
                  {agentUpdates[`${persona.name}-${competitorUrl}`] ? (
                    <AgentView update={agentUpdates[`${persona.name}-${competitorUrl}`]} />
                  ) : (
                    <div className="text-slate-400 text-center py-8">Waiting for updates...</div>
                  )}
                </div>
              </>
            ))}
          </div>
        )}

        {!testRunning && Object.keys(agentUpdates).length === 0 && (
          <div className="text-center text-slate-400 py-16">
            <p className="text-xl">Configure your test and click "Start Test" to begin</p>
          </div>
        )}
      </div>
    </div>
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
