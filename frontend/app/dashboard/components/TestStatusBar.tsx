import React, { useState, useEffect, useRef } from 'react';

interface TestStatusBarProps {
  testRunning: boolean;
  testStopping: boolean;
  aiInstruction: string;
  networkProfile: string;
  deviceProfile: string;
  activeAgents?: number;
  completedAgents: number;
  totalAgents: number;
  onStop: () => void;
  onBackToConfig?: () => void;
  showScorecard?: boolean;
  onToggleScorecard?: () => void;
}

function formatElapsed(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

export default function TestStatusBar({
  testRunning,
  testStopping,
  aiInstruction,
  networkProfile,
  deviceProfile,
  completedAgents,
  totalAgents,
  onStop,
  onBackToConfig,
  showScorecard,
  onToggleScorecard,
}: Readonly<TestStatusBarProps>) {
  const pct = totalAgents > 0 ? Math.round((completedAgents / totalAgents) * 100) : 0;

  // Elapsed timer — use ref to track start time
  const [elapsed, setElapsed] = useState(0);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const startTimeRef = useRef<number>(0);

  useEffect(() => {
    if (testRunning) {
      startTimeRef.current = Date.now();
      timerRef.current = setInterval(() => {
        setElapsed(Math.floor((Date.now() - startTimeRef.current) / 1000));
      }, 1000);
    } else if (timerRef.current) {
      clearInterval(timerRef.current);
    }
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [testRunning]);

  return (
    <div className="shrink-0 border-b border-border/40 bg-surface/50 backdrop-blur-sm">
      {/* Main row */}
      <div className="flex items-center gap-3 px-4 py-2">
        {/* Status pill */}
        <div className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] font-bold shrink-0 ${
          testRunning
            ? 'bg-primary-muted border-primary/20 text-primary-hover'
            : 'bg-success-muted border-success/20 text-success'
        }`}>
          <span className="relative flex h-2 w-2">
            <span
              className={`absolute inline-flex h-full w-full rounded-full opacity-75 ${
                testRunning ? 'bg-primary animate-ping' : 'bg-success'
              }`}
            />
            <span
              className={`relative inline-flex h-2 w-2 rounded-full ${
                testRunning ? 'bg-primary' : 'bg-success'
              }`}
            />
          </span>
          {testRunning ? 'Running' : 'Completed'}
        </div>

        {/* Elapsed timer */}
        <span className="text-xs font-mono text-text-faint tabular-nums bg-surface-active/60 px-2 py-0.5 rounded shrink-0">
          {formatElapsed(elapsed)}
        </span>

        {/* Mission */}
        <span className="text-[11px] text-text-muted truncate min-w-0 flex-1">
          {aiInstruction}
        </span>

        {/* Config badges */}
        <div className="hidden sm:flex items-center gap-1.5 shrink-0">
          <span className="text-[10px] font-medium text-text-faint bg-surface-active/60 px-1.5 py-0.5 rounded">
            📡 {networkProfile}
          </span>
          <span className="text-[10px] font-medium text-text-faint bg-surface-active/60 px-1.5 py-0.5 rounded">
            📱 {deviceProfile}
          </span>
        </div>

        {/* Agent count */}
        <span className="text-[11px] font-bold text-text-secondary bg-surface-active px-2 py-0.5 rounded shrink-0">
          {completedAgents}/{totalAgents}
        </span>

        {/* Progress mini-bar */}
        <div className="w-16 bg-surface-active rounded-full h-1.5 overflow-hidden shrink-0 hidden sm:block">
          <div
            className={`h-full rounded-full transition-all duration-700 ${
              testRunning
                ? 'bg-linear-to-r from-primary to-primary-hover'
                : 'bg-linear-to-r from-success to-emerald-400'
            }`}
            style={{ width: `${pct}%` }}
          />
        </div>

        {/* Action button */}
        {testRunning && (
          <button
            onClick={onStop}
            disabled={testStopping}
            className={`px-4 py-1.5 rounded-lg text-[11px] font-bold transition-all duration-200 shrink-0 ${
              testStopping
                ? 'bg-warning text-black cursor-wait'
                : 'btn-danger-gradient text-white hover:shadow-lg hover:shadow-danger/20'
            } disabled:opacity-50`}
          >
            {testStopping ? 'Stopping…' : '■ Stop Test'}
          </button>
        )}
        {!testRunning && onToggleScorecard && (
          <button
            onClick={onToggleScorecard}
            className={`px-4 py-1.5 text-[11px] font-semibold rounded-lg border transition-all duration-200 shrink-0 ${
              showScorecard
                ? 'text-primary border-primary/30 bg-primary-muted hover:bg-primary/20'
                : 'text-text-muted border-border/50 bg-surface-active hover:bg-border'
            }`}
          >
            <span className="inline-flex items-center gap-1">
              <svg className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
              </svg>
              {showScorecard ? 'Live View' : 'Scorecard'}
            </span>
          </button>
        )}
        {!testRunning && onBackToConfig && (
          <button
            onClick={onBackToConfig}
            className="group px-4 py-1.5 text-[11px] font-semibold text-text-muted bg-surface-active hover:bg-border rounded-lg border border-border/50 transition-all duration-200 shrink-0"
          >
            <span className="inline-flex items-center gap-1">
              <svg className="w-3 h-3 transition-transform duration-200 group-hover:-translate-x-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M10 19l-7-7m0 0l7-7m-7 7h18" />
              </svg>
              Configure
            </span>
          </button>
        )}
      </div>

      {/* Full-width progress bar (thin) */}
      <div className="relative w-full bg-surface-active h-0.5 overflow-hidden">
        <div
          className={`h-full transition-all duration-700 ${
            testRunning
              ? 'bg-linear-to-r from-primary to-primary-hover'
              : 'bg-linear-to-r from-success to-emerald-400'
          }`}
          style={{ width: `${pct}%` }}
        />
        {testRunning && pct > 0 && (
          <div
            className="absolute inset-y-0 left-0 overflow-hidden"
            style={{ width: `${pct}%` }}
          >
            <div className="w-full h-full animate-shimmer bg-linear-to-r from-transparent via-white/20 to-transparent" />
          </div>
        )}
      </div>
    </div>
  );
}
