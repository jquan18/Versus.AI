'use client';

import React, { useEffect, useRef } from 'react';

export interface LogEntry {
  text: string;
  severity: 'info' | 'warning' | 'danger' | 'normal';
}

interface LogTerminalProps {
  entries: LogEntry[];
  glowColor?: 'primary' | 'warning' | 'danger';
  maxHeight?: string;
}

const SEVERITY_COLORS: Record<LogEntry['severity'], string> = {
  info: 'text-primary/70',
  warning: 'text-warning',
  danger: 'text-danger',
  normal: 'text-white',
};

const GLOW_COLORS: Record<string, string> = {
  primary: 'via-primary/50',
  warning: 'via-warning/50',
  danger: 'via-danger/50',
};

export default function LogTerminal({
  entries,
  glowColor = 'primary',
  maxHeight = '200px',
}: LogTerminalProps) {
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [entries]);

  return (
    <div className="bg-black/40 rounded border border-slate-700 p-3 font-mono text-xs relative overflow-hidden flex-1 break-words">
      {/* Top glow bar */}
      <div
        className={`absolute top-0 left-0 w-full h-1 bg-gradient-to-r from-transparent ${GLOW_COLORS[glowColor]} to-transparent`}
      />

      {/* Log label */}
      <div className="text-slate-400 mb-1 opacity-50 text-[10px] uppercase tracking-widest">
        Log:
      </div>

      {/* Log entries */}
      <div
        ref={scrollRef}
        className="space-y-1 overflow-y-auto"
        style={{ maxHeight }}
      >
        {entries.length === 0 ? (
          <p className="text-text-faint opacity-50">Awaiting data...</p>
        ) : (
          entries.map((entry, i) => (
            <p
              key={i}
              className={`${SEVERITY_COLORS[entry.severity]} ${
                i === entries.length - 1 ? 'cursor' : ''
              }`}
            >
              &gt; {entry.text}
            </p>
          ))
        )}
      </div>
    </div>
  );
}
