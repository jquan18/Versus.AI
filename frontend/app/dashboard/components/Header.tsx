'use client';

import React from 'react';

interface HeaderProps {
  wsConnected: boolean;
  testRunning: boolean;
  testStopping: boolean;
}

export default function Header({ wsConnected, testRunning, testStopping }: HeaderProps) {
  return (
    <header className="sticky top-0 z-40 border-b border-primary/20 bg-surface-darker/90 backdrop-blur-md">
      {/* Top glow line */}
      <div className="absolute top-0 left-0 right-0 h-[1px] bg-gradient-to-r from-transparent via-primary/50 to-transparent" />

      <div className="max-w-[1600px] mx-auto px-6 h-16 flex items-center justify-between">
        {/* Left: Brand */}
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded bg-primary/20 border border-primary shadow-glow-sm flex items-center justify-center">
            <span className="material-icons text-primary text-lg">token</span>
          </div>
          <div>
            <h1 className="font-bold text-lg tracking-wider text-white">
              VERSUS<span className="text-primary">.AI</span>
            </h1>
            <p className="text-[10px] text-primary/60 font-mono tracking-[0.2em] uppercase">
              Autonomous Mission Control
            </p>
          </div>
        </div>

        {/* Right: Status + Actions */}
        <div className="flex items-center gap-6">
          {/* System Status */}
          <div className="flex flex-col items-end">
            <div className="flex items-center gap-2">
              <span
                className={`w-2 h-2 rounded-full ${
                  wsConnected
                    ? 'bg-success shadow-glow-success animate-pulse'
                    : 'bg-danger'
                }`}
              />
              <span
                className={`text-xs font-mono ${
                  wsConnected ? 'text-success' : 'text-danger'
                }`}
              >
                {wsConnected ? 'SYSTEM: ONLINE' : 'SYSTEM: OFFLINE'}
              </span>
            </div>
            <span className="text-[10px] font-mono text-text-faint">PING: 24ms</span>
          </div>

          {/* Test status badge */}
          {testRunning && (
            <div
              className={`flex items-center gap-2 px-3 py-1 rounded-full border ${
                testStopping
                  ? 'bg-warning/10 border-warning/30'
                  : 'bg-primary-muted border-primary/30'
              }`}
            >
              <span
                className={`w-2 h-2 rounded-full animate-pulse ${
                  testStopping ? 'bg-warning' : 'bg-primary'
                }`}
              />
              <span
                className={`text-xs font-bold uppercase tracking-wider ${
                  testStopping ? 'text-warning' : 'text-primary'
                }`}
              >
                {testStopping ? 'GENERATING SUMMARY' : 'MISSION ACTIVE'}
              </span>
            </div>
          )}

          <div className="h-8 w-px bg-primary/20" />

          {/* Action buttons */}
          <div className="flex items-center gap-3">
            <button
              className="w-11 h-11 rounded-lg bg-surface-dark/60 border border-primary/10 flex items-center justify-center text-text-muted hover:text-primary hover:border-primary/30 transition-colors cursor-pointer"
              aria-label="Notifications"
            >
              <span className="material-icons text-lg">notifications</span>
            </button>
            <button
              className="w-11 h-11 rounded-lg bg-surface-dark/60 border border-primary/10 flex items-center justify-center text-text-muted hover:text-primary hover:border-primary/30 transition-colors cursor-pointer"
              aria-label="Settings"
            >
              <span className="material-icons text-lg">tune</span>
            </button>
            <div className="w-8 h-8 rounded-full bg-slate-700 border border-slate-600 flex items-center justify-center">
              <span className="material-icons text-text-muted text-sm">person</span>
            </div>
          </div>
        </div>
      </div>
    </header>
  );
}
