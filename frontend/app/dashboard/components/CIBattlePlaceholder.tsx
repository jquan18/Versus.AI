'use client';

import React from 'react';
import type { Project } from '../../lib/types';
import PanelCard from './PanelCard';

interface CIBattlePlaceholderProps {
  project: Project;
  ciRef: string;
  status?: string;
  onBack: () => void;
}

export default function CIBattlePlaceholder({
  project,
  ciRef,
  status = 'queued',
  onBack,
}: CIBattlePlaceholderProps) {
  // TODO: Replace this placeholder with live CI streaming once the backend feed is ready.
  return (
    <div className="max-w-[980px] mx-auto p-6">
      <PanelCard title="CI Battle Placeholder" icon="build">
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-lg font-semibold text-white">{project.name || 'Project'}</p>
              <p className="text-xs text-text-faint">{project.github_repo}</p>
            </div>
            <span className="text-xs font-mono uppercase tracking-widest text-warning bg-warning/10 border border-warning/30 px-2 py-1 rounded">
              {status}
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="rounded-lg border border-primary/10 bg-surface-darker/60 p-3">
              <p className="text-[10px] font-mono uppercase tracking-widest text-text-faint">Target Path</p>
              <p className="text-sm font-mono text-white">{project.target_path || '/'}</p>
            </div>
            <div className="rounded-lg border border-primary/10 bg-surface-darker/60 p-3">
              <p className="text-[10px] font-mono uppercase tracking-widest text-text-faint">Git Ref</p>
              <p className="text-sm font-mono text-white">{ciRef || 'main'}</p>
            </div>
          </div>

          <div className="rounded-lg border border-primary/10 bg-surface-darker/40 p-4 text-sm text-text-muted">
            CI mode is queued. Agent streaming is not yet available in the dashboard battle view.
            Track progress and logs in{' '}
            <a href={`/projects/${project.id}`} className="text-primary hover:underline">
              Project Settings
            </a>
            .
          </div>

          <div className="flex items-center justify-between">
            <button
              type="button"
              onClick={onBack}
              className="px-4 py-2 rounded-lg border border-slate-700 text-xs font-mono uppercase tracking-wider text-text-faint hover:text-white hover:border-slate-500 transition"
            >
              Back to Setup
            </button>
            <span className="text-[10px] font-mono text-text-faint/60">
              Abort disabled in CI mode
            </span>
          </div>
        </div>
      </PanelCard>
    </div>
  );
}
