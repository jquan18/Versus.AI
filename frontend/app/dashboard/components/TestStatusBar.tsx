import React from 'react';

interface TestStatusBarProps {
  testRunning: boolean;
  testStopping: boolean;
  aiInstruction: string;
  networkProfile: string;
  deviceProfile: string;
  activeAgents: number;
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
  totalAgents,
  onStop,
}: TestStatusBarProps) {
  const pct = totalAgents > 0 ? Math.round((activeAgents / totalAgents) * 100) : 0;

  return (
    <div className="card p-4">
      {/* Top row: status info + stop button */}
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-3 flex-wrap">
          {/* Status dot */}
          <div className="flex items-center gap-1.5">
            <span
              className={`w-2 h-2 rounded-full ${
                testRunning ? 'bg-primary animate-pulse' : 'bg-success'
              }`}
            />
            <span className="text-xs font-medium text-text-primary">
              {testRunning ? 'Running' : 'Completed'}
            </span>
          </div>

          <span className="text-xs text-text-faint">·</span>
          <span className="text-xs text-text-muted truncate max-w-[200px]">{aiInstruction}</span>
          <span className="text-xs text-text-faint">·</span>
          <span className="text-xs text-text-muted">{networkProfile} · {deviceProfile}</span>
          <span className="text-xs text-text-faint">·</span>
          <span className="text-xs text-text-muted">
            {activeAgents}/{totalAgents} agents
          </span>
        </div>

        {testRunning && (
          <button
            onClick={onStop}
            disabled={testStopping}
            className={`px-4 py-1.5 rounded-lg text-xs font-semibold transition-base ${
              testStopping
                ? 'bg-warning text-black cursor-wait'
                : 'bg-danger hover:bg-danger/90 text-white'
            } disabled:opacity-50`}
          >
            {testStopping ? 'Stopping…' : 'Stop Test'}
          </button>
        )}
      </div>

      {/* Progress bar */}
      <div className="w-full bg-surface-active rounded-full h-1.5 overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-700 ${
            testRunning ? 'bg-primary' : 'bg-success'
          }`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}
