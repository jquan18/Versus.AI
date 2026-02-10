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
  const dotShadow =
    siteColor === 'teal' ? 'shadow-teal/40' : 'shadow-purple/40';
  const glowClass =
    siteColor === 'teal' ? 'glow-teal' : 'glow-purple';
  const badgeBg =
    siteColor === 'teal' ? 'bg-teal-muted border-teal/20' : 'bg-purple-muted border-purple/20';

  return (
    <div
      className={`card border-l-[3px] ${border} overflow-hidden transition-all duration-300 hover:shadow-lg ${
        update?.is_done ? glowClass : ''
      } animate-fade-in`}
    >
      {/* ── Header ── */}
      <div className="px-4 py-3 border-b border-border/60 bg-surface-hover/20 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="relative">
            <PersonaIcon icon={persona.icon} className="w-9 h-9" alt={persona.name} />
            {update && !update.is_done && (
              <div className={`absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 rounded-full ${dotBg} animate-pulse border border-surface`} />
            )}
          </div>
          <div className="flex items-center gap-2">
            <span className="text-sm font-bold text-text-primary">{persona.name}</span>
            <span className={`flex items-center gap-1.5 text-[11px] font-semibold px-2 py-0.5 rounded-full border ${badgeBg} ${accent}`}>
              <span className={`w-1.5 h-1.5 rounded-full ${dotBg} shadow-sm ${dotShadow}`} />
              {siteLabel}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {update && (
            <span className="text-[11px] font-mono text-text-faint tabular-nums bg-surface-active/60 px-2 py-0.5 rounded">
              Step {update.step_number}
            </span>
          )}
          {update?.is_done && (
            <span className="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-success-muted text-success border border-success/20 shadow-sm shadow-success/10">
              ✓ Done
            </span>
          )}
          {(update?.thought_history?.length ?? 0) > 0 && (
            <button
              onClick={onViewLogs}
              className="px-3 py-1 text-[11px] font-semibold text-primary bg-primary-muted hover:bg-primary/20 border border-primary/20 rounded-lg transition-all duration-200 flex items-center gap-1.5 hover:shadow-sm hover:shadow-primary/10"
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
            <div className="flex items-center gap-2 text-[11px] text-text-faint font-mono truncate bg-surface-active/40 px-2.5 py-1.5 rounded-lg">
              <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${dotBg} opacity-60`} />
              {update.current_url}
            </div>

            {/* Screenshot */}
            {update.screenshot && (
              <div className="relative rounded-xl overflow-hidden border border-border/60 shadow-md">
                <Image
                  src={update.screenshot}
                  alt="Agent screenshot"
                  width={600}
                  height={400}
                  className="w-full"
                  unoptimized
                />
                {/* Subtle gradient overlay at bottom */}
                <div className="absolute inset-x-0 bottom-0 h-8 bg-gradient-to-t from-surface/60 to-transparent" />
              </div>
            )}

            {/* Thought bubble */}
            <div className={`bg-surface-hover/60 rounded-xl p-3.5 border-l-2 ${
              siteColor === 'teal' ? 'border-teal/30' : 'border-purple/30'
            }`}>
              <div className={`text-[11px] font-bold mb-1.5 ${accent} opacity-70`}>💭 Thought</div>
              <FormattedText text={update.thought} className="text-xs text-text-muted leading-relaxed" />
            </div>

            {/* Metric */}
            <MetricBar
              value={update.metric_value}
              label={update.metric_name}
            />

            {/* Issue detected */}
            {update.issue_detected && (
              <div className="bg-danger-muted rounded-xl p-3 border border-danger/20 shadow-sm shadow-danger/5">
                <div className="text-[11px] font-bold text-danger mb-1">⚠ Issue Detected</div>
                <div className="text-xs text-danger/80 leading-relaxed">{update.issue_detected}</div>
              </div>
            )}
          </div>
        ) : (
          /* Waiting state */
          <div className="flex flex-col items-center justify-center py-12 text-text-faint">
            <div className="relative mb-3">
              <div className={`absolute inset-0 rounded-full ${dotBg} opacity-10 blur-md animate-pulse`} />
              <svg
                className="h-6 w-6 animate-spin relative"
                xmlns="http://www.w3.org/2000/svg"
                fill="none"
                viewBox="0 0 24 24"
              >
                <circle className="opacity-20" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-60" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
              </svg>
            </div>
            <span className="text-xs font-medium">Waiting for updates…</span>
          </div>
        )}
      </div>
    </div>
  );
}
