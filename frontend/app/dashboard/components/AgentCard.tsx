import React from 'react';
import Image from 'next/image';
import type { Persona, AgentUpdate, EmotionalState } from '../../lib/types';
import PersonaIcon from './PersonaIcon';

// Emotional state visual config
const EMOTIONAL_STATE_CONFIG: Record<string, {
  label: string;
  color: string;
  bgColor: string;
  borderColor: string;
  glowColor: string;
  icon: string;
  pulse: boolean;
}> = {
  calm: { label: 'Calm', color: 'text-emerald-400', bgColor: 'bg-emerald-400/10', borderColor: 'border-emerald-400/20', glowColor: 'rgba(52,211,153,0)', icon: '●', pulse: false },
  uneasy: { label: 'Uneasy', color: 'text-yellow-400', bgColor: 'bg-yellow-400/10', borderColor: 'border-yellow-400/20', glowColor: 'rgba(250,204,21,0)', icon: '▲', pulse: false },
  frustrated: { label: 'Frustrated', color: 'text-orange-400', bgColor: 'bg-orange-400/10', borderColor: 'border-orange-400/20', glowColor: 'rgba(251,146,60,0)', icon: '⚠', pulse: false },
  distressed: { label: 'Distressed', color: 'text-red-400', bgColor: 'bg-red-400/10', borderColor: 'border-red-400/20', glowColor: 'rgba(248,113,113,0.3)', icon: '✖', pulse: true },
  breaking: { label: 'Breaking', color: 'text-red-500', bgColor: 'bg-red-500/15', borderColor: 'border-red-500/30', glowColor: 'rgba(239,68,68,0.5)', icon: '🔥', pulse: true },
};

function EmotionalStateBadge({ state, prevState }: Readonly<{ state?: EmotionalState | null; prevState?: string }>) {
  if (!state) return null;
  const config = EMOTIONAL_STATE_CONFIG[state];
  if (!config) return null;

  const isTransition = prevState && prevState !== state;

  return (
    <span
      className={`inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full border ${config.color} ${config.bgColor} ${config.borderColor} ${config.pulse ? 'animate-pulse' : ''} ${isTransition ? 'emotion-transition' : ''}`}
      style={config.pulse ? { boxShadow: `0 0 8px ${config.glowColor}` } : undefined}
    >
      <span>{config.icon}</span>
      <span>{config.label}</span>
    </span>
  );
}

interface AgentCardProps {
  persona: Persona;
  siteLabel: string;
  /** 'teal' for Deriv, 'purple' for Competitor */
  siteColor: 'teal' | 'purple';
  update?: AgentUpdate;
  onViewLogs: () => void;
  prevEmotionalState?: string;
}

