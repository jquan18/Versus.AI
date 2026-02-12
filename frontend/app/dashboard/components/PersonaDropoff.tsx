'use client';

import React from 'react';
import type { Severity } from '../../lib/types';

interface PersonaDropoffProps {
  personaName: string;
  site: string;
  completed: boolean;
  stepsCompleted: number;
  finalMetric: number;
  issuesDetected: string[];
  quitReason?: string | null;
  severityLevel: Severity;
}

const SEVERITY_STYLES: Record<Severity, { bg: string; text: string; border: string }> = {
  P0: { bg: 'bg-danger/10', text: 'text-danger', border: 'border-danger/30' },
  P1: { bg: 'bg-warning/10', text: 'text-warning', border: 'border-warning/30' },
  P2: { bg: 'bg-primary/10', text: 'text-primary', border: 'border-primary/30' },
};

export default function PersonaDropoff({
  personaName,
  site,
  completed,
  stepsCompleted,
  finalMetric,
  issuesDetected,
  quitReason,
  severityLevel,
}: PersonaDropoffProps) {
  const severity = SEVERITY_STYLES[severityLevel];
  const totalSteps = Math.max(stepsCompleted, 10);

  return (
    <div className="bg-surface-dark border border-primary/20 rounded-xl p-5">
      {/* Header */}
      <div className="flex items-center justify-between mb-3">
        <div>
          <h3 className="text-sm font-bold text-white">{personaName}</h3>
          <span className="text-[10px] font-mono uppercase tracking-widest text-text-faint">
            {site}
          </span>
        </div>
        <span
          className={`text-[10px] font-mono font-bold px-2 py-0.5 rounded-full border ${severity.bg} ${severity.text} ${severity.border}`}
        >
          {severityLevel}
        </span>
      </div>

      {/* Journey visualization */}
      <div className="flex items-center gap-1 mb-3">
        {Array.from({ length: Math.min(totalSteps, 15) }, (_, i) => {
          const isCompleted = i < stepsCompleted;
          const isDropoff = !completed && i === stepsCompleted;
          return (
            <div
              key={i}
              className={`h-2 flex-1 rounded-sm ${
                isDropoff
                  ? 'bg-danger'
                  : isCompleted
                    ? 'bg-success'
                    : 'bg-slate-700'
              }`}
            />
          );
        })}
      </div>

      {/* Outcome */}
      <div className="flex items-center justify-between mb-3">
        <span
          className={`text-[10px] font-mono font-bold uppercase tracking-wider ${
            completed ? 'text-success' : 'text-danger'
          }`}
        >
          {completed ? 'COMPLETED' : 'DROPPED OFF'}
        </span>
        <span className="text-[10px] font-mono text-text-muted">
          {stepsCompleted} steps | Frustration: {finalMetric.toFixed(1)}
        </span>
      </div>

      {/* Quit reason */}
      {quitReason && (
        <blockquote className="text-xs text-text-secondary italic border-l-2 border-danger/30 pl-3 mb-3">
          &ldquo;{quitReason}&rdquo;
        </blockquote>
      )}

      {/* Issues */}
      {issuesDetected.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {issuesDetected.slice(0, 3).map((issue, i) => (
            <span
              key={i}
              className="text-[9px] font-mono bg-danger/10 text-danger/80 px-2 py-0.5 rounded truncate max-w-[200px]"
            >
              {issue}
            </span>
          ))}
          {issuesDetected.length > 3 && (
            <span className="text-[9px] font-mono text-text-faint">
              +{issuesDetected.length - 3} more
            </span>
          )}
        </div>
      )}
    </div>
  );
}
