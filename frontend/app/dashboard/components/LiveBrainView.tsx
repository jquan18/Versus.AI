'use client';

import React, { useMemo, useState } from 'react';

import type {
  AgentUpdate,
  FlowEvent,
  FlowPhase,
  PersistedFlowRunState,
  Persona,
  TestTarget,
} from '../../lib/types';
import { normalizeUrl } from '../../lib/utils';
import SimulatedViewport from './SimulatedViewport';
import FrustrationBar from './FrustrationBar';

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

function runStatusTone(runStatus: string): string {
  if (runStatus === 'running') return 'text-primary';
  if (runStatus === 'completed') return 'text-success';
  if (runStatus.includes('terminated_')) return 'text-danger';
  return 'text-text-faint';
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

function BrainLaneCard({
  data,
  selected,
  onSelect,
  onViewLogs,
}: {
  data: LaneRunData;
  selected: boolean;
  onSelect: () => void;
  onViewLogs: () => void;
}) {
  const consistency = consistencyMeta(data.consistency);

  return (
    <article
      className={`bg-surface-dark border rounded-lg p-4 shadow-lg relative overflow-hidden cursor-pointer transition-all ${
        selected ? 'border-primary/60 shadow-glow-sm' : 'border-primary/20 hover:border-primary/40'
      }`}
      onClick={onSelect}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          onSelect();
        }
      }}
      aria-label={`Open flow inspector for ${data.persona} on ${data.siteLabel}`}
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

      <div className="grid grid-cols-5 gap-1 mb-3">
        {PHASES.map((phase) => {
          const meta = phaseMeta(data.phaseStates[phase]);
          return (
            <div key={phase} className="flex flex-col items-center gap-1">
              <span className={`w-2.5 h-2.5 rounded-full ${meta.dot}`} />
              <span className={`text-[9px] uppercase tracking-widest font-mono ${meta.text}`}>{phase}</span>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-12 gap-3">
        <div className="col-span-4">
          <SimulatedViewport screenshot={data.update?.screenshot} isCritical={data.runStatus.includes('terminated')} />
        </div>
        <div className="col-span-8 space-y-2">
          <div className="text-[10px] uppercase tracking-widest text-text-faint font-mono">Summary</div>
          <p className="text-xs text-text-secondary line-clamp-2">{data.summary || 'Awaiting flow events...'}</p>
          <div className="flex items-center justify-between gap-2">
            <span className={`text-[10px] font-mono uppercase tracking-widest ${runStatusTone(data.runStatus)}`}>
              {data.runStatus || 'running'}
            </span>
            <button
              className="text-[10px] font-mono text-primary/80 hover:text-primary uppercase tracking-wider cursor-pointer"
              onClick={(e) => {
                e.stopPropagation();
                onViewLogs();
              }}
              aria-label={`View logs for ${data.persona}`}
            >
              View Logs →
            </button>
          </div>
          <FrustrationBar value={data.update?.metric_value ?? 0} showLabel size="sm" />
        </div>
      </div>
    </article>
  );
}

function BrainInspector({ data }: { data: LaneRunData | null }) {
  if (!data) {
    return (
      <aside className="bg-surface-dark border border-primary/20 rounded-lg p-4 h-full min-h-[500px]">
        <div className="text-[10px] uppercase tracking-widest text-text-faint font-mono mb-2">Flow Inspector</div>
        <p className="text-sm text-text-muted">Select an agent lane to inspect flow trace and persisted runtime state.</p>
      </aside>
    );
  }

  const consistency = consistencyMeta(data.consistency);

  return (
    <aside className="bg-surface-dark border border-primary/20 rounded-lg p-4 h-full min-h-[500px] sticky top-4">
      <div className="flex items-center justify-between gap-2 mb-3">
        <div>
          <div className="text-sm text-white font-bold">{data.persona}</div>
          <div className="text-[10px] uppercase tracking-widest text-text-faint font-mono">{data.siteLabel}</div>
        </div>
        <span className={`text-[10px] font-mono font-bold px-2 py-1 border rounded-full ${consistency.className}`}>
          {consistency.label}
        </span>
      </div>

      <div className="text-[10px] uppercase tracking-widest text-text-faint font-mono mb-2">Trace</div>
      <div className="max-h-60 overflow-y-auto space-y-2 pr-1">
        {data.events.slice(-20).reverse().map((event) => (
          <div key={event.event_id} className="border border-slate-700 rounded p-2 bg-surface-darker/60">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[10px] uppercase tracking-widest font-mono text-primary">
                {event.phase} • {event.phase_status}
              </span>
              <span className="text-[9px] font-mono text-text-faint">{new Date(event.ts).toLocaleTimeString()}</span>
            </div>
            {event.summary && <p className="text-xs text-text-secondary mt-1">{event.summary}</p>}
            {event.error?.message && <p className="text-xs text-danger mt-1">{event.error.message}</p>}
          </div>
        ))}
        {data.events.length === 0 && <p className="text-xs text-text-faint">No flow events yet.</p>}
      </div>

      <div className="h-px bg-primary/10 my-3" />

      <div className="text-[10px] uppercase tracking-widest text-text-faint font-mono mb-2">Persistent State</div>
      {data.persisted ? (
        <div className="space-y-2">
          <div className="text-xs text-text-secondary">
            Status: <span className={runStatusTone(data.persisted.run.status || '')}>{data.persisted.run.status || 'unknown'}</span>
          </div>
          <div className="text-xs text-text-secondary">Plan Revision: {data.persisted.run.plan_revision ?? '-'}</div>
          <div className="text-xs text-text-secondary">Current Step: {data.persisted.run.current_step_id ?? '-'}</div>
          <div className="text-xs text-text-secondary">Persona/Task Versions: {data.persisted.run.persona_version ?? '-'} / {data.persisted.run.task_version ?? '-'}</div>
          <div className="max-h-36 overflow-y-auto border border-slate-700 rounded bg-surface-darker/60 p-2 space-y-1">
            {data.persisted.steps.map((step) => (
              <div key={step.step_id} className="flex items-center justify-between gap-2 text-[10px] font-mono">
                <span className="text-text-muted">{step.step_id}</span>
                <span className={runStatusTone(step.status || '')}>{step.status || 'unknown'}</span>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <p className="text-xs text-text-faint">Persistence snapshot pending for this run.</p>
      )}
    </aside>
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
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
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

  const allRuns = useMemo(() => {
    const runsByKey: Record<string, LaneRunData> = {};

    for (const [runId, events] of Object.entries(flowEventsByRun)) {
      const sorted = [...events].sort((a, b) => parseTs(a.ts) - parseTs(b.ts));
      const latest = sorted[sorted.length - 1] ?? null;
      const persona = latest?.persona || persistedRunsById[runId]?.run?.persona || 'Unknown Persona';
      const site = latest?.site || persistedRunsById[runId]?.run?.site || '';
      const normalizedSite = normalizeUrl(site);
      const target = targetByUrl.get(normalizedSite);
      const targetId = target?.id;
      const updateKey = targetId ? `${persona}-${targetId}` : `${persona}-${normalizedSite}`;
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
      const normalizedSite = normalizeUrl(site);
      const target = targetByUrl.get(normalizedSite);
      const targetId = target?.id;
      const updateKey = targetId ? `${persona}-${targetId}` : `${persona}-${normalizedSite}`;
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
  }, [agentUpdates, flowEventsByRun, persistedRunsById, personas, persistenceSnapshotAtMs, targetByUrl, targetLabelById, targets, testRunning]);

  const selected = allRuns.find((run) => run.runId === selectedRunId) || allRuns[0] || null;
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

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        {targets.map((target, idx) => {
          const label = target.name?.trim() || `Target ${alphabet[idx] || idx + 1}`;
          const runs = allRuns.filter((run) => run.targetId === target.id);
          return (
            <section key={target.id} className="xl:col-span-4 space-y-3">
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
                  selected={selected?.runId === run.runId}
                  onSelect={() => setSelectedRunId(run.runId)}
                  onViewLogs={() => onViewLogs(run.persona, run.site, run.targetId)}
                />
              ))}
            </section>
          );
        })}

        <section className="xl:col-span-4">
          <BrainInspector data={selected} />
        </section>
      </div>
    </div>
  );
}
