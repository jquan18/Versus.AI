'use client';

import React from 'react';
import type { AgentUpdate, Persona } from '../../lib/types';
import BattleAgentCard from './BattleAgentCard';
import type { LogEntry } from './LogTerminal';

interface LiveBattleFeedProps {
  agentUpdates: Record<string, AgentUpdate>;
  personas: Persona[];
  derivUrl: string;
  competitorUrl: string;
  onViewLogs: (persona: string, site: string) => void;
}

function normalizeUrl(url: string): string {
  return url.replace(/^https?:\/\//, '').replace(/\/+$/, '');
}

function thoughtHistoryToLogEntries(update: AgentUpdate): LogEntry[] {
  if (!update.thought_history || update.thought_history.length === 0) {
    if (update.thought) {
      return [{ text: update.thought, severity: 'normal' }];
    }
    return [];
  }
  return update.thought_history.slice(-8).map((entry) => {
    let severity: LogEntry['severity'] = 'normal';
    if (entry.issue_detected) severity = 'danger';
    else if (entry.emotional_state === 'frustrated' || entry.emotional_state === 'distressed') severity = 'warning';
    else if (entry.metric_value > 6) severity = 'danger';
    else if (entry.metric_value > 3) severity = 'info';
    return {
      text: entry.thought?.slice(0, 120) || entry.action || 'Processing...',
      severity,
    };
  });
}

export default function LiveBattleFeed({
  agentUpdates,
  personas,
  derivUrl,
  competitorUrl,
  onViewLogs,
}: LiveBattleFeedProps) {
  const normalizedDeriv = normalizeUrl(derivUrl);
  const normalizedCompetitor = normalizeUrl(competitorUrl);

  const derivAgents: { persona: Persona; update?: AgentUpdate }[] = [];
  const competitorAgents: { persona: Persona; update?: AgentUpdate }[] = [];

  for (const persona of personas) {
    const derivKey = `${persona.name}-${normalizedDeriv}`;
    const compKey = `${persona.name}-${normalizedCompetitor}`;
    derivAgents.push({ persona, update: agentUpdates[derivKey] });
    competitorAgents.push({ persona, update: agentUpdates[compKey] });
  }

  return (
    <div className="cyber-grid min-h-[calc(100vh-8rem)] relative" aria-live="polite" aria-label="Live battle feed">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 p-6">
        {/* Left: Target Alpha (Deriv) */}
        <div>
          <div className="flex items-center gap-3 mb-4">
            <span className="w-6 h-6 rounded bg-primary/20 border border-primary/40 flex items-center justify-center text-[10px] font-mono font-bold text-primary">
              D
            </span>
            <span className="text-sm font-bold text-white uppercase tracking-wider">
              Target Alpha
            </span>
            <span className="text-[10px] font-mono text-text-faint truncate flex-1">
              {derivUrl}
            </span>
          </div>
          <div className="space-y-4">
            {derivAgents.map(({ persona, update }) => {
              const isCritical =
                update?.emotional_state === 'distressed' ||
                update?.emotional_state === 'breaking';
              return (
                <BattleAgentCard
                  key={`deriv-${persona.id}`}
                  agentName={persona.name}
                  taskLabel="Sign-up flow"
                  emotionalState={update?.emotional_state}
                  screenshot={update?.screenshot}
                  logEntries={update ? thoughtHistoryToLogEntries(update) : []}
                  frustrationValue={update?.metric_value ?? 0}
                  isCritical={isCritical}
                  onClickLog={() => onViewLogs(persona.name, derivUrl)}
                />
              );
            })}
          </div>
        </div>

        {/* Right: Target Bravo (Competitor) */}
        <div>
          <div className="flex items-center gap-3 mb-4">
            <span className="w-6 h-6 rounded bg-magenta/20 border border-magenta/40 flex items-center justify-center text-[10px] font-mono font-bold text-magenta">
              C
            </span>
            <span className="text-sm font-bold text-white uppercase tracking-wider">
              Target Bravo
            </span>
            <span className="text-[10px] font-mono text-text-faint truncate flex-1">
              {competitorUrl}
            </span>
          </div>
          <div className="space-y-4">
            {competitorAgents.map(({ persona, update }) => {
              const isCritical =
                update?.emotional_state === 'distressed' ||
                update?.emotional_state === 'breaking';
              return (
                <BattleAgentCard
                  key={`comp-${persona.id}`}
                  agentName={persona.name}
                  taskLabel="Sign-up flow"
                  emotionalState={update?.emotional_state}
                  screenshot={update?.screenshot}
                  logEntries={update ? thoughtHistoryToLogEntries(update) : []}
                  frustrationValue={update?.metric_value ?? 0}
                  isCritical={isCritical}
                  onClickLog={() => onViewLogs(persona.name, competitorUrl)}
                />
              );
            })}
          </div>
        </div>
      </div>

      {/* Bottom floating pill */}
      <div className="absolute bottom-6 left-1/2 -translate-x-1/2 bg-surface-dark/90 backdrop-blur-md border border-slate-700 rounded-full px-4 py-2 flex items-center gap-4 shadow-2xl z-30">
        <span className="text-[10px] text-text-muted uppercase tracking-widest">
          Active Region
        </span>
        <span className="material-icons text-primary text-sm">public</span>
        <span className="text-xs font-bold text-white">North America (East)</span>
        <div className="h-4 w-px bg-slate-700" />
        <div className="flex items-center gap-3 text-xs">
          <div className="flex items-center gap-1.5">
            <span className="w-2 h-2 bg-primary rounded-full" />
            <span className="text-text-muted">Target</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-2 h-2 bg-danger rounded-full" />
            <span className="text-text-muted">Rival</span>
          </div>
        </div>
      </div>
    </div>
  );
}
