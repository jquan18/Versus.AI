'use client';

import React, { useState, useEffect, useRef } from 'react';
import { apiClient } from '@/app/lib/api';
import { WS_URL } from '@/app/lib/constants';
import type { Persona, AgentUpdate, TestConfig, TestComplete, AgentThoughtEntry, NetworkProfile, DeviceProfile, EmotionalState } from '@/app/lib/types';

import {
  Header,
  Stepper,
  URLConfig,
  TaskConfig,
  PersonaSelector,
  ReviewLaunch,
  TestStatusBar,
  AgentGrid,
  LogModal,
} from './components';
import ResultsScorecard from './components/ResultsScorecard';
import type { StepDef, AIPreset } from './components';

// ============================================
// Helpers
// ============================================

/** Strip trailing slashes so WebSocket keys match regardless of Pydantic HttpUrl normalization */
function normalizeUrl(url: string): string {
  return url.replace(/\/+$/, '');
}

// ============================================
// Preset AI Instructions
// ============================================

const AI_INSTRUCTION_PRESETS: AIPreset[] = [
  { label: 'Signup Flow', value: 'Complete the signup/registration process on the website', icon: '/icons/sign-up.png' },
  { label: 'Browse & Evaluate', value: 'Browse the website and evaluate the overall user experience, navigation, and content quality without registering', icon: '/icons/search-product.png' },
  { label: 'Login Flow', value: 'Attempt to find and navigate the login flow, evaluate the login page UX', icon: '/icons/login.png' },
  { label: 'Pricing Check', value: 'Find and evaluate the pricing page, compare plan options and clarity of pricing information', icon: '/icons/best-price.png' },
  { label: 'Custom', value: '', icon: '/icons/hand.png' },
];

// ============================================
// Steps definition
// ============================================

const STEPS: StepDef[] = [
  { label: 'Configure Test', description: 'URLs, network & task' },
  { label: 'Select Personas', description: 'Choose AI testers' },
  { label: 'Review & Launch', description: 'Confirm & start' },
];

// ============================================
// Dashboard Page
// ============================================

