'use client';

import React from 'react';
import type { Severity } from '../../lib/types';

interface InsightCardProps {
  rootCause: string;
  team: string;
  severity: Severity;
  affectedComponent: string;
  suggestedFix: string;
  occurrenceCount: number;
  isRecurring: boolean;
}

const SEVERITY_STYLES: Record<Severity, { bg: string; text: string; border: string }> = {
  P0: { bg: 'bg-danger/10', text: 'text-danger', border: 'border-danger/30' },
  P1: { bg: 'bg-warning/10', text: 'text-warning', border: 'border-warning/30' },
  P2: { bg: 'bg-primary/10', text: 'text-primary', border: 'border-primary/30' },
};

export default function ActionableInsights({
  rootCause,
  team,
  severity,
  affectedComponent,
  suggestedFix,
  occurrenceCount,
  isRecurring,
}: InsightCardProps) {
  const sevStyle = SEVERITY_STYLES[severity];

  return (
    <div className="bg-surface-dark border border-primary/20 rounded-xl p-5">
      {/* Header */}
      <div className="flex items-start justify-between gap-3 mb-3">
        <h3 className="text-sm font-bold text-white line-clamp-2 flex-1">{rootCause}</h3>
        <span
          className={`shrink-0 text-[10px] font-mono font-bold px-2 py-0.5 rounded-full border ${sevStyle.bg} ${sevStyle.text} ${sevStyle.border}`}
        >
          {severity}
        </span>
      </div>

      {/* Team + Component */}
      <div className="flex items-center gap-2 mb-3">
        <span className="text-[10px] font-mono text-primary bg-primary/10 px-2 py-0.5 rounded-full uppercase tracking-wider">
          {team}
        </span>
        {isRecurring && (
          <span className="text-[10px] font-mono text-warning bg-warning/10 px-2 py-0.5 rounded-full uppercase tracking-wider">
            Recurring
          </span>
        )}
      </div>

      {/* Affected component */}
      <div className="mb-2">
        <span className="text-[10px] font-mono uppercase tracking-widest text-text-faint">
          Affected:
        </span>
        <span className="text-[10px] font-mono text-text-muted ml-1">{affectedComponent}</span>
      </div>

      {/* Impact */}
      <div className="flex items-center gap-2 mb-3">
        <span className="text-[10px] font-mono uppercase tracking-widest text-text-faint">
          Occurrences:
        </span>
        <div className="flex gap-0.5">
          {Array.from({ length: Math.min(occurrenceCount, 5) }, (_, i) => (
            <div key={i} className="w-2 h-2 rounded-sm bg-danger/60" />
          ))}
          {occurrenceCount > 5 && (
            <span className="text-[9px] font-mono text-text-faint ml-1">+{occurrenceCount - 5}</span>
          )}
        </div>
      </div>

      {/* Suggested fix */}
      <p className="text-xs text-text-secondary mb-4 line-clamp-3">{suggestedFix}</p>

      {/* Action button */}
      <button className="w-full bg-primary/10 border border-primary/30 text-primary text-xs font-mono font-bold px-3 py-2 rounded cursor-pointer hover:bg-primary/20 transition-colors uppercase tracking-wider flex items-center justify-center gap-2">
        <span className="material-icons text-sm">send</span>
        Send to Linear
      </button>
    </div>
  );
}
