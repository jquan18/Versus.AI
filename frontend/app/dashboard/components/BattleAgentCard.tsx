'use client';

import React from 'react';
import type { EmotionalState } from '../../lib/types';
import StatusBadge from './StatusBadge';
import SimulatedViewport from './SimulatedViewport';
import LogTerminal from './LogTerminal';
import type { LogEntry } from './LogTerminal';
import FrustrationBar from './FrustrationBar';

interface BattleAgentCardProps {
  agentName: string;
  taskLabel: string;
  emotionalState?: EmotionalState | null;
  screenshot?: string;
  logEntries: LogEntry[];
  frustrationValue: number;
  isCritical?: boolean;
  onClickLog?: () => void;
}

function mapEmotionToState(emotion: EmotionalState): 'healthy' | 'warning' | 'critical' | 'active' {
  switch (emotion) {
    case 'calm':
    case 'uneasy':
      return 'healthy';
    case 'frustrated':
      return 'warning';
    case 'distressed':
    case 'breaking':
      return 'critical';
    default:
      return 'active';
  }
}

export default function BattleAgentCard({
  agentName,
  taskLabel,
  emotionalState,
  screenshot,
  logEntries,
  frustrationValue,
  isCritical = false,
  onClickLog,
}: BattleAgentCardProps) {
  return (
    <article
      className={`bg-surface-dark border ${
        isCritical
          ? 'border-danger/40 shadow-[0_0_15px_rgba(239,68,68,0.1)] glitch-active'
          : 'border-primary/20'
      } rounded-lg p-4 shadow-lg relative overflow-hidden`}
    >
      {/* Critical red overlay */}
      {isCritical && (
        <div className="absolute inset-0 bg-danger/5 pointer-events-none z-0" />
      )}

      {/* Status Header */}
      <div className="flex justify-between items-start mb-4 relative z-10">
        <div className="flex flex-col">
          <div className="flex items-center gap-2">
            <span
              className={`material-icons text-sm ${
                isCritical ? 'text-danger' : 'text-primary animate-spin'
              }`}
            >
              {isCritical ? 'error_outline' : 'sync'}
            </span>
            <span
              className={`text-sm font-mono font-bold ${
                isCritical ? 'text-danger' : 'text-primary'
              }`}
            >
              {agentName}
            </span>
          </div>
          <span className="text-[10px] text-text-faint uppercase tracking-widest mt-1">
            Task: {taskLabel}
          </span>
        </div>
        {emotionalState && (
          <StatusBadge
            state={mapEmotionToState(emotionalState)}
            label={emotionalState}
            pulse={isCritical}
          />
        )}
      </div>

      {/* Grid: Viewport + Data */}
      <div className="grid grid-cols-12 gap-4 relative z-10">
        <div className="col-span-4">
          <SimulatedViewport screenshot={screenshot} isCritical={isCritical} />
        </div>
        <div className="col-span-8 flex flex-col gap-3">
          <LogTerminal
            entries={logEntries}
            glowColor={isCritical ? 'danger' : 'primary'}
            maxHeight="180px"
          />
          <FrustrationBar value={frustrationValue} showLabel size="sm" />
        </div>
      </div>

      {/* Log button */}
      {onClickLog && (
        <button
          onClick={onClickLog}
          className="mt-3 text-[10px] font-mono text-primary/70 hover:text-primary transition-colors cursor-pointer uppercase tracking-wider relative z-10"
        >
          View Full Log &rarr;
        </button>
      )}
    </article>
  );
}
