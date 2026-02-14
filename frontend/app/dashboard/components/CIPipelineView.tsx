'use client';

import { useEffect, useState, useCallback } from 'react';
import type { CIRun, TestTargetResult } from '../../lib/types';
import { getProjectRuns } from '../../lib/api';

const PIPELINE_STEPS = ['queued', 'cloning', 'building', 'testing', 'completed'] as const;

const STEP_LABELS: Record<string, string> = {
  queued: 'Queued',
  cloning: 'Clone',
  building: 'Build',
  testing: 'Test',
  completed: 'Done',
};

const STEP_ICONS: Record<string, string> = {
  queued: 'schedule',
  cloning: 'download',
  building: 'build',
  testing: 'science',
  completed: 'check_circle',
};

// Map all statuses to pipeline step index (for progress)
const STATUS_INDEX: Record<string, number> = {
  queued: 0,
  cloning: 1,
  building: 2,
  serving: 3,  // between building and testing
  testing: 3,
  completed: 4,
  failed: -1,
};

function scoreForTarget(tr: TestTargetResult): number {
  return tr.composite_score != null ? Math.round(tr.composite_score) : Math.round(tr.completion_rate * 100);
}

interface CIPipelineViewProps {
  projectId: string;
}

export default function CIPipelineView({ projectId }: CIPipelineViewProps) {
  const [runs, setRuns] = useState<CIRun[]>([]);
  const [loading, setLoading] = useState(true);

  const loadRuns = useCallback(async () => {
    try {
      const data = await getProjectRuns(projectId, 5);
      setRuns(data);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    loadRuns();
    const interval = setInterval(loadRuns, 5000);
    return () => clearInterval(interval);
  }, [loadRuns]);

  if (loading) {
    return (
      <div className="p-4 bg-surface-dark/40 rounded-lg border border-primary/10">
        <div className="text-text-muted text-sm">Loading pipeline...</div>
      </div>
    );
  }

  if (runs.length === 0) {
    return (
      <div className="p-4 bg-surface-dark/40 rounded-lg border border-primary/10">
        <div className="text-text-muted text-sm text-center py-4">
          No CI runs yet. Push to your repo or trigger manually from{' '}
          <a href={`/projects/${projectId}`} className="text-primary hover:underline">
            project settings
          </a>
          .
        </div>
      </div>
    );
  }

  const latestRun = runs[0];

  return (
    <div className="space-y-3">
      {/* Latest run pipeline visualization */}
      <div className="p-4 bg-surface-dark/40 rounded-lg border border-primary/10">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2 text-sm">
            <span className="text-text-muted">Latest:</span>
            <span className="font-mono text-primary text-xs">
              {latestRun.github_sha?.slice(0, 8) || 'manual'}
            </span>
            {latestRun.github_ref && (
              <span className="text-text-faint text-xs">
                {latestRun.github_ref.replace('refs/heads/', '').replace('refs/tags/', '')}
              </span>
            )}
          </div>
          <a
            href={`/projects/${projectId}`}
            className="text-xs text-text-muted hover:text-primary transition"
          >
            View all
          </a>
        </div>

        {/* Horizontal pipeline steps */}
        <div className="flex items-center gap-1">
          {PIPELINE_STEPS.map((step, i) => {
            const currentIndex = STATUS_INDEX[latestRun.status] ?? -1;
            const isFailed = latestRun.status === 'failed';
            const isActive = currentIndex === i && !isFailed;
            const isPast = currentIndex > i && !isFailed;
            const isDone = step === 'completed' && latestRun.status === 'completed';

            return (
              <div key={step} className="flex-1 flex flex-col items-center gap-1">
                {/* Step indicator */}
                <div
                  className={`w-8 h-8 rounded-full flex items-center justify-center border transition-all ${
                    isFailed
                      ? 'bg-danger/20 border-danger/40 text-danger'
                      : isDone
                        ? 'bg-success/20 border-success/40 text-success'
                        : isActive
                          ? 'bg-primary/20 border-primary/40 text-primary animate-pulse'
                          : isPast
                            ? 'bg-success/20 border-success/40 text-success'
                            : 'bg-surface-darker border-primary/10 text-text-faint'
                  }`}
                >
                  <span className="material-icons text-sm">
                    {isFailed && currentIndex <= i
                      ? 'close'
                      : isPast || isDone
                        ? 'check'
                        : STEP_ICONS[step]}
                  </span>
                </div>
                {/* Step label */}
                <span
                  className={`text-[10px] font-mono ${
                    isActive ? 'text-primary' : isPast || isDone ? 'text-success' : 'text-text-faint'
                  }`}
                >
                  {STEP_LABELS[step]}
                </span>
                {/* Connector line */}
                {i < PIPELINE_STEPS.length - 1 && (
                  <div
                    className={`absolute h-0.5 ${
                      isPast ? 'bg-success' : isFailed ? 'bg-danger/30' : 'bg-primary/10'
                    }`}
                    style={{ display: 'none' }}
                  />
                )}
              </div>
            );
          })}
        </div>

        {/* Progress bar underneath */}
        <div className="flex gap-1 mt-2">
          {PIPELINE_STEPS.map((step, i) => {
            const currentIndex = STATUS_INDEX[latestRun.status] ?? -1;
            const isFailed = latestRun.status === 'failed';
            const isActive = currentIndex === i && !isFailed;
            const isPast = currentIndex > i && !isFailed;
            const isDone = step === 'completed' && latestRun.status === 'completed';

            return (
              <div
                key={step}
                className={`flex-1 h-1 rounded-full ${
                  isFailed
                    ? 'bg-danger/30'
                    : isDone
                      ? 'bg-success'
                      : isActive
                        ? 'bg-primary animate-pulse'
                        : isPast
                          ? 'bg-success'
                          : 'bg-surface-darker'
                }`}
              />
            );
          })}
        </div>

        {/* Results summary if completed */}
        {latestRun.status === 'completed' && latestRun.target_results && (
          <div className="mt-3 flex items-center gap-4 text-xs">
            {Object.values(latestRun.target_results).slice(0, 2).map((tr) => (
              <div key={tr.target_id} className="flex items-center gap-1">
                <span className="text-text-muted">{tr.target_name || 'Target'}:</span>
                <span className={scoreForTarget(tr) > 50 ? 'text-success font-bold' : 'text-danger font-bold'}>
                  {scoreForTarget(tr)}%
                </span>
              </div>
            ))}
            {latestRun.root_causes && latestRun.root_causes.length > 0 && (
              <div className="flex items-center gap-1">
                <span className="text-text-muted">Issues:</span>
                <span className="text-warning font-bold">{latestRun.root_causes.length}</span>
              </div>
            )}
          </div>
        )}

        {/* Error message if failed */}
        {latestRun.status === 'failed' && latestRun.error_message && (
          <div className="mt-2 px-2 py-1 bg-danger/10 border border-danger/20 rounded text-danger text-xs truncate">
            {latestRun.error_message}
          </div>
        )}
      </div>

      {/* Recent runs list (compact) */}
      {runs.length > 1 && (
        <div className="space-y-1">
          {runs.slice(1, 4).map((run) => (
            <div
              key={run.id}
              className="flex items-center justify-between px-3 py-1.5 bg-surface-dark/20 rounded border border-primary/5 text-xs"
            >
              <div className="flex items-center gap-2">
                <span
                  className={`w-2 h-2 rounded-full ${
                    run.status === 'completed'
                      ? 'bg-success'
                      : run.status === 'failed'
                        ? 'bg-danger'
                        : 'bg-primary animate-pulse'
                  }`}
                />
                <span className="font-mono text-text-secondary">
                  {run.github_sha?.slice(0, 8) || 'manual'}
                </span>
                <span className="text-text-faint">{run.status}</span>
              </div>
              {run.target_results && Object.values(run.target_results)[0] && (
                <span
                  className={scoreForTarget(Object.values(run.target_results)[0]) > 50 ? 'text-success' : 'text-danger'}
                >
                  {scoreForTarget(Object.values(run.target_results)[0])}%
                </span>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
