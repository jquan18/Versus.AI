import React from 'react';

interface HeaderProps {
  wsConnected: boolean;
  testRunning: boolean;
  testStopping: boolean;
}

export default function Header({ wsConnected, testRunning, testStopping }: HeaderProps) {
  return (
    <header className="sticky top-0 z-40 border-b border-border bg-background/95 backdrop-blur-sm">
      <div className="max-w-5xl mx-auto px-6 h-14 flex items-center justify-between">
        {/* Left: Brand */}
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-primary flex items-center justify-center text-sm font-bold text-white">
            V
          </div>
          <div>
            <h1 className="text-base font-semibold leading-none">Versus.AI</h1>
            <p className="text-[11px] text-text-faint leading-none mt-0.5">
              Competitive UX Intelligence
            </p>
          </div>
        </div>

        {/* Right: Status badges */}
        <div className="flex items-center gap-2.5">
          {/* Connection badge */}
          <div
            className={`flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-md border ${
              wsConnected
                ? 'bg-success-muted text-success border-success/20'
                : 'bg-danger-muted text-danger border-danger/20'
            }`}
          >
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                wsConnected ? 'bg-success' : 'bg-danger'
              }`}
            />
            {wsConnected ? 'Connected' : 'Disconnected'}
          </div>

          {/* Test status badge */}
          {testRunning && (
            <div
              className={`flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-md border ${
                testStopping
                  ? 'bg-warning-muted text-warning border-warning/20'
                  : 'bg-primary-muted text-primary border-primary/20'
              }`}
            >
              <span
                className={`w-1.5 h-1.5 rounded-full animate-pulse ${
                  testStopping ? 'bg-warning' : 'bg-primary'
                }`}
              />
              {testStopping ? 'Generating Summary…' : 'Test Running'}
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
