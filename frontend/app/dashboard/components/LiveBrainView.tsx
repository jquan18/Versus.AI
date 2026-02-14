'use client';

import React, { useMemo } from 'react';

import type {
  AgentUpdate,
  AgentThoughtEntry,
  FlowEvent,
  FlowPhase,
  PersistedFlowRunState,
  Persona,
  TestTarget,
} from '../../lib/types';
import { normalizeUrl } from '../../lib/utils';
import SimulatedViewport from './SimulatedViewport';
import FrustrationBar from './FrustrationBar';
import FormattedText from './FormattedText';

const PHASES: FlowPhase[] = ['plan', 'gate', 'execute', 'commit', 'refine'];
const TERMINAL_STATUSES = new Set([
  'completed',
  'terminated_refusal',
  'terminated_error',
  'terminated_abandoned',
  'terminated_policy_block',
  'terminated_confirmation_required',
]);

type PhaseDisplayState = 'pending' | 'active' | 'completed' | 'error';
type ConsistencyState = 'in_sync' | 'lagging' | 'diverged' | 'stale' | 'pending';

interface LiveBrainViewProps {
  personas: Persona[];
  targets: TestTarget[];
  agentUpdates: Record<string, AgentUpdate>;
  flowEventsByRun: Record<string, FlowEvent[]>;
  persistedRunsById: Record<string, PersistedFlowRunState>;
  persistenceSnapshotAtMs: number | null;
  testRunning: boolean;
  recoveredFromPersistence: boolean;
  onDismissRecoveryBanner: () => void;
  onViewLogs: (persona: string, site: string, targetId?: string) => void;
}

interface LaneRunData {
  runId: string;
  persona: string;
  site: string;
  siteLabel: string;
  targetId?: string;
  events: FlowEvent[];
  latestEvent: FlowEvent | null;
  update?: AgentUpdate;
  persisted?: PersistedFlowRunState;
  phaseStates: Record<FlowPhase, PhaseDisplayState>;
  runStatus: string;
  summary: string;
  consistency: ConsistencyState;
}

interface PhaseTimelineEntry {
  phase: FlowPhase;
  state: PhaseDisplayState;
  detail: string;
  timestamp: string | null;
}

function parseTs(ts?: string | null): number {
  if (!ts) return 0;
  const n = Date.parse(ts);
  return Number.isNaN(n) ? 0 : n;
}

function isTerminal(runStatus: string | null | undefined): boolean {
  if (!runStatus) return false;
  return TERMINAL_STATUSES.has(runStatus);
}

function computePhaseStates(events: FlowEvent[]): Record<FlowPhase, PhaseDisplayState> {
  const states: Record<FlowPhase, PhaseDisplayState> = {
    plan: 'pending',
    gate: 'pending',
    execute: 'pending',
    commit: 'pending',
    refine: 'pending',
  };

  for (const event of events) {
    if (!states[event.phase]) continue;
    if (event.phase_status === 'error') {
      states[event.phase] = 'error';
      continue;
    }
    if (event.phase_status === 'end') {
      states[event.phase] = 'completed';
      continue;
    }
    if (event.phase_status === 'start' && states[event.phase] === 'pending') {
      states[event.phase] = 'active';
    }
  }

  const latest = events[events.length - 1];
  if (latest && latest.phase_status === 'start' && !isTerminal(latest.run_status)) {
    const ageMs = Date.now() - parseTs(latest.ts);
    if (ageMs > 1200) {
      const idx = PHASES.indexOf(latest.phase);
      if (idx >= 0 && idx < PHASES.length - 1) {
        const optimistic = PHASES[idx + 1];
        if (states[optimistic] === 'pending') {
          states[optimistic] = 'active';
        }
      }
    }
  }

  return states;
}

function getConsistency(
  latest: FlowEvent | null,
  persisted: PersistedFlowRunState | undefined,
  snapshotAtMs: number | null,
  testRunning: boolean,
): ConsistencyState {
  if (!persisted) return 'pending';
  if (testRunning && snapshotAtMs && Date.now() - snapshotAtMs > 12000) return 'stale';

  const persistedStatus = persisted.run?.status;
  if (!latest?.run_status) {
    return persistedStatus === 'running' ? 'in_sync' : 'pending';
  }

  const liveStatus = latest.run_status;
  if (liveStatus === 'running') {
    if (persistedStatus === 'running') return 'in_sync';
    if (persistedStatus && persistedStatus !== 'running') return 'diverged';
    return 'pending';
  }

  if (persistedStatus === liveStatus) return 'in_sync';
  if (persistedStatus === 'running') return 'lagging';
  if (!persistedStatus) return 'pending';
  return 'diverged';
}

