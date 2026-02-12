'use client';

import React from 'react';

interface StatusBadgeProps {
  state: 'healthy' | 'warning' | 'critical' | 'active';
  label: string;
  pulse?: boolean;
}

const STATE_COLORS: Record<StatusBadgeProps['state'], { dot: string; text: string; bg: string; border: string }> = {
  healthy: { dot: 'bg-success', text: 'text-success', bg: 'bg-success/10', border: 'border-success/30' },
  warning: { dot: 'bg-warning', text: 'text-warning', bg: 'bg-warning/10', border: 'border-warning/30' },
  critical: { dot: 'bg-danger', text: 'text-danger', bg: 'bg-danger/10', border: 'border-danger/30' },
  active: { dot: 'bg-primary', text: 'text-primary', bg: 'bg-primary/10', border: 'border-primary/30' },
};

export default function StatusBadge({ state, label, pulse = false }: StatusBadgeProps) {
  const colors = STATE_COLORS[state];

  return (
    <div className={`flex items-center gap-2 ${colors.bg} border ${colors.border} px-2 py-1 rounded-full`}>
      <span className={`w-2 h-2 rounded-full ${colors.dot} ${pulse ? 'animate-pulse' : ''}`} />
      <span className={`text-xs font-bold ${colors.text} uppercase tracking-wider`}>
        {label}
      </span>
    </div>
  );
}
