'use client';

import React from 'react';
import Image from 'next/image';
import type { AgentThoughtEntry, EmotionalState } from '../../lib/types';
import FormattedText from './FormattedText';
import { MetricPill } from './MetricBar';

// Emotional state visual config — uses semantic tokens from globals.css
const EMOTIONAL_STATE_CONFIG: Record<string, {
  label: string;
  color: string;
  bgColor: string;
  borderColor: string;
  icon: string;
}> = {
  calm: { label: 'Calm', color: 'text-success', bgColor: 'bg-success/10', borderColor: 'border-success/20', icon: '●' },
  uneasy: { label: 'Uneasy', color: 'text-warning', bgColor: 'bg-warning/10', borderColor: 'border-warning/20', icon: '▲' },
  frustrated: { label: 'Frustrated', color: 'text-warning', bgColor: 'bg-warning/10', borderColor: 'border-warning/20', icon: '⚠' },
  distressed: { label: 'Distressed', color: 'text-danger', bgColor: 'bg-danger/10', borderColor: 'border-danger/20', icon: '✖' },
  breaking: { label: 'Breaking', color: 'text-danger', bgColor: 'bg-danger/15', borderColor: 'border-danger/30', icon: '✖' },
};

function EmotionalStateBadge({ state }: Readonly<{ state?: EmotionalState | null }>) {
  if (!state) return null;
  const config = EMOTIONAL_STATE_CONFIG[state];
  if (!config) return null;

  return (
    <span className={`inline-flex items-center gap-1 text-[10px] font-mono font-medium px-2 py-0.5 rounded-full border ${config.color} ${config.bgColor} ${config.borderColor}`}>
      <span>{config.icon}</span>
      <span>{config.label}</span>
    </span>
  );
}

function getIssueSourceColor(issue?: string): { text: string; bg: string } {
  if (!issue) return { text: 'text-danger', bg: 'bg-danger' };
  if (issue.includes('[Visual]')) return { text: 'text-purple', bg: 'bg-purple/10' };
  if (issue.includes('[Contrast]') || issue.includes('[Readability]')) return { text: 'text-purple', bg: 'bg-purple/10' };
  if (issue.includes('[Performance]') || issue.includes('[FormComplexity]')) return { text: 'text-primary', bg: 'bg-primary/10' };
  if (issue.includes('[Privacy]') || issue.includes('[DataExposure]')) return { text: 'text-success', bg: 'bg-success/10' };
  return { text: 'text-danger', bg: 'bg-danger' };
}

interface LogModalProps {
  open: boolean;
  title: string;
  entries: AgentThoughtEntry[];
  onClose: () => void;
}