function consistencyMeta(consistency: ConsistencyState): { label: string; className: string } {
  switch (consistency) {
    case 'in_sync':
      return { label: 'DURABLE', className: 'text-success border-success/30 bg-success/10' };
    case 'lagging':
      return { label: 'PERSISTING', className: 'text-warning border-warning/30 bg-warning/10' };
    case 'diverged':
      return { label: 'DIVERGED', className: 'text-danger border-danger/30 bg-danger/10' };
    case 'stale':
      return { label: 'STALE', className: 'text-warning border-warning/30 bg-warning/10' };
    default:
      return { label: 'PENDING', className: 'text-primary border-primary/30 bg-primary/10' };
  }
}

function phaseMeta(state: PhaseDisplayState): { dot: string; text: string } {
  switch (state) {
    case 'completed':
      return { dot: 'bg-success', text: 'text-success' };
    case 'active':
      return { dot: 'bg-primary animate-pulse-fast', text: 'text-primary' };
    case 'error':
      return { dot: 'bg-danger', text: 'text-danger' };
    default:
      return { dot: 'bg-slate-700', text: 'text-text-faint' };
  }
}

function phaseLabel(phase: FlowPhase): string {
  return phase.toUpperCase();
}

function phaseStateLabel(state: PhaseDisplayState): string {
  switch (state) {
    case 'completed':
      return 'DONE';
    case 'active':
      return 'LIVE';
    case 'error':
      return 'BLOCKED';
    default:
      return 'QUEUED';
  }
}

function phaseRowTone(state: PhaseDisplayState): string {
  switch (state) {
    case 'completed':
      return 'border-success/20 bg-success/5';
    case 'active':
      return 'border-primary/35 bg-primary/10';
    case 'error':
      return 'border-danger/25 bg-danger/10';
    default:
      return 'border-slate-700/70 bg-surface-darker/50';
  }
}

function fallbackPhaseDetail(phase: FlowPhase, state: PhaseDisplayState): string {
  if (state === 'pending') return 'Waiting for this step.';
  if (state === 'completed') return `${phaseLabel(phase)} completed.`;
  if (state === 'error') return `${phaseLabel(phase)} failed.`;
  return `${phaseLabel(phase)} in progress.`;
}

function phaseEventDetail(event: FlowEvent | null, phase: FlowPhase, state: PhaseDisplayState): string {
  if (!event) return fallbackPhaseDetail(phase, state);
  if (event.error?.message) return event.error.message;
  if (event.summary && event.summary.trim()) return event.summary.trim();
  if (event.policy?.decision === 'policy_blocked') return 'Blocked by policy gate.';
  if (event.phase_status === 'start') return `${phaseLabel(phase)} started.`;
  if (event.phase_status === 'end') return `${phaseLabel(phase)} finished.`;
  if (event.phase_status === 'error') return `${phaseLabel(phase)} encountered an error.`;
  return fallbackPhaseDetail(phase, state);
}

function buildPhaseTimeline(
  events: FlowEvent[],
  phaseStates: Record<FlowPhase, PhaseDisplayState>,
): Record<FlowPhase, PhaseTimelineEntry> {
  const latestByPhase: Partial<Record<FlowPhase, FlowEvent>> = {};

  for (const event of events) {
    latestByPhase[event.phase] = event;
  }

  return PHASES.reduce((acc, phase) => {
    const event = latestByPhase[phase] ?? null;
    acc[phase] = {
      phase,
      state: phaseStates[phase],
      detail: phaseEventDetail(event, phase, phaseStates[phase]),
      timestamp: event?.ts || null,
    };
    return acc;
  }, {} as Record<FlowPhase, PhaseTimelineEntry>);
}

