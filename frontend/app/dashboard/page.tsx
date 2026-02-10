'use client';

import React, { useState, useEffect, useRef } from 'react';
import { apiClient } from '@/app/lib/api';
import { WS_URL, NETWORK_PROFILES, DEVICE_PROFILES } from '@/app/lib/constants';
import type { Persona, AgentUpdate, TestConfig, AgentThoughtEntry, EmotionalState } from '@/app/lib/types';

/** Strip trailing slashes so keys match regardless of Pydantic HttpUrl normalization */
function normalizeUrl(url: string): string {
  return url.replace(/\/+$/, '');
}

// ============================================
// Preset AI Instructions
// ============================================
const AI_INSTRUCTION_PRESETS = [
  {
    label: 'Signup Flow',
    value: 'Complete the signup/registration process on the website',
    icon: '/icons/sign-up.png',
  },
  {
    label: 'Browse & Evaluate',
    value: 'Browse the website and evaluate the overall user experience, navigation, and content quality without registering',
    icon: '/icons/search-product.png',
  },
  {
    label: 'Login Flow',
    value: 'Attempt to find and navigate the login flow, evaluate the login page UX',
    icon: '/icons/login.png',
  },
  {
    label: 'Pricing Check',
    value: 'Find and evaluate the pricing page, compare plan options and clarity of pricing information',
    icon: '/icons/best-price.png',
  },
  {
    label: 'Custom',
    value: '',
    icon: '/icons/hand.png',
  },
];

// ============================================
// Emotional State Visual Config
// ============================================
const EMOTIONAL_STATE_CONFIG: Record<string, {
  label: string;
  color: string;
  bgColor: string;
  borderColor: string;
  glowColor: string;
  icon: string;
  pulse: boolean;
}> = {
  calm: {
    label: 'Calm',
    color: 'text-emerald-400',
    bgColor: 'bg-emerald-400/10',
    borderColor: 'border-emerald-400/20',
    glowColor: 'rgba(52,211,153,0)',
    icon: '\u25CF',
    pulse: false,
  },
  uneasy: {
    label: 'Uneasy',
    color: 'text-yellow-400',
    bgColor: 'bg-yellow-400/10',
    borderColor: 'border-yellow-400/20',
    glowColor: 'rgba(250,204,21,0)',
    icon: '\u25B2',
    pulse: false,
  },
  frustrated: {
    label: 'Frustrated',
    color: 'text-orange-400',
    bgColor: 'bg-orange-400/10',
    borderColor: 'border-orange-400/20',
    glowColor: 'rgba(251,146,60,0)',
    icon: '\u26A0',
    pulse: false,
  },
  distressed: {
    label: 'Distressed',
    color: 'text-red-400',
    bgColor: 'bg-red-400/10',
    borderColor: 'border-red-400/20',
    glowColor: 'rgba(248,113,113,0.3)',
    icon: '\u2716',
    pulse: true,
  },
  breaking: {
    label: 'Breaking',
    color: 'text-red-500',
    bgColor: 'bg-red-500/15',
    borderColor: 'border-red-500/30',
    glowColor: 'rgba(239,68,68,0.5)',
    icon: '\uD83D\uDD25',
    pulse: true,
  },
};

