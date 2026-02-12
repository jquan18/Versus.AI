import React from 'react';
import Image from 'next/image';
import type { AgentThoughtEntry, EmotionalState } from '../../lib/types';
import FormattedText from './FormattedText';
import { MetricPill } from './MetricBar';

// Emotional state visual config
const EMOTIONAL_STATE_CONFIG: Record<string, {
  label: string;
  color: string;
  bgColor: string;
  borderColor: string;
  icon: string;
}> = {
  calm: { label: 'Calm', color: 'text-emerald-400', bgColor: 'bg-emerald-400/10', borderColor: 'border-emerald-400/20', icon: '●' },
  uneasy: { label: 'Uneasy', color: 'text-yellow-400', bgColor: 'bg-yellow-400/10', borderColor: 'border-yellow-400/20', icon: '▲' },
  frustrated: { label: 'Frustrated', color: 'text-orange-400', bgColor: 'bg-orange-400/10', borderColor: 'border-orange-400/20', icon: '⚠' },
  distressed: { label: 'Distressed', color: 'text-red-400', bgColor: 'bg-red-400/10', borderColor: 'border-red-400/20', icon: '✖' },
  breaking: { label: 'Breaking', color: 'text-red-500', bgColor: 'bg-red-500/15', borderColor: 'border-red-500/30', icon: '🔥' },
};

function EmotionalStateBadge({ state }: Readonly<{ state?: EmotionalState | null }>) {
  if (!state) return null;
  const config = EMOTIONAL_STATE_CONFIG[state];
  if (!config) return null;

  return (
    <span className={`inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full border ${config.color} ${config.bgColor} ${config.borderColor}`}>
      <span>{config.icon}</span>
      <span>{config.label}</span>
    </span>
  );
}

function getIssueSourceColor(issue?: string): { text: string; bg: string } {
  if (!issue) return { text: 'text-danger', bg: 'bg-danger' };
  if (issue.includes('[Visual]')) return { text: 'text-purple-400', bg: 'bg-purple-500/10' };
  if (issue.includes('[Contrast]') || issue.includes('[Readability]')) return { text: 'text-purple-400', bg: 'bg-purple-500/10' };
  if (issue.includes('[Performance]') || issue.includes('[FormComplexity]')) return { text: 'text-teal-400', bg: 'bg-teal-500/10' };
  if (issue.includes('[Privacy]') || issue.includes('[DataExposure]')) return { text: 'text-emerald-400', bg: 'bg-emerald-500/10' };
  return { text: 'text-danger', bg: 'bg-danger' };
}

interface LogModalProps {
  open: boolean;
  title: string;
  entries: AgentThoughtEntry[];
  onClose: () => void;
}