export default function LogModal({ open, title, entries, onClose }: Readonly<LogModalProps>) {
  // Global escape key handler — works regardless of focus position
  React.useEffect(() => {
    if (!open) return;
    const handleEsc = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', handleEsc);
    return () => document.removeEventListener('keydown', handleEsc);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-md p-4 animate-fade-in"
      role="dialog"
      aria-modal="true"
      aria-label={`Thought history for ${title}`}
      onClick={onClose}
    >
      <div
        className="bg-background rounded-xl shadow-2xl w-full max-w-3xl max-h-[85vh] flex flex-col border border-primary/20 animate-scale-in"
        style={{ boxShadow: '0 0 15px rgba(13, 166, 242, 0.15)' }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-primary/20 bg-surface-darker/50">
          <h2 className="text-sm font-bold text-white flex items-center gap-2.5">
            <div className="w-7 h-7 rounded-lg bg-primary/10 flex items-center justify-center">
              <span className="material-icons text-primary text-sm">description</span>
            </div>
            <span>Thought History — <span className="text-primary">{title}</span></span>
          </h2>
          <button
            onClick={onClose}
            className="text-text-faint hover:text-white transition-all duration-200 p-2 hover:bg-surface-hover rounded-xl cursor-pointer"
            aria-label="Close modal"
          >
            <span className="material-icons text-lg">close</span>
          </button>
        </div>

        {/* Timeline Body */}
        <div className="overflow-y-auto flex-1 px-6 py-4">
          {entries.length === 0 ? (
            <div className="text-text-faint text-center py-8 text-sm font-mono">
              No thought history recorded yet.
            </div>
          ) : (
            <>
              {/* Emotional Timeline Bar */}
              {entries.some(e => !e.is_summary && e.emotional_state) && (
                <div className="mb-4 p-3 rounded-xl bg-surface-darker/40 border border-primary/10">
                  <div className="text-[10px] text-text-faint mb-2 font-mono uppercase tracking-widest">Emotional Timeline</div>
                  <div className="flex h-2 rounded-full overflow-hidden gap-px bg-surface-darker">
                    {entries.filter(e => !e.is_summary).map((entry, i) => {
                      const stateKey = entry.emotional_state || 'calm';
                      const bgMap: Record<string, string> = {
                        calm: 'bg-success',
                        uneasy: 'bg-warning',
                        frustrated: 'bg-warning',
                        distressed: 'bg-danger',
                        breaking: 'bg-danger',
                      };
                      const config = EMOTIONAL_STATE_CONFIG[stateKey];
                      return (
                        <div
                          key={i}
                          className={`flex-1 ${bgMap[stateKey] || 'bg-slate-700'} ${!entry.emotional_state ? 'opacity-20' : ''} transition-all duration-300`}
                          title={`Step ${entry.step_number}: ${config?.label || 'Unknown'}`}
                        />
                      );
                    })}
                  </div>
                </div>
              )}

              <div className="relative pl-6">
                {/* Vertical timeline line */}
                <div className="absolute left-1.5 top-2 bottom-2 w-px bg-primary/20" />

                <div className="space-y-4">
                  {entries.map((entry) =>
                    entry.is_summary ? (
                      <SummaryCard key={`summary-${entry.step_number}-${entry.timestamp}`} entry={entry} />
                    ) : (
                      <StepCard key={`step-${entry.step_number}-${entry.timestamp}`} entry={entry} />
                    )
                  )}
                </div>
              </div>
            </>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3.5 border-t border-primary/20 bg-surface-darker/30 flex justify-between items-center rounded-b-xl">
          <span className="text-[10px] font-mono text-text-faint">
            {entries.length} step{entries.length === 1 ? '' : 's'} recorded
          </span>
          <button
            onClick={onClose}
            className="px-5 py-1.5 text-xs font-mono font-bold bg-surface-hover hover:bg-primary/20 rounded-lg transition-all duration-200 text-text-muted border border-primary/20 hover:text-primary cursor-pointer uppercase tracking-wider"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}

/* Summary Card */
function SummaryCard({ entry }: Readonly<{ entry: AgentThoughtEntry }>) {
  return (
    <div className="relative">
      {/* Timeline dot */}
      <div className="absolute -left-6 top-5 w-4 h-4 rounded-full bg-success border-2 border-background z-10 shadow-glow-success" />

      <div className="card border-success/30 p-5" style={{ boxShadow: '0 0 8px rgba(34, 197, 94, 0.15)' }}>
        <div className="flex items-center gap-2.5 mb-3">
          <span className="text-[10px] font-mono font-bold px-3 py-1 rounded-full bg-success/10 text-success border border-success/20 uppercase tracking-wider">
            Summary
          </span>
          <span className="text-[10px] text-text-faint font-mono">
            {new Date(entry.timestamp).toLocaleTimeString()}
          </span>
        </div>

        {/* Final result */}
        <div className="bg-surface-darker/50 rounded-xl p-4 mb-3 border border-primary/10">
          <div className="text-[10px] font-mono font-bold text-success/70 uppercase tracking-widest mb-2">
            Final Result
          </div>
          <FormattedText text={entry.thought} className="text-sm text-text-secondary leading-relaxed" />
        </div>

        {/* Stats row */}
        <div className="flex flex-wrap gap-2 mb-3">
          {entry.evaluation && (
            <span
              className={`text-[10px] font-mono font-medium px-2.5 py-1 rounded-full border ${entry.evaluation.startsWith('Completed')
                  ? 'bg-success/10 text-success border-success/20'
                  : 'bg-danger/10 text-danger border-danger/20'
                }`}
            >
              {entry.evaluation}
            </span>
          )}
          <MetricPill value={entry.metric_value} />
        </div>

        {entry.memory && (
          <div className="text-[10px] text-text-faint leading-relaxed font-mono">{entry.memory}</div>
        )}
      </div>
    </div>
  );
}

/* Step Card */
function StepCard({ entry }: Readonly<{ entry: AgentThoughtEntry }>) {
  const isVisualIssue = entry.issue_detected?.includes('[Visual]') ?? false;
  const issueSourceColor = getIssueSourceColor(entry.issue_detected);

  return (
    <div className="relative">
      {/* Timeline dot */}
      <div className={`absolute -left-6 top-4 w-3 h-3 rounded-full border-2 z-10 ${isVisualIssue ? 'bg-purple/30 border-purple/50' : 'bg-primary/30 border-primary/50'
        }`} />

      <div className={`card p-4 transition-all duration-200 hover:border-primary/40 ${isVisualIssue ? 'border-l-2 border-l-purple' : ''
        }`}>
        {/* Step header */}
        <div className="flex items-center justify-between mb-2">
          <div className="flex items-center gap-2">
            <span className="text-xs font-mono font-bold text-primary bg-primary/10 px-2.5 py-0.5 rounded-md">
              Step {entry.step_number}
            </span>
            <EmotionalStateBadge state={entry.emotional_state} />
          </div>
          <span className="text-[10px] text-text-faint font-mono">
            {new Date(entry.timestamp).toLocaleTimeString()}
          </span>
        </div>

        <div className="text-[10px] text-text-faint mb-2 truncate font-mono">
          {entry.current_url}
        </div>

        {entry.screenshot && (
          <div className="mb-3">
            <Image
              src={entry.screenshot}
              alt={`Step ${entry.step_number}`}
              width={600}
              height={400}
              className="w-full rounded-lg border border-primary/20"
              unoptimized
            />
          </div>
        )}

        <div className="space-y-1.5 text-xs">
          {entry.evaluation && (
            <div>
              <span className="font-mono font-medium text-warning">Eval:</span>{' '}
              <span className="text-text-muted">{entry.evaluation}</span>
            </div>
          )}
          {entry.thought && (
            <div>
              <span className="font-mono font-medium text-primary">Thought:</span>
              <FormattedText text={entry.thought} className="text-text-muted mt-0.5" />
            </div>
          )}
          {entry.memory && (
            <div>
              <span className="font-mono font-medium text-primary">Memory:</span>
              <FormattedText text={entry.memory} className="text-text-muted mt-0.5" />
            </div>
          )}
          {entry.next_goal && (
            <div>
              <span className="font-mono font-medium text-success">Next Goal:</span>{' '}
              <span className="text-text-muted">{entry.next_goal}</span>
            </div>
          )}
          {entry.action && (
            <div>
              <span className="font-mono font-medium text-primary">Action:</span>{' '}
              <span className="text-text-muted font-mono">{entry.action}</span>
            </div>
          )}
        </div>

        <div className="flex items-center gap-3 mt-2.5 pt-2.5 border-t border-primary/10">
          <MetricPill value={entry.metric_value} />
          {entry.issue_detected && (
            <span className={`text-[10px] font-mono inline-flex items-center gap-1 ${issueSourceColor.text}`}>
              {isVisualIssue ? (
                <span className="material-icons text-xs">visibility</span>
              ) : (
                <span className="material-icons text-xs">warning</span>
              )}
              {entry.issue_detected}
            </span>
          )}
        </div>
      </div>
    </div>
  );
}
