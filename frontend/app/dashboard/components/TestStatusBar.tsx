import React from 'react';

interface TestStatusBarProps {
  testRunning: boolean;
  testStopping: boolean;
  aiInstruction: string;
  networkProfile: string;
  deviceProfile: string;
  activeAgents: number;
  completedAgents: number;
  totalAgents: number;
  onStop: () => void;
}

export default function TestStatusBar({
  testRunning,
  testStopping,
  aiInstruction,
  networkProfile,
  deviceProfile,
  activeAgents,
  completedAgents,
  totalAgents,
  onStop,
}: TestStatusBarProps) {
  const pct = totalAgents > 0 ? Math.round((completedAgents / totalAgents) * 100) : 0;

  return (
    <div className={`card p-5 animate-slide-down ${testRunning ? 'glow-primary' : 'glow-success'}`}>
      {/* Top row: status info + stop button */}
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-3 flex-wrap">
          {/* Status indicator */}
          <div className={`flex items-center gap-2 px-3 py-1.5 rounded-full border ${
            testRunning
              ? 'bg-primary-muted border-primary/20'
              : 'bg-success-muted border-success/20'
          }`}>
            <span className="relative flex h-2.5 w-2.5">
              <span
                className={`absolute inline-flex h-full w-full rounded-full opacity-75 ${
                  testRunning ? 'bg-primary animate-ping' : 'bg-success'
                }`}
              />
              <span
                className={`relative inline-flex h-2.5 w-2.5 rounded-full ${
                  testRunning ? 'bg-primary' : 'bg-success'
                }`}
              />
            </span>
            <span className={`text-xs font-bold ${testRunning ? 'text-primary-hover' : 'text-success'}`}>
              {testRunning ? 'Running' : 'Completed'}
            </span>
          </div>

          <span className="text-xs text-text-muted truncate max-w-[200px] bg-surface-active/60 px-2.5 py-1 rounded-lg">
            {aiInstruction}
          </span>
          <div className="flex items-center gap-1.5">
            <span className="text-[11px] font-medium text-text-faint bg-surface-active/60 px-2 py-0.5 rounded">
              📡 {networkProfile}
            </span>
            <span className="text-[11px] font-medium text-text-faint bg-surface-active/60 px-2 py-0.5 rounded">
              📱 {deviceProfile}
            </span>
          </div>
          <span className="text-xs font-bold text-text-secondary bg-surface-active px-2.5 py-1 rounded-lg">
            {activeAgents}/{totalAgents} agents
          </span>
        </div>

        {testRunning && (
          <button
            onClick={onStop}
            disabled={testStopping}
            className={`px-5 py-2 rounded-xl text-xs font-bold transition-all duration-300 ${
              testStopping
                ? 'bg-warning text-black cursor-wait'
                : 'btn-danger-gradient text-white'
            } disabled:opacity-50`}
          >
            {testStopping ? 'Stopping…' : 'Stop Test'}
          </button>
        )}
      </div>

      {/* Progress bar */}
      <div className="relative w-full bg-surface-active rounded-full h-2 overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-700 ${
            testRunning
              ? 'bg-gradient-to-r from-primary to-primary-hover'
              : 'bg-gradient-to-r from-success to-emerald-400'
          }`}
          style={{ width: `${pct}%` }}
        />
        {/* Shimmer effect on active progress */}
        {testRunning && (
          <div
            className="absolute inset-y-0 left-0 overflow-hidden rounded-full"
            style={{ width: `${pct}%` }}
          >
            <div className="w-full h-full animate-shimmer bg-gradient-to-r from-transparent via-white/10 to-transparent" />
          </div>
        )}
      </div>
      <div className="flex justify-between mt-2">
        <span className="text-[11px] text-text-faint">Progress</span>
        <span className={`text-[11px] font-bold ${testRunning ? 'text-primary' : 'text-success'}`}>{pct}%</span>
      </div>
    </div>
  );
}
