'use client';

import React, { useState, useRef, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import ProjectSelector from './ProjectSelector';

interface HeaderProps {
  wsConnected: boolean;
  testRunning: boolean;
  testStopping: boolean;
  userEmail?: string | null;
  onSignOut?: () => void;
  selectedProjectId?: string | null;
  onProjectSelect?: (projectId: string | null) => void;
}

export default function Header({
  wsConnected,
  testRunning,
  testStopping,
  userEmail,
  onSignOut,
  selectedProjectId = null,
  onProjectSelect,
}: HeaderProps) {
  const router = useRouter();
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, []);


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

          {/* Divider */}
          <div className="h-8 w-px bg-primary/20" />

          {/* Project Selector */}
          {onProjectSelect && (
            <ProjectSelector
              selectedProjectId={selectedProjectId ?? null}
              onSelect={onProjectSelect}
            />
          )}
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
            <a
              href="/projects"
              className="w-11 h-11 rounded-lg bg-surface-dark/60 border border-primary/10 flex items-center justify-center text-text-muted hover:text-primary hover:border-primary/30 transition-colors cursor-pointer"
              aria-label="CI/CD Projects"
              title="CI/CD Projects"
            >
              <span className="material-icons text-lg">rocket_launch</span>
            </a>
            <button
              onClick={() => router.push('/history')}
              className="w-11 h-11 rounded-lg bg-surface-dark/60 border border-primary/10 flex items-center justify-center text-text-muted hover:text-primary hover:border-primary/30 transition-colors cursor-pointer"
              aria-label="History"
              title="Mission History"
            >
              <span className="material-icons text-lg">history</span>
            </button>
            <button
              className="w-11 h-11 rounded-lg bg-surface-dark/60 border border-primary/10 flex items-center justify-center text-text-muted hover:text-primary hover:border-primary/30 transition-colors cursor-pointer"
              aria-label="Settings"
            >
              <span className="material-icons text-lg">tune</span>
            </button>

            {/* User dropdown */}
            <div className="relative" ref={menuRef}>
              <button
                onClick={() => setMenuOpen(!menuOpen)}
                className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-surface-dark/60 border border-primary/10 hover:border-primary/30 transition-colors cursor-pointer"
              >
                <div className="w-6 h-6 rounded-full bg-primary/20 border border-primary/30 flex items-center justify-center">
                  <span className="material-icons text-primary text-xs">person</span>
                </div>
                {userEmail && (
                  <span className="font-mono text-[10px] text-text-muted max-w-[120px] truncate hidden sm:inline">
                    {userEmail}
                  </span>
                )}
                <span className="material-icons text-text-faint text-sm">expand_more</span>
              </button>

              {menuOpen && (
                <div className="absolute right-0 top-full mt-2 w-48 bg-surface-dark border border-primary/20 rounded-lg shadow-lg overflow-hidden z-50">
                  {userEmail && (
                    <div className="px-4 py-2 border-b border-primary/10">
                      <p className="font-mono text-[10px] text-text-faint truncate">{userEmail}</p>
                    </div>
                  )}
                  <button
                    onClick={() => { setMenuOpen(false); router.push('/history'); }}
                    className="w-full px-4 py-2.5 text-left font-mono text-xs text-text-muted hover:text-primary hover:bg-primary/5 transition-colors flex items-center gap-2"
                  >
                    <span className="material-icons text-sm">history</span>
                    Mission History
                  </button>
                  {onSignOut && (
                    <button
                      onClick={() => { setMenuOpen(false); onSignOut(); }}
                      className="w-full px-4 py-2.5 text-left font-mono text-xs text-text-muted hover:text-danger hover:bg-danger/5 transition-colors flex items-center gap-2 border-t border-primary/10"
                    >
                      <span className="material-icons text-sm">logout</span>
                      Sign Out
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </header>
  );
}
