'use client';

import React from 'react';

interface BattleHeaderProps {
  missionName: string;
  elapsedTime: string;
  activeAgents: number;
  totalAgents: number;
  globalFrustration: number;
  logTickerEntries: string[];
  onAbort: () => void;
  testRunning: boolean;
}

export default function BattleHeader({
  missionName,
  elapsedTime,
  activeAgents,
  totalAgents,
  globalFrustration,
  logTickerEntries,
  onAbort,
}: BattleHeaderProps) {
  const frustrationPct = Math.min(100, (globalFrustration / 10) * 100);
  // Duplicate entries for seamless marquee
  const tickerItems = [...logTickerEntries, ...logTickerEntries];

  return (
    <header className="h-16 bg-surface-dark border-b border-primary/20 flex items-center justify-between px-6 shadow-lg z-20" role="status" aria-live="polite" aria-label="Live mission status">
      {/* Left: Mission name + timer */}
      <div className="flex items-center gap-4 shrink-0">
        <span className="w-3 h-3 rounded-full bg-primary animate-pulse-fast" />
        <h1 className="text-xl font-bold tracking-widest text-primary uppercase">
          MISSION: {missionName}
        </h1>
        <div className="h-6 w-px bg-primary/20" />
        <div className="flex items-center gap-2 font-mono text-sm text-text-muted">
          <span className="material-icons text-sm">timer</span>
          <span>{elapsedTime}</span>
        </div>
      </div>

      {/* Center: Log ticker (marquee) */}
      <div className="flex-1 mx-8 overflow-hidden relative">
        {/* Gradient fade edges */}
        <div className="absolute left-0 inset-y-0 w-8 bg-gradient-to-r from-surface-dark to-transparent z-10" />
        <div className="absolute right-0 inset-y-0 w-8 bg-gradient-to-l from-surface-dark to-transparent z-10" />
        <div className="whitespace-nowrap flex gap-8 text-xs font-mono text-primary/80 animate-marquee">
          {tickerItems.map((entry, i) => (
            <span key={`${i}-${entry.substring(0, 10)}`} className="shrink-0">
              [LOG] {entry}
            </span>
          ))}
        </div>
      </div>

      {/* Right: Stats + Abort */}
      <div className="flex items-center gap-6 shrink-0">
        {/* Active Agents */}
        <div className="flex flex-col items-end">
          <span className="text-[10px] uppercase tracking-wider text-text-faint">
            Agents
          </span>
          <span className="text-lg font-bold text-white font-mono">
            {activeAgents}/{totalAgents}
          </span>
        </div>

        {/* Global Frustration meter */}
        <div className="flex flex-col items-end w-32">
          <div className="flex justify-between w-full mb-1">
            <span className="text-[10px] uppercase tracking-wider text-text-faint">
              Frustration
            </span>
            <span className="text-[10px] font-bold text-warning font-mono">
              {globalFrustration.toFixed(1)}/10
            </span>
          </div>
          <div className="h-1.5 bg-surface-darker rounded-full overflow-hidden w-full">
            <div
              className="h-full meter-gradient rounded-full transition-all duration-500"
              style={{ width: `${frustrationPct}%` }}
            />
          </div>
        </div>

        {/* Abort button */}
        <button
          onClick={onAbort}
          className="bg-danger/10 hover:bg-danger/20 border border-danger text-danger px-4 py-2 rounded uppercase text-xs font-bold tracking-widest flex items-center gap-2 transition-colors cursor-pointer"
          aria-label="Abort mission"
        >
          <span className="material-icons text-sm">pan_tool</span>
          ABORT
        </button>
      </div>
    </header>
  );
}
