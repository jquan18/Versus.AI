import React from 'react';

interface HeaderProps {
  wsConnected: boolean;
  testRunning: boolean;
  testStopping: boolean;
}

export default function Header({ wsConnected, testRunning, testStopping }: HeaderProps) {
  return (
    <header className="sticky top-0 z-40 border-b border-border/60 bg-background/80 backdrop-blur-xl">
      {/* Subtle top gradient line */}
      <div className="absolute top-0 left-0 right-0 h-[1px] bg-gradient-to-r from-transparent via-primary/50 to-transparent" />
      
      <div className="max-w-5xl mx-auto px-6 h-16 flex items-center justify-between">
        {/* Left: Brand */}
        <div className="flex items-center gap-3 group">
          <div className="relative">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-primary to-purple flex items-center justify-center text-sm font-bold text-white shadow-lg shadow-primary/20 group-hover:shadow-primary/40 transition-all duration-300">
              V
            </div>
            <div className="absolute -inset-0.5 rounded-xl bg-gradient-to-br from-primary to-purple opacity-0 group-hover:opacity-20 blur transition-opacity duration-300" />
          </div>
          <div>
            <h1 className="text-base font-bold leading-none gradient-text">Versus.AI</h1>
            <p className="text-[11px] text-text-faint leading-none mt-1 tracking-wide uppercase">
              Competitive UX Intelligence
            </p>
          </div>
        </div>

        {/* Right: Status badges */}
        <div className="flex items-center gap-2.5">
          {/* Connection badge */}
          <div
            className={`flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-full border backdrop-blur-sm transition-all duration-300 ${
              wsConnected
                ? 'bg-success-muted text-success border-success/20 shadow-sm shadow-success/10'
                : 'bg-danger-muted text-danger border-danger/20 shadow-sm shadow-danger/10'
            }`}
          >
            <span className="relative flex h-2 w-2">
              <span
                className={`absolute inline-flex h-full w-full rounded-full opacity-75 ${
                  wsConnected ? 'bg-success animate-ping' : 'bg-danger'
                }`}
              />
              <span
                className={`relative inline-flex h-2 w-2 rounded-full ${
                  wsConnected ? 'bg-success' : 'bg-danger'
                }`}
              />
            </span>
            {wsConnected ? 'Connected' : 'Disconnected'}
          </div>

          {/* Test status badge */}
          {testRunning && (
            <div
              className={`flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-full border backdrop-blur-sm transition-all duration-300 ${
                testStopping
                  ? 'bg-warning-muted text-warning border-warning/20 shadow-sm shadow-warning/10'
                  : 'bg-primary-muted text-primary-hover border-primary/20 shadow-sm shadow-primary/10'
              }`}
            >
              <span className="relative flex h-2 w-2">
                <span
                  className={`absolute inline-flex h-full w-full rounded-full opacity-75 animate-ping ${
                    testStopping ? 'bg-warning' : 'bg-primary'
                  }`}
                />
                <span
                  className={`relative inline-flex h-2 w-2 rounded-full ${
                    testStopping ? 'bg-warning' : 'bg-primary'
                  }`}
                />
              </span>
              {testStopping ? 'Generating Summary…' : 'Test Running'}
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
