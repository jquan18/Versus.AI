'use client';

import React, { useState, useEffect, useRef } from 'react';
import { apiClient, getProjects, createProject, triggerCITest, getCIRunResults, getTestStatus, getTestResults } from '@/app/lib/api';
import { API_BASE_URL, WS_URL } from '@/app/lib/constants';
import { normalizeUrl, formatElapsed } from '@/app/lib/utils';
import { useUser, signOut } from '@/lib/auth';
import type {
  Persona,
  AgentUpdate,
  TestConfig,
  TestComplete,
  TestTarget,
  AgentThoughtEntry,
  NetworkProfile,
  DeviceProfile,
  EmotionalState,
  AlertSent,
  FlowEvent,
  PersistedFlowRunState,
  WebSocketMessage,
  Project,
  CIRun,
  CIPipelinePhase,
  FixProposal,
} from '@/app/lib/types';

import {
  Header,
  TacticalSetup,
  AgentRoster,
  MissionChat,
  BattleHeader,
  LiveBrainView,
  PostBattleDebrief,
  CIPipelineProgress,
  CIFixReview,
  LogModal,
  RecruitModal,
  AlertToast,
} from './components';
import type { AlertToastData } from './components';
import { isDemoMode, buildCuratedDemoResults } from './utils/demoData';
import { buildDemoFixProposals } from '../lib/demoFixProposals';



// ============================================
// Dashboard Page
// ============================================