export default function Dashboard() {
  // ── Personas ──
  const [personas, setPersonas] = useState<Persona[]>([]);

  // ── Test state ──
  const [agentUpdates, setAgentUpdates] = useState<Record<string, AgentUpdate>>({});
  const [completedAgents, setCompletedAgents] = useState<Set<string>>(new Set());
  const [testRunning, setTestRunning] = useState(false);
  const [testStopping, setTestStopping] = useState(false);
  const [testId, setTestId] = useState<string | null>(null);
  const [hasTestResults, setHasTestResults] = useState(false);
  const [testResults, setTestResults] = useState<TestComplete | null>(null);
  const [showScorecard, setShowScorecard] = useState(true);

  // ── WebSocket ──
  const wsRef = useRef<WebSocket | null>(null);
  const [wsConnected, setWsConnected] = useState(false);
  const screenshotMapRef = useRef<Record<string, Record<number, string>>>({});
  const agentUpdatesRef = useRef<Record<string, AgentUpdate>>({});

  // ── Emotional state tracking ──
  const prevEmotionalStatesRef = useRef<Record<string, string>>({});
  const emotionalTimelineRef = useRef<Record<string, Record<number, string>>>({});
  const [prevEmotionalStates, setPrevEmotionalStates] = useState<Record<string, string>>({});

  // ── Config state ──
  const [derivUrl, setDerivUrl] = useState('https://deriv.com/signup');
  const [competitorUrl, setCompetitorUrl] = useState('https://my.exness.com/accounts/sign-up');
  const [networkProfile, setNetworkProfile] = useState<NetworkProfile>('4G');
  const [deviceProfile, setDeviceProfile] = useState<DeviceProfile>('Mobile');
  const [selectedPreset, setSelectedPreset] = useState(0);
  const [aiInstruction, setAiInstruction] = useState(AI_INSTRUCTION_PRESETS[0].value);

  // ── Stepper ──
  const [currentStep, setCurrentStep] = useState(0);

  // ── Log modal ──
  const [logModalOpen, setLogModalOpen] = useState(false);
  const [logModalTitle, setLogModalTitle] = useState('');
  const [logModalEntries, setLogModalEntries] = useState<AgentThoughtEntry[]>([]);

  // ── Derived ──
  const enabledPersonas = personas.filter((p) => p.enabled);
  const enabledCount = enabledPersonas.length;
  const totalAgents = enabledCount * 2;
  const activeAgentCount = Object.keys(agentUpdates).length;
  const showLiveView = testRunning || hasTestResults;

  // ============================================
  // Effects
  // ============================================

  // Load personas on mount
  useEffect(() => {
    let cancelled = false;
    apiClient.getPersonas().then((data) => {
      if (cancelled) return;

      const resolveIcon = (p: Persona) => {
        if (!p) return p;
        if (
          typeof p.icon === 'string' &&
          (/\.(png|jpe?g|svg|webp)$/i.test(p.icon) || p.icon.startsWith('/icons/'))
        ) {
          return p.icon.startsWith('/') ? p.icon : `/icons/${p.icon}`;
        }
        const nameKey = (p.name || '').toLowerCase();
        const ICON_MAP: Record<string, string> = {
          margaret: '/icons/grandma.png',
          alex: '/icons/teenage.png',
          david: '/icons/tech.png',
        };
        return ICON_MAP[nameKey] ?? p.icon;
      };

      setPersonas(data.map((p: Persona) => ({ ...p, icon: resolveIcon(p) })));
    }).catch((error) => {
      if (!cancelled) console.error('Failed to load personas:', error);
    });
    return () => { cancelled = true; };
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
            if (!emotionalTimelineRef.current[key]) {
              emotionalTimelineRef.current[key] = {};
            }
            emotionalTimelineRef.current[key][update.step_number] = update.emotional_state;
          }

          setAgentUpdates((prev) => {
            const prevUpdate = prev[key];
            const prevState = prevUpdate?.emotional_state;
            const newState = update.emotional_state;

            // Detect emotional state transition for animation
            if (newState && prevState && newState !== prevState) {
              prevEmotionalStatesRef.current[key] = prevState;
              setPrevEmotionalStates({ ...prevEmotionalStatesRef.current });
              // Clear after animation duration
              const capturedKey = key;
              setTimeout(() => {
                prevEmotionalStatesRef.current[capturedKey] = '';
                setPrevEmotionalStates({ ...prevEmotionalStatesRef.current });
              }, 800);
            }

            const updated = { ...prev, [key]: update };
            agentUpdatesRef.current = updated;
            return updated;
          });

          // Mark agent as completed if it's the last step
          if (update.is_done) {
            setCompletedAgents((prev) => {
              const updated = new Set(prev);
              updated.add(key);
              return updated;
            });
          }
        } else if (message.type === 'test_complete') {
          setTestRunning(false);
          setTestStopping(false);
          setTestResults(message as TestComplete);
          setShowScorecard(true);
          // Ensure all agents are marked as completed using the latest ref
          const allAgentKeys = new Set(
            Object.keys(agentUpdatesRef.current).map((k) => `${agentUpdatesRef.current[k].persona}-${normalizeUrl(agentUpdatesRef.current[k].site)}`)
          );
          setCompletedAgents(allAgentKeys);
        }
      } catch (e) {
        console.error('Failed to parse WebSocket message:', e);
      }
    };

    ws.onerror = () => setWsConnected(false);
    ws.onclose = () => setWsConnected(false);

    wsRef.current = ws;
    return () => {
      ws.close();
    };
  }, []);

  const handlePersonasGenerated = (saved: Persona[]) => {
    setPersonas((prev) => [...prev, ...saved.map((p) => ({ ...p, enabled: true }))]);
  };

  const togglePersona = async (id: string, enabled: boolean) => {
    try {
      const updated = await apiClient.togglePersona(id, enabled);
       setPersonas((prev) => prev.map((p) => (p.id === id ? { ...p, ...updated, enabled, icon: p.icon, name: p.name } : p)));
    } catch (error) {
      console.error('Failed to toggle persona:', error);
    }
  };

  const handlePresetSelect = (index: number) => {
    setSelectedPreset(index);
    if (AI_INSTRUCTION_PRESETS[index].value) {
      setAiInstruction(AI_INSTRUCTION_PRESETS[index].value);
    }
  };

  const startTest = async () => {
    const enabledPersonaIds = personas.filter((p) => p.enabled).map((p) => p.id);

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
      setHasTestResults(true);
      setTestResults(null);
      setShowScorecard(true);
        setAgentUpdates({});
        agentUpdatesRef.current = {};
        setCompletedAgents(new Set());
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
    } catch (error) {
      console.error('Failed to stop test:', error);
      setTestStopping(false);
    }
  };

  const openLogModal = (agentKey: string) => {
    const update = agentUpdates[agentKey];
    if (!update?.thought_history?.length) return;

    // update.persona is the persona name (from WebSocket)
    const personaName = update.persona;
    // Determine site label from the key (key = "Name-url")
    const normalizedDeriv = normalizeUrl(derivUrl);
    const siteLabel = agentKey.endsWith(normalizedDeriv) ? 'Deriv' : 'Competitor';

    const screenshots = screenshotMapRef.current[agentKey] || {};
    const emotionalTimeline = emotionalTimelineRef.current[agentKey] || {};
    const enrichedHistory = update.thought_history.map((entry) => ({
      ...entry,
      screenshot: screenshots[entry.step_number] || entry.screenshot || '',
      emotional_state: (entry.emotional_state || emotionalTimeline[entry.step_number] || null) as EmotionalState | null,
    }));

    setLogModalTitle(`${personaName} — ${siteLabel}`);
    setLogModalEntries(enrichedHistory);
    setLogModalOpen(true);
  };

  const handleBackToConfig = () => {
    setHasTestResults(false);
    setCurrentStep(0);
  };

  // ============================================
  // Stepper navigation helpers
  // ============================================

  const canAdvance = (): boolean => {
    if (currentStep === 0) return !!aiInstruction.trim();
    if (currentStep === 1) return enabledCount > 0;
    return false; // step 2 has launch button
  };

  const nextStep = () => {
    if (currentStep < STEPS.length - 1 && canAdvance()) {
      setCurrentStep((s) => s + 1);
    }
  };

  const prevStep = () => {
    if (currentStep > 0) setCurrentStep((s) => s - 1);
  };

  // ============================================
  // Render
  // ============================================

  return (
    <div className="h-screen flex flex-col bg-background text-text-primary overflow-hidden">
      <Header wsConnected={wsConnected} testRunning={testRunning} testStopping={testStopping} />

      {showLiveView ? (
        /* ─── Live Test View — fills remaining viewport ─── */
        <div className="flex-1 flex flex-col min-h-0 animate-fade-in">
          {/* Compact status bar */}
          <TestStatusBar
            testRunning={testRunning}
            testStopping={testStopping}
            aiInstruction={aiInstruction}
            networkProfile={networkProfile}
            deviceProfile={deviceProfile}
            activeAgents={activeAgentCount}
            completedAgents={completedAgents.size}
            totalAgents={totalAgents}
            onStop={stopTest}
            onBackToConfig={handleBackToConfig}
            showScorecard={!testRunning && !!testResults && showScorecard}
            onToggleScorecard={() => setShowScorecard((v) => !v)}
          />

          {/* Content area — scorecard or agent grid */}
          <div className="flex-1 min-h-0 px-4 py-3">
            {!testRunning && testResults && showScorecard ? (
              <ResultsScorecard
                testResults={testResults}
                agentUpdates={agentUpdates}
                derivUrl={derivUrl}
                competitorUrl={competitorUrl}
                personas={personas}
                onDismiss={() => setShowScorecard(false)}
              />
            ) : (
              <AgentGrid
                personas={personas}
                agentUpdates={agentUpdates}
                derivUrl={derivUrl}
                competitorUrl={competitorUrl}
                onViewLogs={openLogModal}
                prevEmotionalStates={prevEmotionalStates}
              />
            )}
          </div>
        </div>
      ) : (
        /* ─── Configuration Stepper ─── */
        <main className="flex-1 overflow-y-auto px-6 py-8 space-y-6">
          <div className="space-y-6 animate-fade-in">
            <Stepper steps={STEPS} currentStep={currentStep} onStepClick={setCurrentStep} />

            {/* Step content */}
            <div className="card p-6 lg:p-8 animate-scale-in">
              {currentStep === 0 && (
                <div className="space-y-8">
                  <URLConfig
                    derivUrl={derivUrl}
                    setDerivUrl={setDerivUrl}
                    competitorUrl={competitorUrl}
                    setCompetitorUrl={setCompetitorUrl}
                    networkProfile={networkProfile}
                    setNetworkProfile={setNetworkProfile}
                    deviceProfile={deviceProfile}
                    setDeviceProfile={setDeviceProfile}
                    disabled={testRunning}
                  />
                  <div className="border-t border-border/40" />
                  <TaskConfig
                    presets={AI_INSTRUCTION_PRESETS}
                    selectedPreset={selectedPreset}
                    aiInstruction={aiInstruction}
                    onPresetSelect={handlePresetSelect}
                    onInstructionChange={setAiInstruction}
                    disabled={testRunning}
                  />
                </div>
              )}

              {currentStep === 1 && (
                <PersonaSelector
                  personas={personas}
                  onToggle={togglePersona}
                  onPersonasGenerated={handlePersonasGenerated}
                  disabled={testRunning}
                />
              )}

              {currentStep === 2 && (
                <ReviewLaunch
                  derivUrl={derivUrl}
                  competitorUrl={competitorUrl}
                  networkProfile={networkProfile}
                  deviceProfile={deviceProfile}
                  aiInstruction={aiInstruction}
                  personas={personas}
                  wsConnected={wsConnected}
                  testRunning={testRunning}
                  testStopping={testStopping}
                  onLaunch={startTest}
                  onStop={stopTest}
                />
              )}
            </div>

            {/* Navigation buttons */}
            <div className="flex items-center justify-between">
              <button
                onClick={prevStep}
                disabled={currentStep === 0}
                className="group px-5 py-2.5 text-sm font-semibold text-text-muted bg-surface-active hover:bg-border rounded-xl border border-border/50 transition-all duration-300 disabled:opacity-20 disabled:cursor-not-allowed"
              >
                <span className="inline-flex items-center gap-1.5">
                  <svg className="w-3.5 h-3.5 transition-transform duration-300 group-hover:-translate-x-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M15 19l-7-7 7-7" />
                  </svg>
                  Previous
                </span>
              </button>

              {currentStep < STEPS.length - 1 && (
                <button
                  onClick={nextStep}
                  disabled={!canAdvance()}
                  className="group px-5 py-2.5 text-sm font-semibold text-white btn-primary-gradient rounded-xl disabled:opacity-20 disabled:cursor-not-allowed disabled:transform-none disabled:shadow-none"
                >
                  <span className="inline-flex items-center gap-1.5">
                    Next
                    <svg className="w-3.5 h-3.5 transition-transform duration-300 group-hover:translate-x-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M9 5l7 7-7 7" />
                    </svg>
                  </span>
                </button>
              )}
            </div>
          </div>
        </main>
      )}

      {/* ── Log Modal ── */}
      <LogModal
        open={logModalOpen}
        title={logModalTitle}
        entries={logModalEntries}
        onClose={() => setLogModalOpen(false)}
      />
    </div>
  );
}
