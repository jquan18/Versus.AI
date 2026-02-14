'use client';

import React from 'react';
import type { CIPipelinePhase, Project } from '../../lib/types';
import PanelCard from './PanelCard';

const PIPELINE_STEPS: CIPipelinePhase[] = ['queued', 'cloning', 'building', 'serving', 'testing'];

const STEP_LABELS: Record<string, string> = {
  queued: 'Queued',
  cloning: 'Clone',
  building: 'Build',
  serving: 'Serve',
  testing: 'Test',
};

const STEP_ICONS: Record<string, string> = {
  queued: 'schedule',
  cloning: 'download',
  building: 'build',
  serving: 'dns',
  testing: 'science',
};

const PHASE_INDEX: Record<string, number> = {
  queued: 0,
  cloning: 1,
  building: 2,
  serving: 3,
  testing: 4,
  completed: 5,
  failed: -1,
};

interface CIPipelineProgressProps {
  project: Project;
  ciRef: string;
  phase: CIPipelinePhase;
  error?: string | null;
  buildLog?: string | null;
  testId?: string | null;
  fixGenerating?: boolean;
  onBack: () => void;
  onGenerateFix?: () => void;
}

export default function CIPipelineProgress({
  project,
  ciRef,
  phase,
  error,
  buildLog,
  testId,
  fixGenerating,
  onBack,
  onGenerateFix,
}: CIPipelineProgressProps) {
  const currentIndex = PHASE_INDEX[phase] ?? -1;
  const isFailed = phase === 'failed';

  return (
    <div className="max-w-[980px] mx-auto p-6">
      <PanelCard title="CI Pipeline" icon="build">
        <div className="space-y-5">
          {/* Header: project + ref */}
          <div className="flex items-center justify-between">
            <div>
              <p className="text-lg font-semibold text-white">{project.name || 'Project'}</p>
              <p className="text-xs text-text-faint font-mono">{project.github_repo}</p>
            </div>
            <div className="text-right">
              <span className="text-xs font-mono uppercase tracking-widest text-primary bg-primary/10 border border-primary/30 px-2 py-1 rounded">
                {ciRef || 'main'}
              </span>
            </div>
          </div>

          {/* Horizontal pipeline steps */}
          <div className="flex items-center gap-1">
            {PIPELINE_STEPS.map((step, i) => {
              const isActive = currentIndex === i && !isFailed;
              const isPast = currentIndex > i && !isFailed;
              const isFailedStep = isFailed && currentIndex <= i;

              return (
                <React.Fragment key={step}>
                  <div className="flex-1 flex flex-col items-center gap-1.5">
                    <div
                      className={`w-9 h-9 rounded-full flex items-center justify-center border transition-all ${
                        isFailedStep
                          ? 'bg-danger/20 border-danger/40 text-danger'
                          : isActive
                            ? 'bg-primary/20 border-primary/40 text-primary animate-pulse'
                            : isPast
                              ? 'bg-success/20 border-success/40 text-success'
                              : 'bg-surface-darker border-primary/10 text-text-faint'
                      }`}
                    >
                      <span className="material-icons text-sm">
                        {isFailedStep
                          ? 'close'
                          : isPast
                            ? 'check'
                            : STEP_ICONS[step]}
                      </span>
                    </div>
                    <span
                      className={`text-[10px] font-mono uppercase tracking-wider ${
                        isActive ? 'text-primary font-semibold' : isPast ? 'text-success' : 'text-text-faint'
                      }`}
                    >
                      {STEP_LABELS[step]}
                    </span>
                  </div>
                  {/* Connector */}
                  {i < PIPELINE_STEPS.length - 1 && (
                    <div
                      className={`h-0.5 flex-1 rounded-full -mt-5 ${
                        isPast ? 'bg-success' : isFailed ? 'bg-danger/30' : 'bg-primary/10'
                      }`}
                    />
                  )}
                </React.Fragment>
              );
            })}
          </div>

          {/* Progress bar */}
          <div className="flex gap-1">
            {PIPELINE_STEPS.map((step, i) => {
              const isActive = currentIndex === i && !isFailed;
              const isPast = currentIndex > i && !isFailed;

              return (
                <div
                  key={step}
                  className={`flex-1 h-1 rounded-full ${
                    isFailed
                      ? 'bg-danger/30'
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

          {/* Error display */}
          {isFailed && error && (
            <div className="px-3 py-2 bg-danger/10 border border-danger/20 rounded-lg text-danger text-sm">
              <span className="font-semibold">Error: </span>{error}
            </div>
          )}

          {/* Build log (last few lines) */}
          {buildLog && (
            <div className="max-h-32 overflow-y-auto rounded-lg border border-primary/10 bg-surface-darker/60 p-3">
              <p className="text-[10px] font-mono uppercase tracking-widest text-text-faint mb-1">Build Log</p>
              <pre className="text-xs text-text-muted font-mono whitespace-pre-wrap">
                {buildLog.split('\n').slice(-10).join('\n')}
              </pre>
            </div>
          )}

          {/* Footer */}
          <div className="flex items-center justify-between pt-1">
            <button
              type="button"
              onClick={onBack}
              className="px-4 py-2 rounded-lg border border-slate-700 text-xs font-mono uppercase tracking-wider text-text-faint hover:text-white hover:border-slate-500 transition"
            >
              Back to Setup
            </button>
            {testId && onGenerateFix ? (
              <button
                type="button"
                onClick={onGenerateFix}
                disabled={fixGenerating}
                className="flex items-center gap-2 px-5 py-2 rounded-lg text-xs font-mono uppercase tracking-wider bg-primary/20 border border-primary/40 text-primary hover:bg-primary/30 hover:border-primary/60 transition disabled:opacity-50 disabled:cursor-wait"
              >
                {fixGenerating ? (
                  <>
                    <span className="material-icons text-sm animate-spin">autorenew</span>
                    Generating Fix…
                  </>
                ) : (
                  <>
                    <span className="material-icons text-sm">auto_fix_high</span>
                    Generate Fix
                  </>
                )}
              </button>
            ) : (
              <span className="text-[10px] font-mono text-text-faint/60">
                Live agent streaming begins when testing starts
              </span>
            )}
          </div>
        </div>
      </PanelCard>
    </div>
  );
}
