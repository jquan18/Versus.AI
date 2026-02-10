import React from 'react';
import Image from 'next/image';
import type { Persona, AgentUpdate } from '../../lib/types';
import PersonaIcon from './PersonaIcon';
import FormattedText from './FormattedText';
import MetricBar from './MetricBar';

interface AgentCardProps {
  persona: Persona;
  siteLabel: string;
  /** 'teal' for Deriv, 'purple' for Competitor */
  siteColor: 'teal' | 'purple';
  update?: AgentUpdate;
  onViewLogs: () => void;
}

export default function AgentCard({
  persona,
  siteLabel,
  siteColor,
  update,
  onViewLogs,
}: Readonly<AgentCardProps>) {
  const border =
    siteColor === 'teal' ? 'border-l-teal' : 'border-l-purple';
  const accent =
    siteColor === 'teal' ? 'text-teal' : 'text-purple';
  const dotBg =
    siteColor === 'teal' ? 'bg-teal' : 'bg-purple';

  return (
    <div
      className={`card border-l-[3px] ${border} overflow-hidden`}
    >
      {/* ── Header ── */}
      <div className="px-4 py-3 border-b border-border flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <PersonaIcon icon={persona.icon} className="w-8 h-8" alt={persona.name} />
          <div className="flex items-center gap-2">
            <span className="text-sm font-semibold text-text-primary">{persona.name}</span>
            <span className={`flex items-center gap-1 text-xs font-medium ${accent}`}>
              <span className={`w-1.5 h-1.5 rounded-full ${dotBg}`} />
              {siteLabel}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {update && (
            <span className="text-[11px] text-text-faint tabular-nums">
              Step {update.step_number}
            </span>
          )}
          {update?.is_done && (
            <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-success-muted text-success">
              Done
            </span>
          )}
          {(update?.thought_history?.length ?? 0) > 0 && (
            <button
              onClick={onViewLogs}
              className="px-2.5 py-1 text-[11px] font-medium text-text-muted bg-surface-active hover:bg-border rounded-lg transition-base flex items-center gap-1"
            >
              <svg
                xmlns="http://www.w3.org/2000/svg"
                className="h-3 w-3"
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
              Logs
            </button>
          )}
        </div>
      </div>

      {/* ── Body ── */}
      <div className="p-4">
        {update ? (
          <div className="space-y-3">
            {/* Current URL */}
            <div className="text-[11px] text-text-faint font-mono truncate">
              {update.current_url}
            </div>

            {/* Screenshot */}
            {update.screenshot && (
              <Image
                src={update.screenshot}
                alt="Agent screenshot"
                width={600}
                height={400}
                className="w-full rounded-lg border border-border"
                unoptimized
              />
            )}

            {/* Thought bubble */}
            <div className="bg-surface rounded-lg p-3 border-l-2 border-primary/40">
              <div className="text-[11px] font-medium text-primary/60 mb-1">💭 Thought</div>
              <FormattedText text={update.thought} className="text-xs text-text-muted" />
            </div>

            {/* Metric */}
            <MetricBar
              value={update.metric_value}
              label={update.metric_name}
            />

            {/* Issue detected */}
            {update.issue_detected && (
              <div className="bg-danger-muted rounded-lg p-2.5 border border-danger/20">
                <div className="text-[11px] font-medium text-danger mb-0.5">⚠ Issue Detected</div>
                <div className="text-xs text-danger/80">{update.issue_detected}</div>
              </div>
            )}
          </div>
        ) : (
          /* Waiting state */
          <div className="flex flex-col items-center justify-center py-10 text-text-faint">
            <svg
              className="h-5 w-5 animate-spin mb-2 opacity-50"
              xmlns="http://www.w3.org/2000/svg"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
            </svg>
            <span className="text-xs">Waiting for updates…</span>
          </div>
        )}
      </div>
    </div>
  );
}