function formatFlowTime(ts: string | null): string {
  if (!ts) return '--';
  const parsed = Date.parse(ts);
  if (Number.isNaN(parsed)) return '--';
  return new Date(parsed).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

function formatRunStatus(runStatus: string): string {
  return (runStatus || 'running').replace('terminated_', 'halted_').replace(/_/g, ' ');
}

function buildInteractionSummary(data: LaneRunData): {
  headline: string;
  detail: string;
  location: string | null;
  timestamp: string | null;
} {
  const stepLabel = typeof data.update?.step_number === 'number'
    ? `STEP ${data.update.step_number}`
    : 'LATEST STEP';
  const action = data.latestEvent?.tool?.name?.trim()
    || data.latestEvent?.phase?.toUpperCase()
    || 'EXECUTION';
  const detail = data.latestEvent?.summary?.trim()
    || data.update?.thought?.trim()
    || data.summary
    || 'Agent completed the workflow and is syncing the final state.';
  const location = data.update?.current_url
    || data.latestEvent?.tool?.page_after_url
    || data.latestEvent?.tool?.page_before_url
    || data.site
    || null;
  const timestamp = data.latestEvent?.ts || data.update?.timestamp || null;

  return {
    headline: `${stepLabel} • ${action}`,
    detail,
    location,
    timestamp,
  };
}

function runStatusTone(runStatus: string): string {
  if (runStatus === 'running') return 'text-primary';
  if (runStatus === 'completed') return 'text-success';
  if (runStatus.includes('terminated_')) return 'text-danger';
  return 'text-text-faint';
}

function latestThoughtEntry(update?: AgentUpdate): AgentThoughtEntry | null {
  if (!update) return null;
  const timeline = (update.thought_history || []).filter((entry) => !entry.is_summary);
  if (timeline.length > 0) return timeline[timeline.length - 1];
  if (!update.thought && !update.issue_detected) return null;

  return {
    step_number: update.step_number || 0,
    timestamp: update.timestamp,
    current_url: update.current_url || '',
    thought: update.thought || '',
    evaluation: '',
    memory: '',
    next_goal: '',
    action: '',
    metric_value: update.metric_value ?? 0,
    issue_detected: update.issue_detected,
    screenshot: update.screenshot || '',
  };
}

function recentThoughtEntries(update?: AgentUpdate): AgentThoughtEntry[] {
  if (!update) return [];
  return (update.thought_history || [])
    .filter((entry) => !entry.is_summary)
    .slice(-4)
    .reverse();
}

function kpiSummary(runs: LaneRunData[], allEvents: FlowEvent[]): {
  throughput: number;
  blockedRate: number;
  meanLatency: number;
  inSyncRate: number;
} {
  const now = Date.now();
  const commitsLastMinute = allEvents.filter(
    (event) => event.phase === 'commit' && event.phase_status === 'end' && now - parseTs(event.ts) <= 60_000,
  ).length;

  const gateResolved = allEvents.filter(
    (event) => event.phase === 'gate' && (event.phase_status === 'end' || event.phase_status === 'error'),
  );
  const blocked = gateResolved.filter((event) =>
    event.phase_status === 'error' || event.policy?.decision === 'policy_blocked',
  ).length;
  const blockedRate = gateResolved.length > 0 ? blocked / gateResolved.length : 0;

  const latencies = allEvents
    .filter((event) => event.phase === 'execute' && event.phase_status === 'end')
    .map((event) => event.tool?.latency_ms)
    .filter((value): value is number => typeof value === 'number');
  const meanLatency = latencies.length > 0 ? latencies.reduce((sum, n) => sum + n, 0) / latencies.length : 0;

  const syncRuns = runs.filter((run) => run.consistency === 'in_sync').length;
  const inSyncRate = runs.length > 0 ? syncRuns / runs.length : 0;

  return {
    throughput: commitsLastMinute,
    blockedRate,
    meanLatency,
    inSyncRate,
  };
}

function ThoughtStreamPanel({ data }: { data: LaneRunData }) {
  const current = latestThoughtEntry(data.update);
  const recent = recentThoughtEntries(data.update);
  const streamTime = current?.timestamp || data.latestEvent?.ts || null;
  const streamMode = data.runStatus === 'running' ? 'STREAMING' : 'SNAPSHOT';

  return (
    <div className="rounded-lg border border-primary/20 bg-surface-darker/55 p-3 h-[400px] xl:h-[440px] flex flex-col">
      <div className="mb-2 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className={`h-2 w-2 rounded-full ${data.runStatus === 'running' ? 'bg-primary animate-pulse-fast' : 'bg-primary/60'}`} />
          <span className="text-[10px] uppercase tracking-widest text-primary font-mono">Live Thought Stream</span>
        </div>
        <span className="text-[9px] uppercase tracking-widest font-mono text-primary/80">
          {streamMode} • {formatFlowTime(streamTime)}
        </span>
      </div>

      {current ? (
        <div className="space-y-2 overflow-y-auto pr-1 flex-1 min-h-0">
          <div className="flex items-center justify-between gap-2 text-[10px] font-mono">
            <span className="uppercase tracking-widest text-primary">Step {current.step_number || 0}</span>
            <span className="text-text-faint truncate">{current.current_url || data.update?.current_url || data.site}</span>
          </div>

          {current.thought && (
            <div>
              <span className="text-xs font-mono font-medium text-primary">Thought:</span>
              <FormattedText text={current.thought} className="mt-0.5 text-xs text-text-muted leading-relaxed" />
            </div>
          )}

          {current.memory && (
            <div>
              <span className="text-xs font-mono font-medium text-primary">Memory:</span>
              <FormattedText text={current.memory} className="mt-0.5 text-xs text-text-muted leading-relaxed" />
            </div>
          )}

          {current.next_goal && (
            <div>
              <span className="text-xs font-mono font-medium text-success">Next Goal:</span>{' '}
              <span className="text-xs text-text-muted">{current.next_goal}</span>
            </div>
          )}

          <div className="flex items-center gap-3 border-t border-primary/10 pt-2">
            <span className="text-[10px] font-mono px-2 py-0.5 rounded-full border border-warning/30 bg-warning/10 text-warning">
              {Math.min(10, Math.max(0, current.metric_value ?? 0)).toFixed(1)}/10
            </span>
            {current.issue_detected && (
              <span className="text-[10px] text-danger font-mono inline-flex items-center gap-1">
                <span className="material-icons text-xs">warning</span>
                {current.issue_detected}
              </span>
            )}
          </div>

          {recent.length > 1 && (
            <div className="border-t border-primary/10 pt-2">
              <div className="text-[10px] uppercase tracking-widest text-text-faint font-mono mb-1">Recent Steps</div>
              <div className="space-y-1">
                {recent.slice(1).map((entry) => (
                  <div key={`${entry.step_number}-${entry.timestamp}`} className="text-[11px] text-text-secondary flex items-start gap-2">
                    <span className="text-primary/70 font-mono shrink-0">#{entry.step_number}</span>
                    <span className="line-clamp-1">{entry.thought || entry.action || entry.next_goal || 'Processing...'}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="flex-1 min-h-[170px] flex items-center justify-center text-xs text-text-faint font-mono">
          Awaiting streamed thought output...
        </div>
      )}
    </div>
  );
}

function BrainLaneCard({
  data,
  onViewLogs,
}: {
  data: LaneRunData;
  onViewLogs: () => void;
}) {
  const consistency = consistencyMeta(data.consistency);
  const phaseTimeline = buildPhaseTimeline(data.events, data.phaseStates);
  const allPhasesGreen = PHASES.every((phase) => data.phaseStates[phase] === 'completed');
  const interactionSummary = buildInteractionSummary(data);
  const activePhase = PHASES.find((phase) => data.phaseStates[phase] === 'active');
  const liveActivity = data.latestEvent?.error?.message
    || data.latestEvent?.summary?.trim()
    || (activePhase ? `${phaseLabel(activePhase)} in progress.` : data.summary || 'Awaiting flow events...');

  return (
    <article
      className="bg-surface-dark border rounded-lg p-4 shadow-lg relative overflow-hidden transition-all border-primary/20 hover:border-primary/40"
      aria-label={`Agent execution lane for ${data.persona} on ${data.siteLabel}`}
    >
      <div className="absolute top-0 left-0 w-full h-1 bg-gradient-to-r from-transparent via-primary/50 to-transparent" />

      <div className="flex items-start justify-between gap-3 mb-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="material-icons text-primary text-sm">memory</span>
            <h3 className="text-sm font-bold text-white">{data.persona}</h3>
          </div>
          <p className="text-[10px] uppercase tracking-widest text-text-faint font-mono mt-1">
            {data.siteLabel} • {data.runId.slice(0, 16)}
          </p>
        </div>
        <span className={`text-[10px] font-mono font-bold px-2 py-1 border rounded-full ${consistency.className}`}>
          {consistency.label}
        </span>
      </div>

      {allPhasesGreen ? (
        <div className="mb-3 rounded-lg border border-primary/45 bg-gradient-to-r from-primary/20 via-primary/10 to-primary/5 px-3 py-2.5 shadow-[0_0_24px_rgba(13,166,242,0.14)]">
          <div className="mb-1 flex items-center justify-between gap-2">
            <span className="text-[10px] uppercase tracking-widest text-primary font-mono">Live Summary</span>
            <span className="text-[9px] uppercase tracking-widest font-mono text-primary/90">
              {formatFlowTime(interactionSummary.timestamp)}
            </span>
          </div>
          <p className="text-[10px] uppercase tracking-widest font-mono text-primary/90">{interactionSummary.headline}</p>
          <p className="mt-1 text-xs text-white/95 leading-snug line-clamp-2">{interactionSummary.detail}</p>
          {interactionSummary.location && (
            <p className="mt-1 text-[10px] text-primary/85 font-mono truncate">On: {interactionSummary.location}</p>
          )}
        </div>
      ) : (
        <div className="mb-3 rounded-lg border border-primary/20 bg-surface-darker/55 p-2.5">
          <div className="mb-2 flex items-center justify-between gap-2">
            <span className="text-[10px] uppercase tracking-widest text-text-faint font-mono">Agent Steps</span>
            <span className={`text-[9px] font-mono uppercase tracking-widest ${runStatusTone(data.runStatus)}`}>
              {activePhase ? `${phaseLabel(activePhase)} LIVE` : formatRunStatus(data.runStatus)}
            </span>
          </div>
          <div className="space-y-1.5">
            {PHASES.map((phase, index) => {
              const step = phaseTimeline[phase];
              const meta = phaseMeta(step.state);
              return (
                <div
                  key={phase}
                  className={`grid grid-cols-[auto_minmax(0,1fr)_auto] items-start gap-2 rounded-md border px-2 py-1.5 ${phaseRowTone(step.state)}`}
                >
                  <span className={`mt-1 h-2.5 w-2.5 rounded-full ${meta.dot}`} />
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className={`text-[9px] uppercase tracking-widest font-mono ${meta.text}`}>
                        {index + 1}. {phaseLabel(phase)}
                      </span>
                      <span className={`text-[8px] uppercase tracking-widest font-mono ${meta.text}`}>
                        {phaseStateLabel(step.state)}
                      </span>
                    </div>
                    <p className="text-[11px] text-text-secondary leading-snug line-clamp-1">{step.detail}</p>
                  </div>
                  <span className="text-[9px] font-mono text-text-faint pt-0.5">{formatFlowTime(step.timestamp)}</span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      <div className="grid grid-cols-12 gap-3">
        <div className="col-span-4">
          <SimulatedViewport screenshot={data.update?.screenshot} isCritical={data.runStatus.includes('terminated')} />
        </div>
        <div className="col-span-8 flex flex-col gap-2 min-h-[420px]">
          <div className="text-[10px] uppercase tracking-widest text-text-faint font-mono">Current Activity</div>
          <p className="text-xs text-text-secondary line-clamp-2">{liveActivity}</p>
          <div className="flex items-center justify-between gap-2">
            <span className={`text-[10px] font-mono uppercase tracking-widest ${runStatusTone(data.runStatus)}`}>
              {formatRunStatus(data.runStatus)}
            </span>
            <button
              className="text-[10px] font-mono text-primary/80 hover:text-primary uppercase tracking-wider cursor-pointer"
              onClick={onViewLogs}
              aria-label={`View logs for ${data.persona}`}
            >
              View Logs →
            </button>
          </div>
          <FrustrationBar value={data.update?.metric_value ?? 0} showLabel size="sm" />
          <ThoughtStreamPanel data={data} />
        </div>
      </div>
    </article>
  );
}

export default function LiveBrainView({
  personas,
  targets,
  agentUpdates,
  flowEventsByRun,
  persistedRunsById,
  persistenceSnapshotAtMs,
  testRunning,
  recoveredFromPersistence,
  onDismissRecoveryBanner,
  onViewLogs,
}: LiveBrainViewProps) {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
  const targetLabelById = useMemo(() => {
    const map = new Map<string, string>();
    targets.forEach((t, idx) => {
      map.set(t.id, t.name?.trim() || `Target ${alphabet[idx] || idx + 1}`);
    });
    return map;
  }, [targets]);
  const targetByUrl = useMemo(() => {
    const map = new Map<string, TestTarget>();
    targets.forEach((t) => {
      map.set(normalizeUrl(t.url), t);
    });
    return map;
  }, [targets]);
  const targetById = useMemo(() => {
    const map = new Map<string, TestTarget>();
    targets.forEach((t) => {
      map.set(t.id, t);
    });
    return map;
  }, [targets]);

  // Resolve a target from a site URL. First tries exact URL match,
  // then falls back to path-based slug matching (needed for CI mode where
  // targets have path-only URLs like "/signin" but flow events have full
  // URLs like "http://localhost:PORT/signin").
  const resolveTarget = (siteUrl: string): TestTarget | undefined => {
    const normalized = normalizeUrl(siteUrl);
    // 1. Exact URL match
    const exact = targetByUrl.get(normalized);
    if (exact) return exact;
    // 2. Path-based slug match (extract path, slugify, match target ID)
    try {
      const url = new URL(siteUrl);
      const pathSlug = url.pathname.replace(/^\//, '').replace(/\//g, '_') || 'root';
      const bySlug = targetById.get(pathSlug);
      if (bySlug) return bySlug;
    } catch {
      // siteUrl might not be a full URL — try treating it as a path
      const pathSlug = siteUrl.replace(/^\//, '').replace(/\//g, '_') || 'root';
      const bySlug = targetById.get(pathSlug);
      if (bySlug) return bySlug;
    }
    return undefined;
  };

  const allRuns = useMemo(() => {
    const runsByKey: Record<string, LaneRunData> = {};

    for (const [runId, events] of Object.entries(flowEventsByRun)) {
      const sorted = [...events].sort((a, b) => parseTs(a.ts) - parseTs(b.ts));
      const latest = sorted[sorted.length - 1] ?? null;
      const persona = latest?.persona || persistedRunsById[runId]?.run?.persona || 'Unknown Persona';
      const site = latest?.site || persistedRunsById[runId]?.run?.site || '';
      const target = resolveTarget(site);
      const targetId = target?.id;
      const updateKey = targetId ? `${persona}-${targetId}` : `${persona}-${normalizeUrl(site)}`;
      const runStatus = latest?.run_status || persistedRunsById[runId]?.run?.status || 'running';
      const phaseStates = computePhaseStates(sorted);
      const summary = latest?.summary || (persistedRunsById[runId]?.run?.terminal_reason ?? 'Awaiting execution...');
      const consistency = getConsistency(latest, persistedRunsById[runId], persistenceSnapshotAtMs, testRunning);
      const update = agentUpdates[updateKey];
      const resolvedTargetId = update?.target_id || targetId;
      const siteLabel = resolvedTargetId
        ? targetLabelById.get(resolvedTargetId) || 'Target'
        : (target?.name || 'Target');

      runsByKey[runId] = {
        runId,
        persona,
        site,
        siteLabel,
        targetId: resolvedTargetId,
        events: sorted,
        latestEvent: latest,
        update,
        persisted: persistedRunsById[runId],
        phaseStates,
        runStatus,
        summary,
        consistency,
      };
    }

    for (const [runId, persisted] of Object.entries(persistedRunsById)) {
      if (runsByKey[runId]) continue;
      const persona = persisted.run.persona || 'Unknown Persona';
      const site = persisted.run.site || '';
      const target = resolveTarget(site);
      const targetId = target?.id;
      const updateKey = targetId ? `${persona}-${targetId}` : `${persona}-${normalizeUrl(site)}`;
      const update = agentUpdates[updateKey];
      const resolvedTargetId = update?.target_id || targetId;
      const siteLabel = resolvedTargetId
        ? targetLabelById.get(resolvedTargetId) || 'Target'
        : (target?.name || 'Target');
      runsByKey[runId] = {
        runId,
        persona,
        site,
        siteLabel,
        targetId: resolvedTargetId,
        events: [],
        latestEvent: null,
        update,
        persisted,
        phaseStates: {
          plan: 'pending',
          gate: 'pending',
          execute: 'pending',
          commit: 'pending',
          refine: 'pending',
        },
        runStatus: persisted.run.status || 'running',
        summary: persisted.run.terminal_reason || 'Recovered from persistence',
        consistency: getConsistency(null, persisted, persistenceSnapshotAtMs, testRunning),
      };
    }

    for (const persona of personas) {
      for (const [idx, target] of targets.entries()) {
        const keyPersona = persona.name;
        const exists = Object.values(runsByKey).some(
          (run) => run.persona === keyPersona && run.targetId === target.id,
        );
        if (exists) continue;

        const syntheticRunId = `pending:${persona.id}:${target.id}`;
        const siteLabel = target.name?.trim() || `Target ${alphabet[idx] || idx + 1}`;
        const updateKey = `${persona.name}-${target.id}`;
        runsByKey[syntheticRunId] = {
          runId: syntheticRunId,
          persona: persona.name,
          site: target.url,
          siteLabel,
          targetId: target.id,
          events: [],
          latestEvent: null,
          update: agentUpdates[updateKey],
          persisted: undefined,
          phaseStates: {
            plan: 'pending',
            gate: 'pending',
            execute: 'pending',
            commit: 'pending',
            refine: 'pending',
          },
          runStatus: 'running',
          summary: 'Awaiting flow initialization...',
          consistency: 'pending',
        };
      }
    }

    return Object.values(runsByKey).sort((a, b) => a.persona.localeCompare(b.persona));
  }, [agentUpdates, flowEventsByRun, persistedRunsById, personas, persistenceSnapshotAtMs, targetByUrl, targetById, targetLabelById, targets, testRunning]);

  const allEvents = useMemo(() => Object.values(flowEventsByRun).flat(), [flowEventsByRun]);
  const kpi = kpiSummary(allRuns, allEvents);

  return (
    <div className="cyber-grid min-h-[calc(100vh-8rem)] p-6">
      {recoveredFromPersistence && (
        <div className="mb-4 border border-warning/30 bg-warning/10 rounded-lg px-4 py-2 flex items-center justify-between gap-3">
          <div className="text-xs font-mono uppercase tracking-widest text-warning">
            Recovered From Persistence Snapshot
          </div>
          <button
            className="text-[10px] font-mono uppercase tracking-widest text-warning hover:text-white cursor-pointer"
            onClick={onDismissRecoveryBanner}
            aria-label="Dismiss recovery notification"
          >
            Dismiss
          </button>
        </div>
      )}

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
        <div className="bg-surface-dark border border-primary/20 rounded-lg p-3">
          <div className="text-[10px] uppercase tracking-widest text-text-faint font-mono">Flow Throughput</div>
          <div className="text-lg text-primary font-bold font-mono">{kpi.throughput}/min</div>
        </div>
        <div className="bg-surface-dark border border-primary/20 rounded-lg p-3">
          <div className="text-[10px] uppercase tracking-widest text-text-faint font-mono">Blocked Rate</div>
          <div className="text-lg text-warning font-bold font-mono">{(kpi.blockedRate * 100).toFixed(1)}%</div>
        </div>
        <div className="bg-surface-dark border border-primary/20 rounded-lg p-3">
          <div className="text-[10px] uppercase tracking-widest text-text-faint font-mono">Mean Execute</div>
          <div className="text-lg text-white font-bold font-mono">{Math.round(kpi.meanLatency)}ms</div>
        </div>
        <div className="bg-surface-dark border border-primary/20 rounded-lg p-3">
          <div className="text-[10px] uppercase tracking-widest text-text-faint font-mono">In Sync Runs</div>
          <div className="text-lg text-success font-bold font-mono">{(kpi.inSyncRate * 100).toFixed(0)}%</div>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        {targets.map((target, idx) => {
          const label = target.name?.trim() || `Target ${alphabet[idx] || idx + 1}`;
          const runs = allRuns.filter((run) => run.targetId === target.id);
          return (
            <section key={target.id} className="space-y-3">
              <div className="flex items-center gap-2 mb-1">
                <span className="w-5 h-5 rounded bg-primary/20 border border-primary/40 flex items-center justify-center text-[10px] font-mono font-bold text-primary">
                  {alphabet[idx] || idx + 1}
                </span>
                <h2 className="text-sm font-bold uppercase tracking-wider text-white">{label}</h2>
              </div>
              {runs.map((run) => (
                <BrainLaneCard
                  key={run.runId}
                  data={run}
                  onViewLogs={() => onViewLogs(run.persona, run.site, run.targetId)}
                />
              ))}
            </section>
          );
        })}
      </div>
    </div>
  );
}
