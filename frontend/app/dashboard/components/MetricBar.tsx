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
    <span className={`text-xs font-semibold px-2.5 py-0.5 rounded-full ${text} ${bg}`}>
      {value}/10
    </span>
  );
}

export default function MetricBar({ value, label, max = 10 }: MetricBarProps) {
  const { text, barBg } = getMetricColor(value);
  const pct = Math.min((value / max) * 100, 100);

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between">
        <span className="text-xs text-text-muted capitalize">{label}</span>
        <span className={`text-xs font-semibold ${text}`}>{value}/{max}</span>
      </div>
      <div className="w-full bg-surface-active rounded-full h-1.5 overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-500 ${barBg}`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}
