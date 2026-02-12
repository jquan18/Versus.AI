'use client';

import React from 'react';

interface MetricBarProps {
  value: number;
  label: string;
  max?: number;
}

function getMetricColor(value: number): { text: string; bg: string; barBg: string } {
  if (value >= 7) return { text: 'text-danger', bg: 'bg-danger-muted', barBg: 'bg-danger' };
  if (value >= 4) return { text: 'text-warning', bg: 'bg-warning-muted', barBg: 'bg-warning' };
  return { text: 'text-success', bg: 'bg-success-muted', barBg: 'bg-success' };
}

export function MetricPill({ value }: { value: number }) {
  const { text, bg } = getMetricColor(value);
  return (
    <span className={`text-xs font-bold font-mono px-3 py-1 rounded-full border ${text} ${bg} ${value >= 7 ? 'border-danger/20' : value >= 4 ? 'border-warning/20' : 'border-success/20'
      }`}>
      {value}/10
    </span>
  );
}

export default function MetricBar({ value, label, max = 10 }: MetricBarProps) {
  const { text, barBg } = getMetricColor(value);
  const pct = Math.min((value / max) * 100, 100);

  return (
    <div className="space-y-2 bg-surface-hover/30 rounded-xl p-3 border border-primary/10">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-text-muted capitalize">{label}</span>
        <span className={`text-xs font-bold ${text}`}>{value}/{max}</span>
      </div>
      <div className="relative w-full bg-surface-darker rounded-full h-2 overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-700 ease-out ${barBg}`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}