export default function AgentCard({
  persona,
  siteLabel,
  siteColor,
  update,
  onViewLogs,
  prevEmotionalState,
}: Readonly<AgentCardProps>) {
  const isTeal = siteColor === 'teal';
  const border = isTeal ? 'border-teal/40' : 'border-purple/40';
  const accent = isTeal ? 'text-teal' : 'text-purple';
  const dotBg = isTeal ? 'bg-teal' : 'bg-purple';

  // Detect active backend phases from update data
  const hasVisualIssue = update?.issue_detected?.includes('[Visual]') ?? false;
  const hasPlanning = update?.compressed_progress?.includes('Plan:') ?? false;
  let glowClass = '';
  if (update?.is_done) {
    glowClass = isTeal ? 'glow-teal' : 'glow-purple';
  }

  return (
    <div
      className={`card border ${border} flex flex-col h-full overflow-hidden transition-all duration-300 ${glowClass} animate-fade-in`}
    >
      {/* ── Header row ── */}
      <div className="px-3 py-2 border-b border-border/40 bg-surface-hover/20 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2 min-w-0">
          <div className="relative shrink-0">
            <PersonaIcon icon={persona.icon} className="w-7 h-7" alt={persona.name} />
            {update && !update.is_done && (
              <div className={`absolute -bottom-0.5 -right-0.5 w-2 h-2 rounded-full ${dotBg} animate-pulse border border-surface`} />
            )}
          </div>
          <div className="min-w-0">
            <span className="text-xs font-bold text-text-primary block truncate">{persona.name}</span>
            <span className={`text-[10px] font-medium ${accent} opacity-70`}>{siteLabel}</span>
          </div>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {/* Phase indicator dots */}
          {update && !update.is_done && (hasVisualIssue || hasPlanning) && (
            <span className="inline-flex items-center gap-0.5">
              {hasVisualIssue && (
                <span className="w-1.5 h-1.5 rounded-full bg-purple-400" title="Vision analysis active" />
              )}
              {hasPlanning && (
                <span className="w-1.5 h-1.5 rounded-full bg-teal-400" title="Planning active" />
              )}
            </span>
          )}
          {update?.emotional_state && (
            <EmotionalStateBadge state={update.emotional_state} prevState={prevEmotionalState} />
          )}
          {update && (
            <span className="text-[10px] font-mono text-text-faint tabular-nums bg-surface-active/60 px-1.5 py-0.5 rounded">
              #{update.step_number}
            </span>
          )}
          {update?.is_done && (
            <span className="text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-success-muted text-success border border-success/20">
              ✓
            </span>
          )}
          {(update?.thought_history?.length ?? 0) > 0 && (
            <button
              onClick={onViewLogs}
              className="px-2 py-0.5 text-[10px] font-semibold text-primary bg-primary-muted hover:bg-primary/20 border border-primary/20 rounded transition-colors"
              title="View logs"
            >
              Logs
            </button>
          )}
        </div>
      </div>

      {/* ── Body ── */}
      <div className="flex-1 flex flex-col min-h-0 p-2 gap-2">
        {update ? (
          <>
            {/* Screenshot area — takes remaining space */}
            <div className="flex-1 min-h-0 relative rounded-lg overflow-hidden border border-border/40 bg-surface-active/30">
              {update.screenshot ? (
                <Image
                  src={update.screenshot}
                  alt="Agent screenshot"
                  fill
                  className="object-cover object-top"
                  unoptimized
                />
              ) : (
                <div className="absolute inset-0 flex items-center justify-center">
                  <div className={`w-6 h-6 rounded-full ${dotBg} opacity-10 blur-md animate-pulse`} />
                  <svg
                    className="h-4 w-4 animate-spin text-text-faint absolute"
                    xmlns="http://www.w3.org/2000/svg"
                    fill="none"
                    viewBox="0 0 24 24"
                  >
                    <circle className="opacity-20" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                    <path className="opacity-60" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                  </svg>
                </div>
              )}
              {/* Subtle gradient overlay */}
              <div className="absolute inset-x-0 bottom-0 h-6 bg-linear-to-t from-surface/80 to-transparent" />
            </div>

            {/* Live thought ticker — fixed at bottom */}
            <div className={`shrink-0 text-[11px] text-text-muted truncate px-2 py-1.5 rounded-md bg-surface-hover/60 border-l-2 ${
              isTeal ? 'border-teal/30' : 'border-purple/30'
            }`}>
              <span className="opacity-60 mr-1">▸</span>
              {update.thought?.slice(0, 80) || 'Processing...'}
            </div>

            {/* Visual issue badge */}
            {hasVisualIssue && (
              <div className="shrink-0 inline-flex items-center gap-1 text-[9px] font-medium bg-purple-500/10 text-purple-400 px-2 py-1 rounded-md border border-purple-500/20">
                <svg aria-hidden="true" className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                  <path strokeLinecap="round" strokeLinejoin="round" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
                </svg>
                Visual issue detected
              </div>
            )}

            {/* Compressed progress — optional */}
            {update.compressed_progress && (
              <div className="shrink-0 text-[10px] text-text-faint px-2 py-1 rounded-md bg-surface-active/40 flex items-start gap-1.5">
                <svg xmlns="http://www.w3.org/2000/svg" className="h-3 w-3 shrink-0 mt-0.5 opacity-60" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
                </svg>
                <span className="flex-1 min-w-0 truncate">{update.compressed_progress}</span>
              </div>
            )}
          </>
        ) : (
          /* Waiting state */
          <div className="flex-1 flex flex-col items-center justify-center text-text-faint gap-2">
            <div className="relative">
              <div className={`absolute inset-0 rounded-full ${dotBg} opacity-10 blur-md animate-pulse`} />
              <svg
                className="h-5 w-5 animate-spin relative"
                xmlns="http://www.w3.org/2000/svg"
                fill="none"
                viewBox="0 0 24 24"
              >
                <circle className="opacity-20" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-60" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
              </svg>
            </div>
            <span className="text-[10px] font-medium">Waiting…</span>
          </div>
        )}
      </div>
    </div>
  );
}
