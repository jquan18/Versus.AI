import React from 'react';
import Image from 'next/image';
import type { Persona, AgentUpdate } from '../../lib/types';
import PersonaIcon from './PersonaIcon';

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
  const isTeal = siteColor === 'teal';
  const border = isTeal ? 'border-teal/40' : 'border-purple/40';
  const accent = isTeal ? 'text-teal' : 'text-purple';
  const dotBg = isTeal ? 'bg-teal' : 'bg-purple';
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