export default function Dashboard() {
  const [personas, setPersonas] = useState<Persona[]>([]);
  const [agentUpdates, setAgentUpdates] = useState<Record<string, AgentUpdate>>({});
  const [testRunning, setTestRunning] = useState(false);
  const [testStopping, setTestStopping] = useState(false);
  const [testId, setTestId] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const [wsConnected, setWsConnected] = useState(false);

  // Accumulate per-step screenshots across WebSocket updates
  const screenshotMapRef = useRef<Record<string, Record<number, string>>>({});

  // Track previous emotional state per agent key (for transition animations)
  const prevEmotionalStatesRef = useRef<Record<string, string>>({});
  // Accumulate emotional_state per step per agent (for modal timeline fallback)
  const emotionalTimelineRef = useRef<Record<string, Record<number, string>>>({});

  // URLs
  const [derivUrl, setDerivUrl] = useState('https://deriv.com/signup');
  const [competitorUrl, setCompetitorUrl] = useState('https://my.exness.com/accounts/sign-up');
  const [networkProfile, setNetworkProfile] = useState<'4G' | '3G' | 'Slow3G' | 'NoThrottle'>('4G');
  const [deviceProfile, setDeviceProfile] = useState<'Mobile' | 'Desktop'>('Mobile');

  // AI Instruction
  const [selectedPreset, setSelectedPreset] = useState(0); // index into presets
  const [aiInstruction, setAiInstruction] = useState(AI_INSTRUCTION_PRESETS[0].value);

  // Load personas on mount
  useEffect(() => {
    loadPersonas();
  }, []);

  // WebSocket connection
  useEffect(() => {
    const ws = new WebSocket(WS_URL);

    ws.onopen = () => {
      console.log('WebSocket connected');
      setWsConnected(true);
    };

    ws.onmessage = (event) => {
      try {
        const message = JSON.parse(event.data);
        if (message.type === 'agent_update') {
          const update = message as AgentUpdate;
          const key = `${update.persona}-${normalizeUrl(update.site)}`;

          if (update.screenshot) {
            if (!screenshotMapRef.current[key]) {
              screenshotMapRef.current[key] = {};
            }
            screenshotMapRef.current[key][update.step_number] = update.screenshot;
          }

          // Track emotional state transitions for animation
          if (update.emotional_state) {
            // Accumulate in timeline
            if (!emotionalTimelineRef.current[key]) {
              emotionalTimelineRef.current[key] = {};
            }
            emotionalTimelineRef.current[key][update.step_number] = update.emotional_state;
          }

          setAgentUpdates(prev => {
            const prevUpdate = prev[key];
            const prevState = prevUpdate?.emotional_state;
            const newState = update.emotional_state;

            // Detect emotional state transition
            if (newState && prevState && newState !== prevState) {
              prevEmotionalStatesRef.current[key] = prevState;
              // Clear the previous state after animation duration (agent-key-scoped)
              const capturedKey = key;
              setTimeout(() => {
                prevEmotionalStatesRef.current[capturedKey] = '';
              }, 800);
            }

            return { ...prev, [key]: update };
          });
        } else if (message.type === 'test_complete') {
          setTestRunning(false);
          setTestStopping(false);
        }
      } catch (e) {
        console.error('Failed to parse WebSocket message:', e);
      }
    };

    ws.onerror = () => setWsConnected(false);
    ws.onclose = () => setWsConnected(false);

    wsRef.current = ws;
    return () => { ws.close(); };
  }, []);

  const loadPersonas = async () => {
    try {
      const data = await apiClient.getPersonas();

      const resolvePersonaIcon = (p: Persona) => {
        if (!p) return p;
        // If already an image path, preserve it
        if (typeof p.icon === 'string' && (/\.(png|jpe?g|svg|webp)$/i.test(p.icon) || p.icon.startsWith('/icons/'))) {
          return p.icon.startsWith('/') ? p.icon : `/icons/${p.icon}`;
        }

        // Map known persona names to provided PNGs (case-insensitive)
        const nameKey = (p.name || '').toLowerCase();
        const ICON_MAP: Record<string, string> = {
          'margaret': '/icons/grandma.png',
          'alex': '/icons/teenage.png',
          'david': '/icons/tech.png',
        };
        if (ICON_MAP[nameKey]) return ICON_MAP[nameKey];

        // Fallback to original icon (emoji or text)
        return p.icon;
      };

      const mapped = data.map((p: Persona) => ({ ...p, icon: resolvePersonaIcon(p) }));
      setPersonas(mapped);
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

    if (!aiInstruction.trim()) {
      alert('Please provide an AI instruction');
      return;
    }

    const config: TestConfig = {
      deriv_url: derivUrl,
      competitor_url: competitorUrl,
      network_profile: networkProfile,
      device_profile: deviceProfile,
      enabled_persona_ids: enabledPersonaIds,
      ai_instruction: aiInstruction.trim(),
    };

    try {
      const result = await apiClient.startTest(config);
      setTestId(result.test_id);
      setTestRunning(true);
      setAgentUpdates({});
      screenshotMapRef.current = {};
      prevEmotionalStatesRef.current = {};
      emotionalTimelineRef.current = {};
    } catch (error) {
      console.error('Failed to start test:', error);
      alert('Failed to start test');
    }
  };

  const stopTest = async () => {
    if (!testId) return;
    try {
      setTestStopping(true);
      await apiClient.stopTest(testId);
      // Don't set testRunning=false here — wait for 'test_complete' WebSocket
      // message which arrives after summaries are generated for all agents
    } catch (error) {
      console.error('Failed to stop test:', error);
      setTestStopping(false);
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
      const screenshots = screenshotMapRef.current[key] || {};
      const emotionalTimeline = emotionalTimelineRef.current[key] || {};
      const enrichedHistory = update.thought_history.map(entry => ({
        ...entry,
        screenshot: screenshots[entry.step_number] || entry.screenshot || '',
        emotional_state: (entry.emotional_state || emotionalTimeline[entry.step_number] || null) as EmotionalState | null,
      }));
      setLogModalTitle(`${personaName} — ${siteLabel}`);
      setLogModalEntries(enrichedHistory);
      setLogModalOpen(true);
    }
  };

  const handlePresetSelect = (index: number) => {
    setSelectedPreset(index);
    if (AI_INSTRUCTION_PRESETS[index].value) {
      setAiInstruction(AI_INSTRUCTION_PRESETS[index].value);
    }
  };

  const enabledCount = personas.filter(p => p.enabled).length;
  const totalAgents = enabledCount * 2; // each persona × 2 sites

  return (
    <div className="min-h-screen aurora-bg text-white noise-overlay">
      {/* Top bar */}
      <header className="sticky top-0 z-40 border-b border-white/5 bg-black/40 backdrop-blur-xl">
        <div className="max-w-[1600px] mx-auto px-6 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-cyan-400 to-purple-600 flex items-center justify-center text-sm font-bold">V</div>
            <h1 className="text-lg font-semibold tracking-tight">Versus.AI</h1>
            <span className="text-xs text-white/40 hidden sm:inline">Dashboard</span>
          </div>
          <div className="flex items-center gap-3">
            <div className={`flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full ${wsConnected ? 'bg-emerald-500/10 text-emerald-400' : 'bg-red-500/10 text-red-400'}`}>
              <span className={`w-1.5 h-1.5 rounded-full ${wsConnected ? 'bg-emerald-400 animate-pulse' : 'bg-red-400'}`} />
              {wsConnected ? 'Connected' : 'Disconnected'}
            </div>
            {testRunning && (
              <div className={`flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full ${testStopping
                  ? 'bg-amber-500/10 text-amber-400'
                  : 'bg-purple-500/10 text-purple-400'
                }`}>
                <span className={`w-1.5 h-1.5 rounded-full animate-pulse ${testStopping ? 'bg-amber-400' : 'bg-purple-400'
                  }`} />
                {testStopping ? 'Generating Summary...' : 'Test Running'}
              </div>
            )}
          </div>
        </div>
      </header>

      <main className="max-w-[1600px] mx-auto px-6 py-8 space-y-6">
        {/* Section 1: Test Configuration */}
        <section className="glass rounded-2xl overflow-hidden">
          <div className="px-6 py-4 border-b border-white/5 flex items-center gap-2">
            <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 text-cyan-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.066 2.573c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.573 1.066c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.066-2.573c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
              <path strokeLinecap="round" strokeLinejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
            </svg>
            <h2 className="text-base font-semibold">Test Configuration</h2>
          </div>

          <div className="p-6 space-y-6">
            {/* URLs */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-white/60 uppercase tracking-wider">Target URL (Deriv)</label>
                <div className="relative">
                  <span className="absolute inset-y-0 left-3 flex items-center text-cyan-400/60">
                    <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M13.828 10.172a4 4 0 00-5.656 0l-4 4a4 4 0 105.656 5.656l1.102-1.101m-.758-4.899a4 4 0 005.656 0l4-4a4 4 0 00-5.656-5.656l-1.1 1.1" />
                    </svg>
                  </span>
                  <input
                    type="text"
                    value={derivUrl}
                    onChange={(e) => setDerivUrl(e.target.value)}
                    className="w-full pl-10 pr-4 py-2.5 bg-white/5 rounded-xl border border-white/10 text-sm focus:outline-none focus:border-cyan-400/50 focus:ring-1 focus:ring-cyan-400/20 transition-all placeholder:text-white/20"
                    placeholder="https://deriv.com/signup"
                    disabled={testRunning}
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-medium text-white/60 uppercase tracking-wider">Competitor URL</label>
                <div className="relative">
                  <span className="absolute inset-y-0 left-3 flex items-center text-purple-400/60">
                    <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M13.828 10.172a4 4 0 00-5.656 0l-4 4a4 4 0 105.656 5.656l1.102-1.101m-.758-4.899a4 4 0 005.656 0l4-4a4 4 0 00-5.656-5.656l-1.1 1.1" />
                    </svg>
                  </span>
                  <input
                    type="text"
                    value={competitorUrl}
                    onChange={(e) => setCompetitorUrl(e.target.value)}
                    className="w-full pl-10 pr-4 py-2.5 bg-white/5 rounded-xl border border-white/10 text-sm focus:outline-none focus:border-purple-400/50 focus:ring-1 focus:ring-purple-400/20 transition-all placeholder:text-white/20"
                    placeholder="https://my.exness.com/accounts/sign-up"
                    disabled={testRunning}
                  />
                </div>
              </div>
            </div>

            {/* Network Profile */}
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-white/60 uppercase tracking-wider">Network Profile</label>
              <div className="flex flex-wrap gap-2">
                {NETWORK_PROFILES.map((profile) => (
                  <button
                    key={profile.value}
                    onClick={() => setNetworkProfile(profile.value)}
                    disabled={testRunning}
                    className={`px-4 py-2 rounded-xl text-sm font-medium transition-all border ${networkProfile === profile.value
                        ? 'bg-cyan-400/10 border-cyan-400/40 text-cyan-300 shadow-[0_0_12px_rgba(0,240,255,0.1)]'
                        : 'bg-white/5 border-white/10 text-white/50 hover:bg-white/10 hover:text-white/70'
                      } disabled:opacity-40 disabled:cursor-not-allowed`}
                  >
                    <span className="block">{profile.label}</span>
                    <span className="block text-[10px] mt-0.5 opacity-60">{profile.description}</span>
                  </button>
                ))}
              </div>
            </div>

            {/* Device View */}
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-white/60 uppercase tracking-wider">Device View</label>
              <div className="flex flex-wrap gap-2">
                {DEVICE_PROFILES.map((profile) => (
                  <button
                    key={profile.value}
                    onClick={() => setDeviceProfile(profile.value)}
                    disabled={testRunning}
                    className={`px-4 py-2 rounded-xl text-sm font-medium transition-all border ${deviceProfile === profile.value
                        ? 'bg-cyan-400/10 border-cyan-400/40 text-cyan-300 shadow-[0_0_12px_rgba(0,240,255,0.1)]'
                        : 'bg-white/5 border-white/10 text-white/50 hover:bg-white/10 hover:text-white/70'
                      } disabled:opacity-40 disabled:cursor-not-allowed`}
                  >
                    <span className="block">{profile.label}</span>
                    <span className="block text-[10px] mt-0.5 opacity-60">{profile.description}</span>
                  </button>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* Section 2: AI Instruction */}
        <section className="glass rounded-2xl overflow-hidden">
          <div className="px-6 py-4 border-b border-white/5 flex items-center gap-2">
            <PersonaIcon icon="/icons/ai.png" className="h-5 w-5" alt="AI" />
            <h2 className="text-base font-semibold">AI Task Instruction</h2>
            <span className="text-xs text-white/30 ml-1">Tell the AI what to do on the websites</span>
          </div>

          <div className="p-6 space-y-4">
            {/* Preset buttons */}
            <div className="flex flex-wrap gap-2">
              {AI_INSTRUCTION_PRESETS.map((preset, idx) => (
                <button
                  key={idx}
                  onClick={() => handlePresetSelect(idx)}
                  disabled={testRunning}
                  className={`flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-sm font-medium transition-all border ${selectedPreset === idx
                      ? 'bg-purple-500/15 border-purple-400/40 text-purple-300 shadow-[0_0_12px_rgba(168,85,247,0.1)]'
                      : 'bg-white/5 border-white/10 text-white/50 hover:bg-white/10 hover:text-white/70'
                    } disabled:opacity-40 disabled:cursor-not-allowed`}
                >
                  <PersonaIcon icon={preset.icon} className="w-4 h-4" alt={preset.label} />
                  <span>{preset.label}</span>
                </button>
              ))}
            </div>

            {/* Instruction textarea */}
            <div className="relative">
              <textarea
                value={aiInstruction}
                onChange={(e) => {
                  setAiInstruction(e.target.value);
                  // If user types custom text, switch to "Custom" preset
                  const matchIdx = AI_INSTRUCTION_PRESETS.findIndex(p => p.value === e.target.value);
                  setSelectedPreset(matchIdx >= 0 ? matchIdx : AI_INSTRUCTION_PRESETS.length - 1);
                }}
                disabled={testRunning}
                rows={3}
                className="w-full px-4 py-3 bg-white/5 rounded-xl border border-white/10 text-sm focus:outline-none focus:border-purple-400/50 focus:ring-1 focus:ring-purple-400/20 transition-all placeholder:text-white/20 resize-none"
                placeholder="E.g. Browse the website and evaluate the homepage UX without registering..."
              />
              <div className="absolute bottom-2 right-3 text-[10px] text-white/20">
                {aiInstruction.length} chars
              </div>
            </div>
          </div>
        </section>

        {/* Section 3: Personas */}
        <section className="glass rounded-2xl overflow-hidden">
          <div className="px-6 py-4 border-b border-white/5 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <PersonaIcon icon="/icons/software-agent.png" className="h-5 w-5" alt="Persona Agents" />
              <h2 className="text-base font-semibold">Persona Agents</h2>
            </div>
            <span className="text-xs text-white/40">{enabledCount} of {personas.length} enabled · {totalAgents} agents will run</span>
          </div>

          <div className="p-6">
            {personas.length === 0 ? (
              <div className="text-center py-8 text-white/30 text-sm">Loading personas...</div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {personas.map(persona => {
                  const archetypeColors: Record<string, string> = {
                    accessibility_focused: 'from-purple-500/20 to-purple-900/10 border-purple-500/20',
                    speed_focused: 'from-blue-500/20 to-blue-900/10 border-blue-500/20',
                    security_focused: 'from-emerald-500/20 to-emerald-900/10 border-emerald-500/20',
                    custom: 'from-gray-500/20 to-gray-900/10 border-gray-500/20',
                  };
                  const colorClass = archetypeColors[persona.archetype] || archetypeColors.custom;

                  return (
                    <button
                      key={persona.id}
                      onClick={() => !testRunning && togglePersona(persona.id, !persona.enabled)}
                      disabled={testRunning}
                      className={`relative text-left p-4 rounded-xl border transition-all ${persona.enabled
                          ? `bg-gradient-to-br ${colorClass} shadow-lg`
                          : 'bg-white/[0.02] border-white/5 opacity-50 hover:opacity-70'
                        } disabled:cursor-not-allowed group`}
                    >
                      {/* Enabled indicator */}
                      <div className={`absolute top-3 right-3 w-2.5 h-2.5 rounded-full transition-all ${persona.enabled ? 'bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.5)]' : 'bg-white/10'
                        }`} />

                      <div className="flex items-center gap-3 mb-2">
                        <PersonaIcon icon={persona.icon} className="w-8 h-8" alt={persona.name} />
                        <div>
                          <div className="font-medium text-sm">{persona.name}</div>
                          <div className="text-[11px] text-white/40">{persona.age}yo · {persona.archetype.replace('_', ' ')}</div>
                        </div>
                      </div>
                      <p className="text-[11px] text-white/30 line-clamp-2 leading-relaxed">{persona.traits}</p>

                      {/* Metric badge */}
                      <div className="mt-2 flex items-center gap-2">
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-white/5 text-white/40 capitalize">
                          {persona.metric_name}
                        </span>
                        <span className="text-[10px] text-white/25">
                          Quit @ {persona.quit_threshold}/10
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </section>

        {/* Start/Stop Button */}
        <div className="flex items-center justify-center gap-4">
          <button
            onClick={testRunning ? stopTest : startTest}
            disabled={!wsConnected || testStopping}
            className={`relative px-10 py-3.5 rounded-2xl font-semibold text-sm tracking-wide transition-all ${testStopping
                ? 'bg-amber-500/80 text-white shadow-[0_0_30px_rgba(245,158,11,0.2)] cursor-wait'
                : testRunning
                  ? 'bg-red-500/80 hover:bg-red-500 text-white shadow-[0_0_30px_rgba(239,68,68,0.2)]'
                  : 'bg-gradient-to-r from-cyan-500 to-purple-600 hover:from-cyan-400 hover:to-purple-500 text-white shadow-[0_0_30px_rgba(0,240,255,0.15)]'
              } disabled:opacity-30 disabled:cursor-not-allowed btn-shimmer`}
          >
            {testStopping ? (
              <span className="flex items-center gap-2">
                <svg className="h-4 w-4 animate-spin" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                </svg>
                Generating Summary...
              </span>
            ) : testRunning ? (
              <span className="flex items-center gap-2">
                <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="currentColor" viewBox="0 0 24 24">
                  <rect x="6" y="6" width="12" height="12" rx="1" />
                </svg>
                Stop Test
              </span>
            ) : (
              <span className="flex items-center gap-2">
                <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M8 5v14l11-7z" />
                </svg>
                Launch Test
              </span>
            )}
          </button>
        </div>

        {/* Agent Views - Live Test Results */}
        {(testRunning || Object.keys(agentUpdates).length > 0) && enabledPersonas.length > 0 && (
          <section className="space-y-4">
            <div className="flex items-center gap-2 px-1">
              {testRunning ? (
                <span className="w-2 h-2 rounded-full bg-purple-400 animate-pulse" />
              ) : (
                <span className="w-2 h-2 rounded-full bg-emerald-400" />
              )}
              <h2 className="text-base font-semibold text-white/80">
                {testRunning ? 'Live Agent Activity' : 'Test Results'}
              </h2>
              <span className="text-xs text-white/30">
                {testRunning
                  ? `${Object.keys(agentUpdates).length} of ${totalAgents} agents reporting`
                  : `${Object.keys(agentUpdates).length} agents completed`}
              </span>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {enabledPersonas.flatMap(persona => {
                const derivKey = `${persona.name}-${normalizeUrl(derivUrl)}`;
                const competitorKey = `${persona.name}-${normalizeUrl(competitorUrl)}`;
                return [
                  <AgentCard
                    key={`${persona.id}-deriv`}
                    persona={persona}
                    siteLabel="Deriv"
                    siteColor="cyan"
                    agentKey={derivKey}
                    update={agentUpdates[derivKey]}
                    onViewLogs={() => openLogModal(persona.name, 'Deriv', derivKey)}
                    prevEmotionalState={prevEmotionalStatesRef.current[derivKey]}
                  />,
                  <AgentCard
                    key={`${persona.id}-competitor`}
                    persona={persona}
                    siteLabel="Competitor"
                    siteColor="purple"
                    agentKey={competitorKey}
                    update={agentUpdates[competitorKey]}
                    onViewLogs={() => openLogModal(persona.name, 'Competitor', competitorKey)}
                    prevEmotionalState={prevEmotionalStatesRef.current[competitorKey]}
                  />,
                ];
              })}
            </div>
          </section>
        )}

        {/* Empty state */}
        {!testRunning && Object.keys(agentUpdates).length === 0 && (
          <div className="flex flex-col items-center justify-center py-20 text-center space-y-4">
            <div className="w-20 h-20 rounded-full bg-white/[0.03] border border-white/5 flex items-center justify-center">
              <svg xmlns="http://www.w3.org/2000/svg" className="h-8 w-8 text-white/15" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M14.752 11.168l-3.197-2.132A1 1 0 0010 9.87v4.263a1 1 0 001.555.832l3.197-2.132a1 1 0 000-1.664z" />
                <path strokeLinecap="round" strokeLinejoin="round" d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </div>
            <div>
              <p className="text-white/40 text-sm font-medium">No test running</p>
              <p className="text-white/20 text-xs mt-1">Configure your test above and click &quot;Launch Test&quot; to begin</p>
            </div>
          </div>
        )}
      </main>

      {/* Thought History Log Modal */}
      {logModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-md p-4" onClick={() => setLogModalOpen(false)}>
          <div className="bg-[#0d0d0d] rounded-2xl shadow-2xl w-full max-w-3xl max-h-[85vh] flex flex-col border border-white/10" onClick={e => e.stopPropagation()}>
            {/* Modal Header */}
            <div className="flex items-center justify-between px-6 py-4 border-b border-white/5">
              <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 text-purple-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>
                Thought History — {logModalTitle}
              </h2>
              <button onClick={() => setLogModalOpen(false)} className="text-white/30 hover:text-white transition-colors p-1.5 hover:bg-white/5 rounded-lg">
                <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>

            {/* Modal Body */}
            <div className="overflow-y-auto flex-1 px-6 py-4 space-y-3">
              {logModalEntries.length === 0 ? (
                <div className="text-white/30 text-center py-8 text-sm">No thought history recorded yet.</div>
              ) : (
                <div className="space-y-3">
                {/* Emotional Timeline Bar */}
                {logModalEntries.some(e => !e.is_summary && e.emotional_state) && (
                  <div className="mb-3">
                    <div className="text-[10px] text-white/30 mb-1.5 font-medium">Emotional Timeline</div>
                    <div className="flex h-2 rounded-full overflow-hidden gap-px">
                      {logModalEntries.filter(e => !e.is_summary).map((entry, i) => {
                        const stateKey = entry.emotional_state || 'calm';
                        const cfg = EMOTIONAL_STATE_CONFIG[stateKey];
                        const bgMap: Record<string, string> = {
                          calm: 'bg-emerald-400',
                          uneasy: 'bg-yellow-400',
                          frustrated: 'bg-orange-400',
                          distressed: 'bg-red-400',
                          breaking: 'bg-red-500',
                        };
                        return (
                          <div
                            key={i}
                            className={`flex-1 ${bgMap[stateKey] || 'bg-white/10'} ${!entry.emotional_state ? 'opacity-20' : ''}`}
                            title={`Step ${entry.step_number}: ${cfg?.label || 'Unknown'}`}
                          />
                        );
                      })}
                    </div>
                  </div>
                )}
                {logModalEntries.map((entry, idx) =>
                  entry.is_summary ? (
                    /* ── Summary Card ── */
                    <div key={idx} className="rounded-xl p-5 border-2 border-emerald-500/30 bg-gradient-to-br from-emerald-500/10 via-cyan-500/5 to-transparent">
                      <div className="flex items-center gap-2 mb-3">
                        <span className="text-xs font-bold px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-400 border border-emerald-500/25">
                          Summary
                        </span>
                        <span className="text-[10px] text-white/30">{new Date(entry.timestamp).toLocaleTimeString()}</span>
                      </div>

                      {/* Final Result */}
                      <div className="bg-black/20 rounded-lg p-4 mb-3 border border-white/5">
                        <div className="text-[10px] font-medium text-emerald-400/70 uppercase tracking-wider mb-1.5">Final Result</div>
                        <FormattedText text={entry.thought} className="text-sm text-white/70" />
                      </div>

                      {/* Stats Row */}
                      <div className="flex flex-wrap gap-2 mb-3">
                        {entry.evaluation && (
                          <span className={`text-[10px] font-medium px-2.5 py-1 rounded-full border ${entry.evaluation.startsWith('Completed')
                              ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                              : 'bg-red-500/10 text-red-400 border-red-500/20'
                            }`}>
                            {entry.evaluation}
                          </span>
                        )}
                        <MetricPill value={entry.metric_value} />
                      </div>

                      {/* Issues Summary */}
                      {entry.memory && (
                        <div className="text-[10px] text-white/40 leading-relaxed">{entry.memory}</div>
                      )}
                    </div>
                  ) : (
                    /* ── Regular Step Card ── */
                    <div key={idx} className="bg-white/[0.03] rounded-xl p-4 border border-white/5">
                      <div className="flex items-center justify-between mb-2">
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-bold text-cyan-400">Step {entry.step_number}</span>
                          <EmotionalStateBadge state={entry.emotional_state} />
                        </div>
                        <span className="text-[10px] text-white/30">{new Date(entry.timestamp).toLocaleTimeString()}</span>
                      </div>
                      <div className="text-[10px] text-white/20 mb-2 truncate font-mono">{entry.current_url}</div>

                      {entry.screenshot && (
                        <div className="mb-3">
                          <img src={entry.screenshot} alt={`Step ${entry.step_number}`} className="w-full rounded-lg border border-white/5" />
                        </div>
                      )}

                      <div className="space-y-1.5 text-xs">
                        {entry.evaluation && (
                          <div><span className="font-medium text-yellow-400/80">❔ Eval:</span> <span className="text-white/50">{entry.evaluation}</span></div>
                        )}
                        {entry.thought && (
                          <div>
                            <span className="font-medium text-purple-400/80">💭 Thought:</span>
                            <FormattedText text={entry.thought} className="text-white/50 mt-0.5" />
                          </div>
                        )}
                        {entry.memory && (
                          <div>
                            <span className="font-medium text-blue-400/80">🧠 Memory:</span>
                            <FormattedText text={entry.memory} className="text-white/50 mt-0.5" />
                          </div>
                        )}
                        {entry.next_goal && (
                          <div><span className="font-medium text-green-400/80">🎯 Next Goal:</span> <span className="text-white/50">{entry.next_goal}</span></div>
                        )}
                        {entry.action && (
                          <div><span className="font-medium text-cyan-400/80">▶️ Action:</span> <span className="text-white/50 font-mono">{entry.action}</span></div>
                        )}
                      </div>

                      <div className="flex items-center gap-3 mt-2.5 pt-2.5 border-t border-white/5">
                        <MetricPill value={entry.metric_value} />
                        {entry.issue_detected && (
                          <span className="text-[10px] text-red-400/80">⚠ {entry.issue_detected}</span>
                        )}
                      </div>
                    </div>
                  )
                )}
                </div>
              )}
            </div>

            {/* Modal Footer */}
            <div className="px-6 py-3 border-t border-white/5 flex justify-between items-center">
              <span className="text-[10px] text-white/25">{logModalEntries.length} steps recorded</span>
              <button onClick={() => setLogModalOpen(false)} className="px-4 py-1.5 text-xs font-medium bg-white/5 hover:bg-white/10 rounded-lg transition-colors">
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

// ============================================
// Sub-Components
// ============================================

/** Lightweight markdown renderer for agent output text. */
function FormattedText({ text, className = '' }: { text: string; className?: string }) {
  const lines = text.split('\n');
  const elements: React.ReactNode[] = [];
  let listItems: React.ReactNode[] = [];
  let listType: 'ul' | 'ol' | null = null;

  const flushList = () => {
    if (listItems.length > 0 && listType) {
      const Tag = listType;
      elements.push(
        <Tag key={`list-${elements.length}`} className={`${listType === 'ul' ? 'list-disc' : 'list-decimal'} pl-4 space-y-0.5`}>
          {listItems}
        </Tag>
      );
      listItems = [];
      listType = null;
    }
  };

  const formatInline = (str: string): React.ReactNode[] => {
    const parts: React.ReactNode[] = [];
    const regex = /\*\*(.+?)\*\*/g;
    let last = 0;
    let match;
    while ((match = regex.exec(str)) !== null) {
      if (match.index > last) parts.push(str.slice(last, match.index));
      parts.push(<strong key={match.index} className="text-white/80 font-semibold">{match[1]}</strong>);
      last = regex.lastIndex;
    }
    if (last < str.length) parts.push(str.slice(last));
    return parts;
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      flushList();
      continue;
    }

    // Headers
    const h4Match = trimmed.match(/^#{4,}\s+(.+)/);
    if (h4Match) {
      flushList();
      elements.push(<div key={i} className="text-[11px] font-semibold text-white/60 mt-2 mb-0.5">{formatInline(h4Match[1])}</div>);
      continue;
    }
    const h3Match = trimmed.match(/^#{2,3}\s+(.+)/);
    if (h3Match) {
      flushList();
      elements.push(<div key={i} className="text-xs font-bold text-white/70 mt-2.5 mb-1">{formatInline(h3Match[1])}</div>);
      continue;
    }

    // Unordered list
    const ulMatch = trimmed.match(/^[-*]\s+(.+)/);
    if (ulMatch) {
      if (listType !== 'ul') flushList();
      listType = 'ul';
      listItems.push(<li key={i}>{formatInline(ulMatch[1])}</li>);
      continue;
    }

    // Ordered list
    const olMatch = trimmed.match(/^\d+[.)]\s+(.+)/);
    if (olMatch) {
      if (listType !== 'ol') flushList();
      listType = 'ol';
      listItems.push(<li key={i}>{formatInline(olMatch[1])}</li>);
      continue;
    }

    // Regular text
    flushList();
    elements.push(<p key={i} className="leading-relaxed">{formatInline(trimmed)}</p>);
  }
  flushList();

  return <div className={`space-y-1 ${className}`}>{elements}</div>;
}

function MetricPill({ value }: { value: number }) {
  const color = value >= 7 ? 'text-red-400 bg-red-400/10' : value >= 4 ? 'text-yellow-400 bg-yellow-400/10' : 'text-emerald-400 bg-emerald-400/10';
  return (
    <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${color}`}>
      {value}/10
    </span>
  );
}

function EmotionalStateBadge({ state, prevState }: { state?: EmotionalState | string | null; prevState?: string }) {
  if (!state) return null;
  const config = EMOTIONAL_STATE_CONFIG[state];
  if (!config) return null;

  const isTransition = prevState && prevState !== state;

  return (
    <span
      className={`inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full border ${config.color} ${config.bgColor} ${config.borderColor} ${config.pulse ? 'animate-pulse' : ''} ${isTransition ? 'emotion-transition' : ''}`}
      style={config.pulse ? { boxShadow: `0 0 8px ${config.glowColor}` } : undefined}
    >
      <span>{config.icon}</span>
      <span>{config.label}</span>
    </span>
  );
}

function PersonaIcon({ icon, className = 'w-8 h-8', alt = '' }: { icon: any; className?: string; alt?: string }) {
  if (React.isValidElement(icon)) {
    try {
      return React.cloneElement(icon as React.ReactElement<{ className?: string }>, {
        className: `${(icon as any).props?.className ?? ''} ${className}`.trim(),
      });
    } catch (e) {
      return icon;
    }
  }

  if (typeof icon === 'string') {
    const isImage = /\.(png|jpe?g|svg|webp)$/i.test(icon) || icon.startsWith('/icons/');
    if (isImage) {
      const src = icon.startsWith('/') ? icon : `/icons/${icon}`;
      return <img src={src} alt={alt || 'persona'} className={`${className} rounded-full object-cover`} />;
    }

    // Treat plain strings (emoji / initials) as text icons — ensure visible font size and centering
    const textClass = `${className} text-2xl flex items-center justify-center`;
    return <span className={textClass}>{icon}</span>;
  }

  return <span className={className}>?</span>;
}

function AgentCard({
  persona,
  siteLabel,
  siteColor,
  agentKey,
  update,
  onViewLogs,
  prevEmotionalState,
}: {
  persona: Persona;
  siteLabel: string;
  siteColor: 'cyan' | 'purple';
  agentKey: string;
  update?: AgentUpdate;
  onViewLogs: () => void;
  prevEmotionalState?: string;
}) {
  const borderColor = siteColor === 'cyan' ? 'border-cyan-500/20' : 'border-purple-500/20';
  const accentColor = siteColor === 'cyan' ? 'text-cyan-400' : 'text-purple-400';

  return (
    <div className={`glass rounded-xl border ${borderColor} overflow-hidden`}>
      {/* Card header */}
      <div className="px-4 py-3 border-b border-white/5 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <PersonaIcon icon={persona.icon} className="w-8 h-8" alt={persona.name} />
          <div>
            <span className="text-sm font-medium">{persona.name}</span>
            <span className={`ml-2 text-xs font-medium ${accentColor}`}>{siteLabel}</span>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {update?.emotional_state && (
            <EmotionalStateBadge state={update.emotional_state} prevState={prevEmotionalState} />
          )}
          {update && (
            <span className="text-[10px] text-white/30">Step {update.step_number}</span>
          )}
          {update?.is_done && (
            <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              Completed
            </span>
          )}
          {(update?.thought_history?.length ?? 0) > 0 && (
            <button
              onClick={onViewLogs}
              className="px-2.5 py-1 text-[10px] font-medium bg-white/5 hover:bg-white/10 rounded-lg transition-colors flex items-center gap-1"
            >
              <svg xmlns="http://www.w3.org/2000/svg" className="h-3 w-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
              </svg>
              Logs
            </button>
          )}
        </div>
      </div>

      {/* Card body */}
      <div className="p-4">
        {update ? (
          <div className="space-y-3">
            {/* URL */}
            <div className="text-[10px] text-white/20 font-mono truncate">{update.current_url}</div>

            {/* Screenshot */}
            {update.screenshot && (
              <img src={update.screenshot} alt="Agent screenshot" className="w-full rounded-lg border border-white/5" />
            )}

            {/* Thought bubble */}
            <div className="bg-white/[0.03] rounded-lg p-3 border-l-2 border-purple-400/30">
              <div className="text-[10px] font-medium text-purple-300/60 mb-1">💭 Thought</div>
              <FormattedText text={update.thought} className="text-xs text-white/60" />
            </div>

            {/* Compressed progress */}
            {update.compressed_progress && (
              <div className="flex items-start gap-1.5">
                <svg xmlns="http://www.w3.org/2000/svg" className="h-3 w-3 text-white/20 mt-0.5 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
                </svg>
                <div>
                  <span className="text-[10px] text-white/30 font-medium">Progress</span>
                  <p className="text-[10px] text-white/40">{update.compressed_progress}</p>
                </div>
              </div>
            )}

            {/* Primary metric bar (blended) */}
            <div className="space-y-1">
              <div className="flex items-center justify-between">
                <span className="text-[10px] text-white/30 capitalize">{update.metric_name}</span>
                <MetricPill value={update.metric_value} />
              </div>
              <div className="w-full bg-white/5 rounded-full h-1.5 overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${update.metric_value >= 7 ? 'bg-gradient-to-r from-red-500 to-red-400' :
                      update.metric_value >= 4 ? 'bg-gradient-to-r from-yellow-500 to-yellow-400' :
                        'bg-gradient-to-r from-emerald-500 to-cyan-400'
                    }`}
                  style={{ width: `${update.metric_value * 10}%` }}
                />
              </div>
            </div>

            {/* Secondary metric bar (objective DOM signals) */}
            {update.objective_metric != null && (
              <div className="space-y-1">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] text-white/25">Objective (DOM)</span>
                  <span className="text-[10px] text-cyan-400/60 font-medium">{update.objective_metric.toFixed(1)}/10</span>
                </div>
                <div className="w-full bg-white/5 rounded-full h-1 overflow-hidden">
                  <div
                    className="h-full rounded-full transition-all duration-500 bg-gradient-to-r from-cyan-500/60 to-cyan-400/40"
                    style={{ width: `${update.objective_metric * 10}%` }}
                  />
                </div>
              </div>
            )}

            {/* Issue detected */}
            {update.issue_detected && (
              <div className="bg-red-500/5 border border-red-500/10 rounded-lg p-2.5">
                <div className="text-[10px] font-medium text-red-400/80 mb-0.5">⚠ Issue Detected</div>
                <div className="text-xs text-red-300/60">{update.issue_detected}</div>
              </div>
            )}
          </div>
        ) : (
          <div className="flex flex-col items-center justify-center py-10 text-white/15">
            <svg className="h-6 w-6 animate-spin mb-2 opacity-40" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
            </svg>
            <span className="text-xs">Waiting for updates...</span>
          </div>
        )}
      </div>
    </div>
  );
}
