'use client';

import React from 'react';

interface FrustrationBarProps {
  value: number;
  showLabel?: boolean;
  size?: 'sm' | 'md';
}

function getSegmentColor(index: number): string {
  if (index < 3) return 'bg-success';
  if (index < 6) return 'bg-warning';
  return 'bg-danger';
}

export default function FrustrationBar({ value, showLabel = false, size = 'md' }: FrustrationBarProps) {
  const height = size === 'sm' ? 'h-1.5' : 'h-2';
  const filledSegments = Math.min(10, Math.max(0, Math.round(value)));

  return (
    <div>
      {showLabel && (
        <div className="flex justify-between items-center mb-1.5">
          <span className="text-[10px] font-mono uppercase tracking-widest text-text-faint">
            Frustration Index
          </span>
          <span className="text-[10px] font-mono font-bold text-text-secondary">
            {value.toFixed(1)}/10
          </span>
        </div>
      )}
      <div className="flex gap-0.5">
        {Array.from({ length: 10 }, (_, i) => (
          <div
            key={i}
            className={`flex-1 ${height} rounded-sm transition-colors duration-300 ${
              i < filledSegments ? getSegmentColor(i) : 'bg-slate-700'
            }`}
          />
        ))}
      </div>
    </div>
  );
}
