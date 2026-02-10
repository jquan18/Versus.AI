import React from 'react';
import Image from 'next/image';
import type { AgentThoughtEntry } from '../../lib/types';
import FormattedText from './FormattedText';
import { MetricPill } from './MetricBar';

interface LogModalProps {
  open: boolean;
  title: string;
  entries: AgentThoughtEntry[];
  onClose: () => void;
}

export default function LogModal({ open, title, entries, onClose }: Readonly<LogModalProps>) {
  if (!open) return null;

  return (
    // eslint-disable-next-line jsx-a11y/no-static-element-interactions
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4"
      role="dialog"
      aria-modal="true"
      aria-label={`Thought history for ${title}`}
      onClick={onClose}
      onKeyDown={(e) => { if (e.key === 'Escape') onClose(); }}
    >
      {/* eslint-disable-next-line jsx-a11y/no-static-element-interactions, jsx-a11y/click-events-have-key-events */}
      <div
        className="bg-background rounded-2xl shadow-2xl w-full max-w-3xl max-h-[85vh] flex flex-col border border-border"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => e.stopPropagation()}
      >
        {/* ── Header ── */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-border">
          <h2 className="text-sm font-semibold text-text-primary flex items-center gap-2">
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
            Thought History — {title}
          </h2>
          <button
            onClick={onClose}
            className="text-text-faint hover:text-text-primary transition-base p-1.5 hover:bg-surface-active rounded-lg"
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
          )}
        </div>

        {/* ── Footer ── */}
        <div className="px-6 py-3 border-t border-border flex justify-between items-center">
          <span className="text-[11px] text-text-faint">
            {entries.length} step{entries.length === 1 ? '' : 's'} recorded
          </span>
          <button
            onClick={onClose}
            className="px-4 py-1.5 text-xs font-medium bg-surface-active hover:bg-border rounded-lg transition-base text-text-muted"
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
      <div className="absolute -left-6 top-5 w-3.5 h-3.5 rounded-full bg-success border-2 border-background z-10" />

      <div className="card border-success/30 p-5">
        <div className="flex items-center gap-2 mb-3">
          <span className="text-[11px] font-bold px-2.5 py-1 rounded-full bg-success-muted text-success">
            Summary
          </span>
          <span className="text-[11px] text-text-faint">
            {new Date(entry.timestamp).toLocaleTimeString()}
          </span>
        </div>

        {/* Final result */}
        <div className="bg-surface rounded-lg p-4 mb-3 border border-border">
          <div className="text-[11px] font-medium text-success/70 uppercase tracking-wider mb-1.5">
            Final Result
          </div>
          <FormattedText text={entry.thought} className="text-sm text-text-secondary" />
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
  return (
    <div className="relative">
      {/* Timeline dot */}
      <div className="absolute -left-6 top-4 w-3 h-3 rounded-full bg-surface-active border-2 border-border z-10" />

      <div className="card p-4">
        {/* Step header */}
        <div className="flex items-center justify-between mb-2">
          <span className="text-xs font-bold text-primary">Step {entry.step_number}</span>
          <span className="text-[11px] text-text-faint">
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
            <span className="text-[11px] text-danger">⚠ {entry.issue_detected}</span>
          )}
        </div>
      </div>
    </div>
  );
}
