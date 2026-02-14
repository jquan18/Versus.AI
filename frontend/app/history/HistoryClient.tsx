'use client';

import React, { useState, useEffect, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import { useUser, signOut } from '@/lib/auth';
import { createClient as createBrowserSupabase } from '@/lib/supabase/client';

type TestStatus = 'pending' | 'running' | 'completed' | 'failed' | 'stopped';

interface TestRun {
  id: string;
  status: TestStatus;
  targets: { id: string; name?: string | null; url: string }[];
  control_target_id?: string | null;
  network_profile: string;
  device_profile: string;
  ai_instruction: string | null;
  target_results?: Record<string, {
    target_id: string;
    target_name?: string | null;
    url: string;
    is_control: boolean;
    completion_rate: number;
    composite_score?: number | null;
    delta_vs_control?: number | null;
  }>;
  agent_results: AgentResult[];
  root_causes: RootCause[];
  evaluation: EvaluationMetrics | null;
  stopped: boolean;
  started_at: string;
  completed_at: string | null;
  created_at: string;
}

interface AgentResult {
  persona: string;
  site: string;
  completed: boolean;
  quit_reason?: string | null;
  steps_taken: number;
  final_metric_value: number;
  issues_detected: string[];
}

interface RootCause {
  team: string;
  severity: string;
  root_cause: string;
  affected_component: string;
}

interface EvaluationMetrics {
  completion_rate: number;
  issue_detection_rate: number;
  behavioral_diversity: number;
  metric_consistency: number;
  persona_distinctiveness: number;
}

interface HistoryClientProps {
  testRuns: TestRun[];
  error: string | null;
}

const STATUS_STYLES: Record<TestStatus, { bg: string; text: string; label: string }> = {
  pending: { bg: 'bg-text-faint/10', text: 'text-text-faint', label: 'Pending' },
  running: { bg: 'bg-primary/10', text: 'text-primary', label: 'Running' },
  completed: { bg: 'bg-success/10', text: 'text-success', label: 'Completed' },
  failed: { bg: 'bg-danger/10', text: 'text-danger', label: 'Failed' },
  stopped: { bg: 'bg-warning/10', text: 'text-warning', label: 'Stopped' },
};

function StatusBadge({ status }: { status: TestStatus }) {
  const style = STATUS_STYLES[status] || STATUS_STYLES.pending;
  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-mono uppercase tracking-wider ${style.bg} ${style.text} border border-current/20`}>
      <span className="w-1.5 h-1.5 rounded-full bg-current" />
      {style.label}
    </span>
  );
}

function MetricBar({ label, value }: { label: string; value: number }) {
  const pct = Math.round(value * 100);
  const color = pct >= 70 ? 'bg-success' : pct >= 40 ? 'bg-warning' : 'bg-danger';
  return (
    <div className="flex items-center gap-2">
      <span className="font-mono text-[10px] text-text-faint w-16 truncate">{label}</span>
      <div className="flex-1 h-1.5 rounded-full bg-surface-darker overflow-hidden">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="font-mono text-[10px] text-text-muted w-8 text-right">{pct}%</span>
    </div>
  );
}

function formatDate(iso: string) {
  const d = new Date(iso);
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }) +
    ' ' + d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' });
}

function truncateUrl(url: string | undefined | null) {
  if (!url) return '—';
  try {
    return new URL(url).hostname;
  } catch {
    return url.slice(0, 30);
  }
}

export default function HistoryClient({ testRuns: initialRuns, error }: HistoryClientProps) {
  const router = useRouter();
  const { user } = useUser();
  const [filter, setFilter] = useState<'all' | TestStatus>('all');
  const [expanded, setExpanded] = useState<string | null>(null);
  const [testRuns, setTestRuns] = useState<TestRun[]>(initialRuns);

  // Poll for updates every 5s
  const refreshRuns = useCallback(async () => {
    try {
      const supabase = createBrowserSupabase();
      const { data } = await supabase
        .from('test_runs')
        .select('*')
        .order('created_at', { ascending: false })
        .limit(50);
      if (data) setTestRuns(data as TestRun[]);
    } catch {
      // ignore polling errors
    }
  }, []);

  useEffect(() => {
    const interval = setInterval(refreshRuns, 5000);
    return () => clearInterval(interval);
  }, [refreshRuns]);

  const filtered = filter === 'all' ? testRuns : testRuns.filter((t) => t.status === filter);

  const filters: { key: 'all' | TestStatus; label: string }[] = [
    { key: 'all', label: 'All' },
    { key: 'completed', label: 'Completed' },
    { key: 'stopped', label: 'Stopped' },
    { key: 'failed', label: 'Failed' },
  ];

  return (
    <div className="min-h-screen bg-background text-text-primary">
      {/* Header */}
      <header className="sticky top-0 z-40 border-b border-primary/20 bg-surface-darker/90 backdrop-blur-md">
        <div className="absolute top-0 left-0 right-0 h-[1px] bg-gradient-to-r from-transparent via-primary/50 to-transparent" />
        <div className="max-w-[1200px] mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button onClick={() => router.push('/dashboard')} className="flex items-center gap-3 hover:opacity-80 transition-opacity">
              <div className="w-8 h-8 rounded bg-primary/20 border border-primary shadow-glow-sm flex items-center justify-center">
                <span className="material-icons text-primary text-lg">token</span>
              </div>
              <div>
                <h1 className="font-bold text-lg tracking-wider text-white">
                  VERSUS<span className="text-primary">.AI</span>
                </h1>
              </div>
            </button>
            <span className="text-primary/30 mx-2">/</span>
            <span className="font-mono text-xs text-primary uppercase tracking-wider">Mission History</span>
          </div>
          <div className="flex items-center gap-4">
            <button
              onClick={() => router.push('/dashboard')}
              className="font-mono text-xs text-text-muted hover:text-primary transition-colors uppercase tracking-wider"
            >
              Console
            </button>
            {user && (
              <div className="flex items-center gap-3">
                <span className="font-mono text-xs text-text-faint hidden sm:inline">{user.email}</span>
                <button
                  onClick={() => signOut()}
                  className="font-mono text-xs text-text-muted hover:text-danger transition-colors uppercase tracking-wider"
                >
                  Sign Out
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      <main className="max-w-[1200px] mx-auto px-6 py-8">
        {/* Filters */}
        <div className="flex items-center gap-3 mb-8">
          {filters.map((f) => (
            <button
              key={f.key}
              onClick={() => setFilter(f.key)}
              className={`font-mono text-xs uppercase tracking-wider px-4 py-2 rounded-lg border transition-colors ${
                filter === f.key
                  ? 'bg-primary/10 border-primary/30 text-primary'
                  : 'bg-surface-dark border-primary/10 text-text-muted hover:text-primary hover:border-primary/20'
              }`}
            >
              {f.label}
              {f.key === 'all' && <span className="ml-1.5 text-text-faint">({testRuns.length})</span>}
            </button>
          ))}
        </div>

        {error && (
          <div className="bg-danger/10 border border-danger/30 rounded-lg px-4 py-3 mb-6">
            <p className="font-mono text-xs text-danger">Error loading history: {error}</p>
          </div>
        )}

        {filtered.length === 0 && !error && (
          <div className="text-center py-20">
            <span className="material-icons text-5xl text-text-faint/30 mb-4 block">history</span>
            <p className="font-mono text-sm text-text-faint">No test runs found</p>
            <button
              onClick={() => router.push('/dashboard')}
              className="mt-4 font-mono text-xs text-primary hover:underline"
            >
              Launch your first mission
            </button>
          </div>
        )}

        {/* Test run cards */}
        <div className="space-y-4">
          {filtered.map((run) => {
            const isExpanded = expanded === run.id;
            const totalIssues = run.agent_results?.reduce(
              (sum, r) => sum + (r.issues_detected?.length ?? 0),
              0
            ) ?? 0;
            const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
            const targetList = run.targets || [];
            const labelForTarget = (idx: number, t: { name?: string | null; url: string }) =>
              (t.name?.trim() || `Target ${alphabet[idx] || idx + 1}`) as string;
            const targetScores = targetList.map((t, idx) => {
              const tr = run.target_results?.[t.id];
              const score = tr?.composite_score != null
                ? Math.round(tr.composite_score)
                : Math.round((tr?.completion_rate ?? 0) * 100);
              return { id: t.id, label: labelForTarget(idx, t), score };
            });

            return (
              <div
                key={run.id}
                className="bg-surface-dark border border-primary/15 rounded-xl overflow-hidden hover:border-primary/30 transition-colors"
              >
                {/* Card header */}
                <button
                  onClick={() => setExpanded(isExpanded ? null : run.id)}
                  className="w-full px-6 py-4 flex items-center justify-between text-left cursor-pointer"
                >
                  <div className="flex items-center gap-4 min-w-0 flex-1">
                    <StatusBadge status={run.status} />
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 mb-1">
                        <span className="font-mono text-xs text-text-faint">
                          #{run.id.slice(0, 8)}
                        </span>
                        <span className="text-primary/20">|</span>
                        <span className="font-mono text-xs text-text-muted">
                          {formatDate(run.started_at)}
                        </span>
                      </div>
                      <div className="flex items-center gap-2 text-sm flex-wrap">
                        {targetList.map((t, idx) => (
                          <React.Fragment key={t.id}>
                            <span className="text-primary font-medium">
                              {labelForTarget(idx, t)}
                            </span>
                            {idx < targetList.length - 1 && (
                              <span className="text-text-faint">vs</span>
                            )}
                          </React.Fragment>
                        ))}
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-6 flex-shrink-0">
                    {/* Completion rates */}
                    <div className="hidden md:flex items-center gap-4">
                      {targetScores.slice(0, 3).map((t, idx) => (
                        <React.Fragment key={t.id}>
                          <div className="text-center">
                            <p className="font-mono text-lg font-bold text-success">
                              {t.score}%
                            </p>
                            <p className="font-mono text-[9px] text-text-faint uppercase">{t.label}</p>
                          </div>
                          {idx < Math.min(targetScores.length, 3) - 1 && (
                            <span className="text-text-faint text-xs">vs</span>
                          )}
                        </React.Fragment>
                      ))}
                      {targetScores.length > 3 && (
                        <span className="text-[10px] font-mono text-text-faint">+{targetScores.length - 3}</span>
                      )}
                    </div>

                    {/* Issue count */}
                    {totalIssues > 0 && (
                      <div className="flex items-center gap-1 px-2 py-1 bg-danger/10 rounded">
                        <span className="material-icons text-danger text-sm">bug_report</span>
                        <span className="font-mono text-xs text-danger font-bold">{totalIssues}</span>
                      </div>
                    )}

                    <span className={`material-icons text-text-faint transition-transform ${isExpanded ? 'rotate-180' : ''}`}>
                      expand_more
                    </span>
                  </div>
                </button>

                {/* Expanded details */}
                {isExpanded && (
                  <div className="border-t border-primary/10 px-6 py-5 space-y-5 animate-fade-in">
                    {/* Config info */}
                    <div className="flex flex-wrap gap-3">
                      <span className="font-mono text-[10px] text-text-faint bg-surface-darker px-2 py-1 rounded">
                        {run.network_profile}
                      </span>
                      <span className="font-mono text-[10px] text-text-faint bg-surface-darker px-2 py-1 rounded">
                        {run.device_profile}
                      </span>
                      {run.ai_instruction && (
                        <span className="font-mono text-[10px] text-text-faint bg-surface-darker px-2 py-1 rounded truncate max-w-xs">
                          {run.ai_instruction}
                        </span>
                      )}
                    </div>

                    {/* Evaluation bars */}
                    {run.evaluation && (
                      <div className="bg-surface-darker rounded-lg p-4 space-y-2">
                        <p className="font-mono text-[10px] text-text-faint uppercase tracking-wider mb-3">Evaluation Metrics</p>
                        <MetricBar label="Complete" value={run.evaluation.completion_rate} />
                        <MetricBar label="Issues" value={Math.min(1, run.evaluation.issue_detection_rate * 10)} />
                        <MetricBar label="Diversity" value={run.evaluation.behavioral_diversity} />
                        <MetricBar label="Consist." value={run.evaluation.metric_consistency} />
                        <MetricBar label="Distinct" value={run.evaluation.persona_distinctiveness} />
                      </div>
                    )}

                    {/* Agent results */}
                    {run.agent_results && run.agent_results.length > 0 && (
                      <div>
                        <p className="font-mono text-[10px] text-text-faint uppercase tracking-wider mb-3">Agent Results</p>
                        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                          {run.agent_results.map((agent, i) => (
                            <div
                              key={i}
                              className="bg-surface-darker border border-primary/10 rounded-lg p-3"
                            >
                              <div className="flex items-center justify-between mb-2">
                                <span className="font-mono text-xs font-bold text-text-primary">{agent.persona}</span>
                                <span className={`font-mono text-[10px] ${agent.completed ? 'text-success' : 'text-danger'}`}>
                                  {agent.completed ? 'COMPLETED' : 'QUIT'}
                                </span>
                              </div>
                              <p className="font-mono text-[10px] text-text-faint truncate mb-1">
                                {truncateUrl(agent.site)}
                              </p>
                              <div className="flex items-center gap-3 text-[10px] font-mono text-text-muted">
                                <span>{agent.steps_taken} steps</span>
                                <span>metric: {agent.final_metric_value}/10</span>
                              </div>
                              {agent.issues_detected.length > 0 && (
                                <div className="mt-2 space-y-1">
                                  {agent.issues_detected.slice(0, 2).map((issue, j) => (
                                    <p key={j} className="font-mono text-[10px] text-danger/80 truncate">
                                      {issue}
                                    </p>
                                  ))}
                                  {agent.issues_detected.length > 2 && (
                                    <p className="font-mono text-[10px] text-text-faint">
                                      +{agent.issues_detected.length - 2} more
                                    </p>
                                  )}
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Root causes */}
                    {run.root_causes && run.root_causes.length > 0 && (
                      <div>
                        <p className="font-mono text-[10px] text-text-faint uppercase tracking-wider mb-3">Root Causes</p>
                        <div className="space-y-2">
                          {run.root_causes.map((rc, i) => (
                            <div key={i} className="flex items-start gap-3 bg-surface-darker rounded-lg p-3">
                              <span className={`font-mono text-[10px] font-bold px-1.5 py-0.5 rounded ${
                                rc.severity === 'P0' ? 'bg-danger/20 text-danger' :
                                rc.severity === 'P1' ? 'bg-warning/20 text-warning' :
                                'bg-text-faint/20 text-text-faint'
                              }`}>{rc.severity}</span>
                              <div className="min-w-0 flex-1">
                                <p className="font-mono text-xs text-text-primary">{rc.root_cause}</p>
                                <p className="font-mono text-[10px] text-text-faint mt-0.5">
                                  {rc.team} / {rc.affected_component}
                                </p>
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </main>
    </div>
  );
}