export default function LogModal({ open, title, entries, onClose }: Readonly<LogModalProps>) {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-md p-4 animate-fade-in"
      role="dialog"
      aria-modal="true"
      aria-label={`Thought history for ${title}`}
      onClick={onClose}
      onKeyDown={(e) => { if (e.key === 'Escape') onClose(); }}
    >
      <div
        className="bg-background rounded-2xl shadow-2xl w-full max-w-3xl max-h-[85vh] flex flex-col border border-border/60 glow-primary animate-scale-in"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => e.stopPropagation()}
      >
        {/* ── Header ── */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-border/60 bg-surface-hover/30">
          <h2 className="text-sm font-bold text-text-primary flex items-center gap-2.5">
            <div className="w-7 h-7 rounded-lg bg-primary-muted flex items-center justify-center">
              <svg
                xmlns="http://www.w3.org/2000/svg"
                className="h-4 w-4 text-primary"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                strokeWidth={2}
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
                />
              </svg>
            </div>
            <span>Thought History — <span className="gradient-text">{title}</span></span>
          </h2>
          <button
            onClick={onClose}
            className="text-text-faint hover:text-text-primary transition-all duration-200 p-2 hover:bg-surface-active rounded-xl hover:rotate-90"
          >
            <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        {/* ── Timeline Body ── */}
        <div className="overflow-y-auto flex-1 px-6 py-4">
          {entries.length === 0 ? (
            <div className="text-text-faint text-center py-8 text-sm">
              No thought history recorded yet.
            </div>
          ) : (
            <>
              {/* Emotional Timeline Bar */}
              {entries.some(e => !e.is_summary && e.emotional_state) && (
                <div className="mb-4 p-3 rounded-xl bg-surface-active/40 border border-border/30">
                  <div className="text-[10px] text-text-faint mb-2 font-medium uppercase tracking-wide">Emotional Timeline</div>
                  <div className="flex h-2 rounded-full overflow-hidden gap-px bg-surface-active">
                    {entries.filter(e => !e.is_summary).map((entry, i) => {
                      const stateKey = entry.emotional_state || 'calm';
                      const bgMap: Record<string, string> = {
                        calm: 'bg-emerald-400',
                        uneasy: 'bg-yellow-400',
                        frustrated: 'bg-orange-400',
                        distressed: 'bg-red-400',
                        breaking: 'bg-red-500',
                      };
                      const config = EMOTIONAL_STATE_CONFIG[stateKey];
                      return (
                        <div
                          key={i}
                          className={`flex-1 ${bgMap[stateKey] || 'bg-border'} ${!entry.emotional_state ? 'opacity-20' : ''} transition-all duration-300`}
                          title={`Step ${entry.step_number}: ${config?.label || 'Unknown'}`}
                        />
                      );
                    })}
                  </div>
                </div>
              )}

              <div className="relative pl-6">
                {/* Vertical timeline line */}
                <div className="absolute left-1.75 top-2 bottom-2 w-px bg-border" />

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

        {/* ── Footer ── */}
        <div className="px-6 py-3.5 border-t border-border/60 bg-surface-hover/20 flex justify-between items-center rounded-b-2xl">
          <span className="text-[11px] font-medium text-text-faint">
            {entries.length} step{entries.length === 1 ? '' : 's'} recorded
          </span>
          <button
            onClick={onClose}
            className="px-5 py-1.5 text-xs font-semibold bg-surface-active hover:bg-border rounded-xl transition-all duration-200 text-text-muted border border-border/50 hover:border-border"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}

/* ─── Summary Card ───────────────────────────────── */
function SummaryCard({ entry }: Readonly<{ entry: AgentThoughtEntry }>) {
  return (
    <div className="relative">
      {/* Timeline dot */}
      <div className="absolute -left-6 top-5 w-4 h-4 rounded-full bg-gradient-to-br from-success to-emerald-600 border-2 border-background z-10 shadow-md shadow-success/20" />

      <div className="card border-success/30 p-5 glow-success">
        <div className="flex items-center gap-2.5 mb-3">
          <span className="text-[11px] font-bold px-3 py-1 rounded-full bg-success-muted text-success border border-success/20">
            ✨ Summary
          </span>
          <span className="text-[11px] text-text-faint font-mono">
            {new Date(entry.timestamp).toLocaleTimeString()}
          </span>
        </div>

        {/* Final result */}
        <div className="bg-surface-hover/50 rounded-xl p-4 mb-3 border border-border/40">
          <div className="text-[11px] font-bold text-success/70 uppercase tracking-wider mb-2">
            Final Result
          </div>
          <FormattedText text={entry.thought} className="text-sm text-text-secondary leading-relaxed" />
        </div>

        {/* Stats row */}
        <div className="flex flex-wrap gap-2 mb-3">
          {entry.evaluation && (
            <span
              className={`text-[11px] font-medium px-2.5 py-1 rounded-full border ${
                entry.evaluation.startsWith('Completed')
                  ? 'bg-success-muted text-success border-success/20'
                  : 'bg-danger-muted text-danger border-danger/20'
              }`}
            >
              {entry.evaluation}
            </span>
          )}
          <MetricPill value={entry.metric_value} />
        </div>

        {entry.memory && (
          <div className="text-[11px] text-text-faint leading-relaxed">{entry.memory}</div>
        )}
      </div>
    </div>
  );
}

/* ─── Step Card ──────────────────────────────────── */
function StepCard({ entry }: Readonly<{ entry: AgentThoughtEntry }>) {
  const isVisualIssue = entry.issue_detected?.includes('[Visual]') ?? false;
  const issueSourceColor = getIssueSourceColor(entry.issue_detected);

  return (
    <div className="relative">
      {/* Timeline dot */}
      <div className={`absolute -left-6 top-4 w-3 h-3 rounded-full border-2 z-10 ${
        isVisualIssue ? 'bg-purple-400/30 border-purple-400/50' : 'bg-primary/30 border-primary/50'
      }`} />

      <div className={`card p-4 transition-all duration-200 hover:border-border ${
        isVisualIssue ? 'border-l-2 border-l-purple-400' : ''
      }`}>
        {/* Step header */}
        <div className="flex items-center justify-between mb-2">
          <div className="flex items-center gap-2">
            <span className="text-xs font-bold text-primary bg-primary-muted px-2.5 py-0.5 rounded-md">
              Step {entry.step_number}
            </span>
            <EmotionalStateBadge state={entry.emotional_state} />
          </div>
          <span className="text-[11px] text-text-faint font-mono">
            {new Date(entry.timestamp).toLocaleTimeString()}
          </span>
        </div>

        <div className="text-[11px] text-text-faint mb-2 truncate font-mono">
          {entry.current_url}
        </div>

        {entry.screenshot && (
          <div className="mb-3">
            <Image
              src={entry.screenshot}
              alt={`Step ${entry.step_number}`}
              width={600}
              height={400}
              className="w-full rounded-lg border border-border"
              unoptimized
            />
          </div>
        )}

        <div className="space-y-1.5 text-xs">
          {entry.evaluation && (
            <div>
              <span className="font-medium text-warning">❔ Eval:</span>{' '}
              <span className="text-text-muted">{entry.evaluation}</span>
            </div>
          )}
          {entry.thought && (
            <div>
              <span className="font-medium text-primary">💭 Thought:</span>
              <FormattedText text={entry.thought} className="text-text-muted mt-0.5" />
            </div>
          )}
          {entry.memory && (
            <div>
              <span className="font-medium text-teal">🧠 Memory:</span>
              <FormattedText text={entry.memory} className="text-text-muted mt-0.5" />
            </div>
          )}
          {entry.next_goal && (
            <div>
              <span className="font-medium text-success">🎯 Next Goal:</span>{' '}
              <span className="text-text-muted">{entry.next_goal}</span>
            </div>
          )}
          {entry.action && (
            <div>
              <span className="font-medium text-teal">▶️ Action:</span>{' '}
              <span className="text-text-muted font-mono">{entry.action}</span>
            </div>
          )}
        </div>

        <div className="flex items-center gap-3 mt-2.5 pt-2.5 border-t border-border">
          <MetricPill value={entry.metric_value} />
          {entry.issue_detected && (
            <span className={`text-[11px] inline-flex items-center gap-1 ${issueSourceColor.text}`}>
              {isVisualIssue ? (
                <svg aria-hidden="true" className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                  <path strokeLinecap="round" strokeLinejoin="round" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
                </svg>
              ) : (
                <span>⚠</span>
              )}
              {entry.issue_detected}
            </span>
          )}
        </div>
      </div>
    </div>
  );
}