export default function Dashboard() {
  // ── Auth ──
  const { user } = useUser();

  // ── Personas ──
  const [personas, setPersonas] = useState<Persona[]>([]);

  // ── Run Mode / CI ──
  const [runMode, setRunMode] = useState<'live' | 'ci'>('live');
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(false);
  const [projectsError, setProjectsError] = useState<string | null>(null);
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null);
  const [ciRef, setCiRef] = useState('master');
  const [ciRepoUrl, setCiRepoUrl] = useState('');
  const [ciTargetPaths, setCiTargetPaths] = useState<string[]>(['/signin']);
  const [ciRun, setCiRun] = useState<CIRun | null>(null);
  const [ciPhase, setCiPhase] = useState<CIPipelinePhase>('idle');
  const [ciError, setCiError] = useState<string | null>(null);
  const ciPollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // ── CI Fix Review ──
  const [ciFixReviewActive, setCiFixReviewActive] = useState(false);
  const [ciFixProposals, setCiFixProposals] = useState<FixProposal[]>([]);

  // ── Test state ──
  const [agentUpdates, setAgentUpdates] = useState<Record<string, AgentUpdate>>({});
  const [completedAgents, setCompletedAgents] = useState<Set<string>>(new Set());
  const [testRunning, setTestRunning] = useState(false);
  const [testStopping, setTestStopping] = useState(false);
  const [testId, setTestId] = useState<string | null>(null);
  const [testResults, setTestResults] = useState<TestComplete | null>(null);
  const [flowEventsByRun, setFlowEventsByRun] = useState<Record<string, FlowEvent[]>>({});
  const [persistedRunsById, setPersistedRunsById] = useState<Record<string, PersistedFlowRunState>>({});
  const [persistenceSnapshotAtMs, setPersistenceSnapshotAtMs] = useState<number | null>(null);
  const [recoveredFromPersistence, setRecoveredFromPersistence] = useState(false);
  const [recoveryBannerDismissed, setRecoveryBannerDismissed] = useState(false);

  // ── WebSocket ──
  const wsRef = useRef<WebSocket | null>(null);
  const testIdRef = useRef<string | null>(null);
  const completedAgentsRef = useRef<Set<string>>(new Set());
  const [wsConnected, setWsConnected] = useState(false);
  const screenshotMapRef = useRef<Record<string, Record<number, string>>>({});
  const agentUpdatesRef = useRef<Record<string, AgentUpdate>>({});
  const flowEventIdsRef = useRef<Set<string>>(new Set());
  const flowEventCountRef = useRef(0);
  const demoInjectedRef = useRef(false);

  // ── Emotional state tracking ──
  const emotionalTimelineRef = useRef<Record<string, Record<number, string>>>({});

  // ── Config state ──
  const buildTarget = (url: string, name?: string): TestTarget => ({
    id: (globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random()}`).slice(0, 8),
    url,
    name,
    type: 'url',
  });
  const [targets, setTargets] = useState<TestTarget[]>([
    buildTarget('http://localhost:5000/signin', 'Signin'),
    buildTarget('http://localhost:5000/signinbug', 'Signin Bug'),
    buildTarget('http://localhost:5000/signinsmall', 'Signin Small'),
  ]);
  const [controlTargetId, setControlTargetId] = useState<string | null>(null);
  const [networkProfile, setNetworkProfile] = useState<NetworkProfile>('4G');
  const [deviceProfile, setDeviceProfile] = useState<DeviceProfile>('Mobile');
  const [aiInstruction, setAiInstruction] = useState('Complete the signup/registration process on the website');
  const [locale, setLocale] = useState('en-US');

  // ── Log modal ──
  const [logModalOpen, setLogModalOpen] = useState(false);
  const [logModalTitle, setLogModalTitle] = useState('');
  const [logModalEntries, setLogModalEntries] = useState<AgentThoughtEntry[]>([]);

  // ── Recruit modal ──
  const [recruitModalOpen, setRecruitModalOpen] = useState(false);

  // ── Alert toasts ──
  const [alertToasts, setAlertToasts] = useState<AlertToastData[]>([]);
  const alertToastIdRef = useRef(0);

  // ── Elapsed timer ──
  const [elapsed, setElapsed] = useState(0);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const startTimeRef = useRef<number>(0);

  // ── Derived ──
  const selectedProject = projects.find((p) => p.id === selectedProjectId) || null;
  const liveEnabledPersonas = personas.filter((p) => p.enabled);
  // CI mode now uses same persona selection as live mode (unlocked)
  const enabledPersonas = liveEnabledPersonas;
  const enabledCount = enabledPersonas.length;
  const totalAgents = enabledCount * targets.length;
  const activeAgentCount = Object.keys(agentUpdates).length;
  const demoMode = isDemoMode(runMode, ciTargetPaths);

  // Mock project for CIPipelineProgress in demo mode (no real project exists)
  const DEMO_PROJECT: Project = {
    id: 'demo',
    name: 'Demo CI Build',
    github_repo: 'versus-ai/demo-signin',
    target_path: '/signin',
    trigger_on_push: false,
    trigger_on_pr: false,
    trigger_on_release: false,
  };

  // Determine current view
  // ciActive means CI pipeline is in progress or has errored — keep the pipeline
  // progress panel visible so the user can see errors and click "Back to Setup".
  // Once testResults are available the test has finished → show debrief instead.
  const ciActive = ciPhase !== 'idle';
  const view: 'setup' | 'battle' | 'debrief' =
    testResults ? 'debrief' :
      (testRunning || ciActive) ? 'battle' :
        'setup';

  // Compute global frustration (average of all current metric_values)
  const globalFrustration = activeAgentCount > 0
    ? Object.values(agentUpdates).reduce((sum, u) => sum + (u.metric_value ?? 0), 0) / activeAgentCount
    : 0;

  // Compute log ticker entries for BattleHeader
  const logTickerEntries = Object.values(agentUpdates)
    .filter(u => u.thought)
    .map(u => `${u.persona}: ${u.thought?.slice(0, 60)}`)
    .slice(-6);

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
          wei: '/icons/chinese_uncle.png',
          aisha: '/icons/aisha.png',
          siti: '/icons/siti.png',
        };
        return ICON_MAP[nameKey] ?? p.icon;
      };

      setPersonas(data.map((p: Persona) => ({ ...p, icon: resolveIcon(p) })));
    }).catch((error) => {
      if (!cancelled) console.error('Failed to load personas:', error);
    });
    return () => { cancelled = true; };
  }, []);

  // Load CI projects on mount
  useEffect(() => {
    let cancelled = false;

    const loadProjects = async () => {
      setProjectsLoading(true);
      setProjectsError(null);
      try {
        const data = await getProjects();
        if (cancelled) return;
        setProjects(data);
      } catch (error) {
        if (!cancelled) {
          console.error('Failed to load projects:', error);
          setProjectsError('Failed to load projects');
        }
      } finally {
        if (!cancelled) setProjectsLoading(false);
      }
    };

    void loadProjects();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    testIdRef.current = testId;
  }, [testId]);

  // WebSocket connection with reconnect + exponential backoff
  useEffect(() => {
    let unmounted = false;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let backoff = 1000; // start at 1s
    const MAX_BACKOFF = 15000;

    const handleMessage = (event: MessageEvent) => {
      try {
        const message = JSON.parse(event.data) as WebSocketMessage;
        if (message.type === 'agent_update') {
          const update = message as AgentUpdate;
          const key = `${update.persona}-${update.target_id}`;

          if (update.screenshot) {
            if (!screenshotMapRef.current[key]) {
              screenshotMapRef.current[key] = {};
            }
            screenshotMapRef.current[key][update.step_number] = update.screenshot;
          }

          if (update.emotional_state) {
            if (!emotionalTimelineRef.current[key]) {
              emotionalTimelineRef.current[key] = {};
            }
            emotionalTimelineRef.current[key][update.step_number] = update.emotional_state;
          }

          setAgentUpdates((prev) => {
            const updated = { ...prev, [key]: update };
            agentUpdatesRef.current = updated;
            return updated;
          });

          if (update.is_done) {
            setCompletedAgents((prev) => {
              const updated = new Set(prev);
              updated.add(key);
              completedAgentsRef.current = updated;
              return updated;
            });
          }
        } else if (message.type === 'alert_sent') {
          const alertMsg = message as AlertSent;
          const toastId = ++alertToastIdRef.current;
          setAlertToasts((prev) => [
            ...prev.slice(-4),
            {
              id: toastId,
              channel: alertMsg.channel,
              severity: alertMsg.severity,
              team: alertMsg.team,
              timestamp: alertMsg.timestamp,
            },
          ]);
        } else if (message.type === 'flow_event') {
          const flowEvent = message as FlowEvent;
          if (testIdRef.current && flowEvent.test_id && flowEvent.test_id !== testIdRef.current) return;
          if (!flowEvent.run_id || !flowEvent.event_id) return;
          if (flowEventIdsRef.current.has(flowEvent.event_id)) return;
          flowEventIdsRef.current.add(flowEvent.event_id);
          flowEventCountRef.current += 1;

          setFlowEventsByRun((prev) => {
            const current = prev[flowEvent.run_id] || [];
            const next = [...current, flowEvent]
              .sort((a, b) => Date.parse(a.ts || '') - Date.parse(b.ts || ''))
              .slice(-200);
            return { ...prev, [flowEvent.run_id]: next };
          });
        } else if (message.type === 'test_complete') {
          const completeMessage = message as TestComplete;
          if (testIdRef.current && completeMessage.test_id !== testIdRef.current) return;
          // In demo mode, ignore real results entirely — let demo timer handle transition
          if (demoInjectedRef.current) {
            return;
          } else {
            setTestRunning(false);
            setTestStopping(false);
            setTestResults(completeMessage);
          }
          // mark all known agents as completed
          const allAgentKeys = new Set(
            Object.keys(agentUpdatesRef.current).map((k) => `${agentUpdatesRef.current[k].persona}-${agentUpdatesRef.current[k].target_id}`)
          );
          setCompletedAgents(allAgentKeys);
          completedAgentsRef.current = allAgentKeys;
        }
      } catch (e) {
        console.error('Failed to parse WebSocket message:', e);
      }
    };

    const connect = () => {
      if (unmounted) return;

      const ws = new WebSocket(WS_URL);

      ws.onopen = () => {
        console.log('WebSocket connected');
        setWsConnected(true);
        backoff = 1000; // reset backoff on successful connection
      };

      ws.onmessage = handleMessage;

      ws.onerror = () => {
        setWsConnected(false);
      };

      ws.onclose = () => {
        setWsConnected(false);
        wsRef.current = null;
        // Schedule reconnect with exponential backoff
        if (!unmounted) {
          console.log(`WebSocket closed, reconnecting in ${backoff}ms...`);
          reconnectTimer = setTimeout(() => {
            backoff = Math.min(backoff * 2, MAX_BACKOFF);
            connect();
          }, backoff);
        }
      };

      wsRef.current = ws;
    };

    connect();

    return () => {
      unmounted = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (wsRef.current) {
        wsRef.current.onclose = null; // prevent reconnect on intentional close
        wsRef.current.close();
      }
    };
  }, []);

  // Polling fallback: when WebSocket is down during a test, poll for completion via REST
  useEffect(() => {
    if (!testId || !testRunning || wsConnected) return;
    let cancelled = false;

    const pollStatus = async () => {
      try {
        const statusData = await getTestStatus(testId);
        if (cancelled) return;

        const st = statusData.status;
        if (st === 'completed' || st === 'stopped' || st === 'failed') {
          if (demoInjectedRef.current) return; // Don't overwrite curated demo results
          // Fetch full results
          try {
            const fullResults = await getTestResults(testId);
            if (cancelled) return;

            // Transform REST response into TestComplete shape
            const testComplete: TestComplete = {
              type: 'test_complete',
              test_id: testId,
              stopped: st === 'stopped',
              target_results: (fullResults.target_results as Record<string, import('@/app/lib/types').TestTargetResult>) || {},
              root_causes: (fullResults.root_causes as import('@/app/lib/types').RootCause[]) || [],
              agent_results: (fullResults.agent_results as import('@/app/lib/types').TestCompleteAgentResult[]) || [],
              evaluation: (fullResults.evaluation as import('@/app/lib/types').EvaluationMetrics) || null,
              summary: (fullResults as Record<string, unknown>).summary as string | null | undefined,
            };

            setTestRunning(false);
            setTestStopping(false);
            setTestResults(testComplete);
            const allAgentKeys = new Set(
              Object.keys(agentUpdatesRef.current).map((k) => `${agentUpdatesRef.current[k].persona}-${agentUpdatesRef.current[k].target_id}`)
            );
            setCompletedAgents(allAgentKeys);
            completedAgentsRef.current = allAgentKeys;
          } catch {
            // Results endpoint may return 400 if still running — ignore
          }
        }
      } catch {
        // Status endpoint may 404 — ignore and retry next poll
      }
    };

    const pollId = setInterval(() => { void pollStatus(); }, 5000);
    // Also poll immediately
    void pollStatus();

    return () => {
      cancelled = true;
      clearInterval(pollId);
    };
  }, [testId, testRunning, wsConnected]);

  // Poll thin persistent flow runtime snapshots while a mission is active.
  useEffect(() => {
    if (!testId || !testRunning) return;
    let cancelled = false;

    const loadFlowRuns = async () => {
      try {
        const response = await apiClient.getFlowRuns(testId);
        if (cancelled) return;

        const byRunId: Record<string, PersistedFlowRunState> = {};
        for (const state of response.runs || []) {
          const runId = state?.run?.run_id;
          if (runId) byRunId[runId] = state;
        }

        setPersistedRunsById(byRunId);
        setPersistenceSnapshotAtMs(Date.now());

        if (
          !recoveredFromPersistence &&
          flowEventCountRef.current === 0 &&
          Object.keys(byRunId).length > 0
        ) {
          setRecoveredFromPersistence(true);
        }
      } catch (error) {
        if (testRunning) {
          console.error('Failed to load persisted flow runs:', error);
        }
      }
    };

    void loadFlowRuns();
    const pollId = setInterval(() => { void loadFlowRuns(); }, 3000);

    return () => {
      cancelled = true;
      clearInterval(pollId);
    };
  }, [testId, testRunning, recoveredFromPersistence]);

  // Fallback: if all agents reported is_done but test_complete never arrived,
  // force the transition after a grace period. This handles the case where
  // _finalize_test throws an exception and the test_complete broadcast is lost.
  // For CI mode, skip this fallback — the CI poll handles completion with full
  // data (including investigation pipeline results that can take minutes).
  useEffect(() => {
    if (!testRunning || !testId || totalAgents === 0) return;
    if (completedAgents.size < totalAgents) return;
    // In CI mode the CI poll will provide full results — don't force empty debrief
    if (runMode === 'ci' && ciPollRef.current) return;
    // All agents done — wait a short grace period for test_complete to arrive
    const timer = setTimeout(() => {
      // Re-check: testRunning may have been cleared by test_complete arriving
      if (!testIdRef.current) return;
      if (demoInjectedRef.current) return; // Don't overwrite curated demo results
      console.warn(
        `All ${totalAgents} agents done but no test_complete received — forcing debrief`
      );
      setTestRunning(false);
      setTestStopping(false);
      setTestResults({
        type: 'test_complete',
        test_id: testId,
        stopped: false,
        error: 'Test finalization timed out on backend',
        target_results: {},
        root_causes: [],
        agent_results: [],
      });
    }, 10_000); // 10s grace period for backend finalization
    return () => clearTimeout(timer);
  }, [testRunning, testId, totalAgents, completedAgents.size, runMode]);

  // Elapsed timer
  useEffect(() => {
    if (testRunning) {
      startTimeRef.current = Date.now();
      timerRef.current = setInterval(() => {
        setElapsed(Math.floor((Date.now() - startTimeRef.current) / 1000));
      }, 1000);
    } else if (timerRef.current) {
      clearInterval(timerRef.current);
    }
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [testRunning]);

  // Demo mode: auto-transition to curated debrief after 3-5 minutes
  useEffect(() => {
    if (!demoMode || !testRunning || !testId) return;

    const delay = Math.random() * 120_000 + 180_000; // 3-5 min
    const timer = setTimeout(async () => {
      // 1. Stop real agents
      demoInjectedRef.current = true;
      try { await apiClient.stopTest(testId); } catch { /* ignore */ }

      // 2. Build curated data before state transitions (avoids closure issues)
      const curatedResults = buildCuratedDemoResults(testId, personas);
      const demoProposals = buildDemoFixProposals(testId);

      // 3. Show "Analyzing Results" spinner (empty results triggers it)
      // NOTE: setTestRunning(false) will trigger this useEffect's cleanup,
      // so the 6s timer below must NOT be tracked by a variable that cleanup
      // could cancel. Using a standalone setTimeout is safe — React 18
      // ignores setState on unmounted components.
      setTestRunning(false);
      setTestStopping(false);
      setTestResults({
        type: 'test_complete',
        test_id: testId,
        stopped: false,
        target_results: {},
        root_causes: [],
        agent_results: [],
      });

      // 4. Seed backend with curated data for fix/PR flow
      fetch(`${API_BASE_URL}/api/fixes/seed-demo`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          test_id: testId,
          root_causes: curatedResults.root_causes,
          fix_proposals: demoProposals,
        }),
      }).catch((err) => console.warn('Demo seed failed:', err));

      // 5. After 6s "analyzing" spinner, inject full curated debrief
      // Standalone setTimeout — not tracked by cleanup (see NOTE above)
      setTimeout(() => {
        setTestResults(curatedResults);
      }, 6000);
    }, delay);

    return () => {
      clearTimeout(timer);
    };
  }, [demoMode, testRunning, testId]);

  // ============================================
  // Handlers
  // ============================================

  const togglePersona = async (id: string, enabled: boolean) => {
    try {
      const updated = await apiClient.togglePersona(id, enabled);
      setPersonas((prev) => prev.map((p) => (p.id === id ? { ...p, ...updated, enabled, icon: p.icon, name: p.name } : p)));
    } catch (error) {
      console.error('Failed to toggle persona:', error);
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
      targets,
      control_target_id: controlTargetId || undefined,
      network_profile: networkProfile,
      device_profile: deviceProfile,
      enabled_persona_ids: enabledPersonaIds,
      ai_instruction: aiInstruction.trim(),
      user_id: user?.id,
      locale,
    };

    try {
      const result = await apiClient.startTest(config);
      setTestId(result.test_id);
      setTestRunning(true);
      setTestResults(null);
      demoInjectedRef.current = false;
      setAgentUpdates({});
      agentUpdatesRef.current = {};
      setCompletedAgents(new Set());
      completedAgentsRef.current = new Set();
      screenshotMapRef.current = {};
      emotionalTimelineRef.current = {};
      flowEventIdsRef.current = new Set();
      flowEventCountRef.current = 0;
      setFlowEventsByRun({});
      setPersistedRunsById({});
      setPersistenceSnapshotAtMs(null);
      setRecoveredFromPersistence(false);
      setRecoveryBannerDismissed(false);
      setElapsed(0);
    } catch (error) {
      console.error('Failed to start test:', error);
      alert('Failed to start test');
    }
  };

  const stopCIPoll = () => {
    if (ciPollRef.current) {
      clearInterval(ciPollRef.current);
      ciPollRef.current = null;
    }
  };

  const startCIPoll = (projectId: string, runId: string, paths: string[]) => {
    stopCIPoll();

    const poll = async () => {
      try {
        const run = await getCIRunResults(projectId, runId);
        setCiRun(run);

        // Map run status to pipeline phase
        const phase = run.status as CIPipelinePhase;
        setCiPhase(phase === 'completed' || phase === 'failed' ? phase : phase);

        if (run.status === 'failed') {
          setCiError(run.error_message || 'CI run failed');
          stopCIPoll();
          return;
        }

        // Bridge to live view: when testing starts and we have a test_id
        if (run.status === 'testing' && run.test_id && !testIdRef.current) {
          setTestId(run.test_id);
          setTestRunning(true);

          // Construct targets from ciTargetPaths to match backend target IDs.
          // The backend CI pipeline creates TestTarget IDs by slugifying paths
          // (e.g., "/signin" -> "signin", "/signinbug" -> "signinbug").
          // We must match these IDs so WebSocket agent_update messages are
          // correctly associated with the right target lanes.
          const pathTargets = paths
            .filter((p) => p.trim())
            .map((p) => {
              const trimmed = p.trim();
              const slug = trimmed.replace(/^\//, '').replace(/\//g, '_') || 'root';
              return {
                id: slug,
                url: trimmed,
                name: trimmed,
                type: 'url' as const,
              };
            });

          if (pathTargets.length > 0) {
            setTargets(pathTargets);
          } else if (selectedProject?.targets?.length) {
            setTargets(selectedProject.targets);
          } else {
            setTargets([{
              id: 'ci_target',
              url: '/',
              name: 'CI Build',
              type: 'url',
            }]);
          }
        }

        if (run.status === 'completed') {
          stopCIPoll();

          // Transform CIRun results → TestComplete and transition to debrief.
          // The CI backend writes results to Supabase but never broadcasts
          // test_complete over WebSocket, so we must handle this directly.
          const testComplete: TestComplete = {
            type: 'test_complete',
            test_id: run.test_id || run.id,
            stopped: false,
            target_results: run.target_results || {},
            root_causes: run.root_causes || [],
            agent_results: run.agent_results || [],
            evaluation: (run as Record<string, unknown>).evaluation as import('@/app/lib/types').EvaluationMetrics | null | undefined,
            summary: (run as Record<string, unknown>).summary as string | null | undefined,
          };

          setTestRunning(false);
          setTestStopping(false);
          setCiPhase('idle');
          setTestResults(testComplete);
        }
      } catch (err) {
        console.error('CI poll error:', err);
      }
    };

    // Poll immediately, then every 3 seconds
    void poll();
    ciPollRef.current = setInterval(() => { void poll(); }, 3000);
  };

  const startCITest = async () => {
    // ── Demo mode: bypass CI pipeline, start live agents against demo app ──
    if (demoMode) {
      const DEMO_BASE = 'http://localhost:5000';
      const demoTargets: TestTarget[] = ciTargetPaths
        .filter((p) => p.trim())
        .map((p) => {
          const trimmed = p.trim();
          const slug = trimmed.replace(/^\//, '').replace(/\//g, '_') || 'root';
          return { id: slug, url: `${DEMO_BASE}${trimmed}`, name: trimmed, type: 'url' as const };
        });

      const config: TestConfig = {
        targets: demoTargets,
        control_target_id: 'signin',
        network_profile: networkProfile,
        device_profile: deviceProfile,
        enabled_persona_ids: personas.filter((p) => p.enabled).map((p) => p.id),
        ai_instruction: aiInstruction.trim(),
        user_id: user?.id,
        locale,
      };

      try {
        const result = await apiClient.startTest(config);
        const currentTestId = result.test_id;
        setTestId(currentTestId);
        setTestResults(null);
        demoInjectedRef.current = true; // Block real results from the start
        setTargets(demoTargets);
        setControlTargetId('signin');
        setAgentUpdates({});
        agentUpdatesRef.current = {};
        setCompletedAgents(new Set());
        completedAgentsRef.current = new Set();
        screenshotMapRef.current = {};
        emotionalTimelineRef.current = {};
        flowEventIdsRef.current = new Set();
        flowEventCountRef.current = 0;
        setFlowEventsByRun({});
        setPersistedRunsById({});
        setPersistenceSnapshotAtMs(null);
        setRecoveredFromPersistence(false);
        setRecoveryBannerDismissed(false);
        setElapsed(0);

        // Simulate CI pipeline phases before showing live battle
        setTestRunning(false); // NOT true — let pipeline play first
        setCiPhase('queued');

        const sleep = (ms: number) => new Promise<void>(r => setTimeout(r, ms));
        (async () => {
          await sleep(1500);
          if (testIdRef.current !== currentTestId) return;
          setCiPhase('cloning');
          await sleep(1500);
          if (testIdRef.current !== currentTestId) return;
          setCiPhase('building');
          await sleep(1500);
          if (testIdRef.current !== currentTestId) return;
          setCiPhase('testing');
          await sleep(1500);
          if (testIdRef.current !== currentTestId) return;
          setTestRunning(true); // show live battle (set first to avoid flash)
          setCiPhase('idle');   // hide pipeline modal
        })();
      } catch (error) {
        console.error('Failed to start demo test:', error);
        alert('Failed to start demo test. Is the demo app running on localhost:5000?');
      }
      return;
    }

    let projectId = selectedProjectId;

    // If no project selected, create a new one from ciRepoUrl and ciTargetPaths
    if (!projectId) {
      if (!ciRepoUrl.trim()) {
        alert('Please enter a repository URL');
        return;
      }
      if (ciTargetPaths.length === 0 || ciTargetPaths.every((p) => !p.trim())) {
        alert('Please add at least one target path');
        return;
      }

      try {
        const newProject = await createProject({
          github_repo: ciRepoUrl.trim(),
          target_paths: ciTargetPaths.filter((p) => p.trim()),
          enabled_persona_ids: enabledPersonas.map((p) => p.id),
        });
        projectId = newProject.id;
        setSelectedProjectId(projectId);
        // Refresh projects list
        const updatedProjects = await getProjects();
        setProjects(updatedProjects);
      } catch (error) {
        console.error('Failed to create project:', error);
        alert('Failed to create project. Check the repository URL and try again.');
        return;
      }
    }

    if (!ciRef.trim()) {
      alert('Please provide a git ref');
      return;
    }

    try {
      // Trigger CI test with target_paths and enabled persona IDs
      // Always pass target_paths to override project defaults if user specified any
      const result = await triggerCITest(projectId, ciRef.trim(), {
        target_paths: ciTargetPaths.filter((p) => p.trim()),
        enabled_persona_ids: enabledPersonas.map((p) => p.id),
      });
      setCiRun(result);
      setCiPhase('queued');
      setCiError(null);

      // Clear all agent state (same resets as startTest)
      setTestResults(null);
      demoInjectedRef.current = false;
      setAgentUpdates({});
      agentUpdatesRef.current = {};
      setCompletedAgents(new Set());
      completedAgentsRef.current = new Set();
      screenshotMapRef.current = {};
      emotionalTimelineRef.current = {};
      flowEventIdsRef.current = new Set();
      flowEventCountRef.current = 0;
      setFlowEventsByRun({});
      setPersistedRunsById({});
      setPersistenceSnapshotAtMs(null);
      setRecoveredFromPersistence(false);
      setRecoveryBannerDismissed(false);
      setElapsed(0);
      setTestId(null);
      setTestRunning(false);

      // Start polling the CI run — pass target paths so the bridge can construct matching targets
      startCIPoll(projectId, result.id, ciTargetPaths.filter((p) => p.trim()));
    } catch (error) {
      console.error('Failed to trigger CI run:', error);
      alert('Failed to trigger CI run');
    }
  };

  const stopTest = async () => {
    if (!testId) return;

    // In demo mode, manually stopping immediately triggers curated debrief
    if (demoMode) {
      demoInjectedRef.current = true;
      try { await apiClient.stopTest(testId); } catch { /* ignore */ }
      setTestRunning(false);
      setTestStopping(false);

      // Show "Analyzing Results" spinner first
      setTestResults({
        type: 'test_complete',
        test_id: testId,
        stopped: false,
        target_results: {},
        root_causes: [],
        agent_results: [],
      });

      // Seed backend with curated data for fix/PR flow
      const curatedResults = buildCuratedDemoResults(testId, personas);
      const demoProposals = buildDemoFixProposals(testId);
      fetch(`${API_BASE_URL}/api/fixes/seed-demo`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          test_id: testId,
          root_causes: curatedResults.root_causes,
          fix_proposals: demoProposals,
        }),
      }).catch((err) => console.warn('Demo seed failed:', err));

      // After 6s "analyzing" spinner, inject full curated debrief
      setTimeout(() => {
        setTestResults(curatedResults);
      }, 6000);
      return;
    }

    try {
      setTestStopping(true);
      await apiClient.stopTest(testId);
    } catch (error) {
      console.error('Failed to stop test:', error);
      setTestStopping(false);
    }
  };

  const handleRunModeChange = (mode: 'live' | 'ci') => {
    setRunMode(mode);
    if (mode === 'live') {
      setCiPhase('idle');
      setCiRun(null);
      setCiError(null);
      stopCIPoll();
    }
  };

  const handleSelectProjectId = (id: string | null) => {
    setSelectedProjectId(id);
    // When a project is selected, populate target paths from project config
    if (id) {
      const project = projects.find((p) => p.id === id);
      if (project?.target_paths && project.target_paths.length > 0) {
        setCiTargetPaths(project.target_paths);
      } else if (project?.target_path) {
        // Fallback to single target_path if target_paths not set
        setCiTargetPaths([project.target_path]);
      }
    } else {
      // Reset to default when deselecting (new project)
      setCiTargetPaths(['/signin']);
    }
  };

  const handleStart = async () => {
    if (runMode === 'ci') {
      await startCITest();
      return;
    }
    await startTest();
  };

  const handleViewLogs = (personaName: string, siteUrl: string, targetId?: string) => {
    const agentKey = `${personaName}-${targetId ?? normalizeUrl(siteUrl)}`;
    const update = agentUpdates[agentKey];
    if (!update?.thought_history?.length) return;

    const targetLabel = targets.find((t) => t.id === update.target_id)?.name;
    const siteLabel = targetLabel || 'Target';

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

  const handleNewMission = () => {
    setTestResults(null);
    setAgentUpdates({});
    agentUpdatesRef.current = {};
    setCompletedAgents(new Set());
    completedAgentsRef.current = new Set();
    screenshotMapRef.current = {};
    emotionalTimelineRef.current = {};
    flowEventIdsRef.current = new Set();
    flowEventCountRef.current = 0;
    setFlowEventsByRun({});
    setPersistedRunsById({});
    setPersistenceSnapshotAtMs(null);
    setRecoveredFromPersistence(false);
    setRecoveryBannerDismissed(false);
    setTestId(null);
    setElapsed(0);
    setCiPhase('idle');
    setCiRun(null);
    setCiError(null);
    setCiFixReviewActive(false);
    setCiFixProposals([]);
    stopCIPoll();
  };

  const handleFixReviewBack = () => {
    setCiFixReviewActive(false);
  };

  const handlePersonasSaved = (newPersonas: Persona[]) => {
    const resolveIcon = (p: Persona): string => {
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
        wei: '/icons/chinese_uncle.png',
        aisha: '/icons/aisha.png',
        siti: '/icons/siti.png',
      };
      return ICON_MAP[nameKey] ?? p.icon;
    };

    const resolved = newPersonas.map((p) => ({ ...p, icon: resolveIcon(p) }));
    setPersonas((prev) => [...prev, ...resolved]);
    setRecruitModalOpen(false);
  };

  const canStartLive =
    enabledCount > 0 &&
    !!aiInstruction.trim() &&
    targets.length > 0 &&
    targets.every((t) => t.url.trim().length > 0);
  const canStartCi =
    !!ciRef.trim() &&
    !projectsLoading &&
    !projectsError &&
    (!!selectedProjectId || (!!ciRepoUrl.trim() && ciTargetPaths.some((p) => p.trim())));
  const canStart = runMode === 'ci' ? canStartCi : canStartLive;

  // ============================================
  // Render
  // ============================================

  return (
    <div className="h-screen flex flex-col bg-background text-text-primary overflow-hidden">
      {/* Header — always visible except during debrief (PostBattleDebrief has its own) */}
      {view !== 'debrief' && (
        <Header wsConnected={wsConnected} testRunning={testRunning} testStopping={testStopping} userEmail={user?.email} onSignOut={signOut} />
      )}

      {/* ── Mission Control Setup ── */}
      {view === 'setup' && (
        <main className="flex-1 overflow-y-auto animate-fade-in">
          <div className="max-w-[1600px] mx-auto p-6">
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              {/* Left column: Tactical Setup */}
              <div className="lg:col-span-3">
                <TacticalSetup
                  runMode={runMode}
                  onRunModeChange={handleRunModeChange}
                  projects={projects}
                  projectsLoading={projectsLoading}
                  projectsError={projectsError}
                  selectedProjectId={selectedProjectId}
                  onSelectProjectId={handleSelectProjectId}
                  ciRef={ciRef}
                  onCiRefChange={setCiRef}
                  ciRepoUrl={ciRepoUrl}
                  onCiRepoUrlChange={setCiRepoUrl}
                  ciTargetPaths={ciTargetPaths}
                  onCiTargetPathsChange={setCiTargetPaths}
                  targets={targets}
                  onTargetsChange={setTargets}
                  controlTargetId={controlTargetId}
                  onControlTargetIdChange={setControlTargetId}
                  networkProfile={networkProfile}
                  onNetworkProfileChange={setNetworkProfile}
                  onDeviceProfileChange={setDeviceProfile}
                  deviceProfile={deviceProfile}
                  aiInstruction={aiInstruction}
                  onAiInstructionChange={setAiInstruction}
                  locale={locale}
                  onLocaleChange={setLocale}
                  disabled={testRunning}
                />
              </div>

              {/* Center column: Agent Roster */}
              <div className="lg:col-span-6">
                <AgentRoster
                  personas={personas}
                  enabledPersonaIds={liveEnabledPersonas.map((p) => p.id)}
                  onTogglePersona={(id) => {
                    const p = personas.find((pp) => pp.id === id);
                    if (p) togglePersona(id, !p.enabled);
                  }}
                  disabled={testRunning}
                  onOpenRecruit={() => setRecruitModalOpen(true)}
                />
              </div>

              {/* Right column: Mission Control */}
              <div className="lg:col-span-3">
                <MissionChat
                  runMode={runMode}
                  targets={targets}
                  networkProfile={networkProfile}
                  deviceProfile={deviceProfile}
                  aiInstruction={aiInstruction}
                  locale={locale}
                  personas={personas}
                  enabledPersonas={enabledPersonas}
                  canStart={canStart}
                  disabled={testRunning}
                  onTargetsChange={setTargets}
                  onNetworkProfileChange={setNetworkProfile}
                  onDeviceProfileChange={setDeviceProfile}
                  onAiInstructionChange={setAiInstruction}
                  onLocaleChange={setLocale}
                  onTogglePersona={togglePersona}
                  onStartTest={handleStart}
                />
              </div>
            </div>
          </div>
        </main>
      )}

      {/* ── Battle View (unified for live + CI) ── */}
      {view === 'battle' && (
        <div className="flex-1 flex flex-col min-h-0 animate-fade-in">
          {/* Pipeline progress: shown for CI before testing starts */}
          {runMode === 'ci' && ciPhase !== 'idle' && !testRunning && (selectedProject || demoMode) && (
            <div className="flex-1 overflow-y-auto">
              <CIPipelineProgress
                project={selectedProject || DEMO_PROJECT}
                ciRef={ciRef || 'demo'}
                phase={ciPhase}
                error={ciError}
                buildLog={ciRun?.build_log}
                onBack={() => {
                  setCiPhase('idle');
                  setCiRun(null);
                  setCiError(null);
                  stopCIPoll();
                }}
              />
            </div>
          )}

          {/* Live battle view: shown once testRunning is true (both live and CI) */}
          {testRunning && (
            <>
              <BattleHeader
                missionName={runMode === 'ci' ? `CI: ${selectedProject?.name || 'Build'}` : aiInstruction.slice(0, 40)}
                elapsedTime={formatElapsed(elapsed)}
                activeAgents={activeAgentCount}
                totalAgents={totalAgents}
                globalFrustration={globalFrustration}
                logTickerEntries={logTickerEntries}
                onAbort={stopTest}
                testRunning={testRunning}
              />
              <div className="flex-1 min-h-0 overflow-y-auto">
                <LiveBrainView
                  agentUpdates={agentUpdates}
                  personas={enabledPersonas}
                  targets={targets}
                  flowEventsByRun={flowEventsByRun}
                  persistedRunsById={persistedRunsById}
                  persistenceSnapshotAtMs={persistenceSnapshotAtMs}
                  testRunning={testRunning}
                  recoveredFromPersistence={recoveredFromPersistence && !recoveryBannerDismissed}
                  onDismissRecoveryBanner={() => setRecoveryBannerDismissed(true)}
                  onViewLogs={handleViewLogs}
                />
              </div>
            </>
          )}
        </div>
      )}

      {/* ── Post-Battle Debrief (or CI Fix Review) ── */}
      {view === 'debrief' && testResults && (
        <div className="flex-1 overflow-y-auto animate-fade-in">
          {ciFixReviewActive && selectedProject ? (
            <CIFixReview
              proposals={ciFixProposals}
              project={selectedProject}
              onBack={handleFixReviewBack}
            />
          ) : (
            <PostBattleDebrief
              results={testResults}
              onNewMission={handleNewMission}
              project={runMode === 'ci' ? selectedProject : null}
              onGenerateFixReview={(proposals) => {
                setCiFixProposals(proposals);
                setCiFixReviewActive(true);
              }}
            />
          )}
        </div>
      )}

      {/* ── Log Modal ── */}
      <LogModal
        open={logModalOpen}
        title={logModalTitle}
        entries={logModalEntries}
        onClose={() => setLogModalOpen(false)}
      />

      {/* ── Recruit Modal ── */}
      <RecruitModal
        open={recruitModalOpen}
        onClose={() => setRecruitModalOpen(false)}
        onPersonasSaved={handlePersonasSaved}
      />

      {/* ── Alert Toasts ── */}
      <AlertToast
        toasts={alertToasts}
        onDismiss={(id) => setAlertToasts((prev) => prev.filter((t) => t.id !== id))}
      />
    </div>
  );
}
