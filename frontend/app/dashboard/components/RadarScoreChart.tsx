'use client';

import React from 'react';
import {
  RadarChart,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  Radar,
  ResponsiveContainer,
} from 'recharts';

// Design token references — keep in sync with globals.css / MASTER_DESIGN.md §2
const CHART_COLORS = {
  grid: '#1e3a4a',      // --color-surface-hover
  primary: '#0da6f2',   // --color-primary
  competitor: '#ec4899', // --color-magenta
  tickText: '#94a3b8',  // --color-text-muted
} as const;

interface RadarScores {
  speed: number;
  clarity: number;
  navigation: number;
  trust: number;
  accessibility: number;
}

interface RadarSeries {
  label: string;
  scores: RadarScores;
  color?: string;
}

interface RadarScoreChartProps {
  series: RadarSeries[];
}

const SERIES_COLORS = [
  CHART_COLORS.primary,
  CHART_COLORS.competitor,
  '#22c55e',
  '#f59e0b',
  '#8b5cf6',
];

export default function RadarScoreChart({ series }: RadarScoreChartProps) {
  const keys = series.map((_, idx) => `series_${idx}`);
  const data = [
    { dimension: 'Speed' },
    { dimension: 'Accessibility' },
    { dimension: 'Clarity' },
    { dimension: 'Navigation' },
    { dimension: 'Trust' },
  ].map((row, rowIdx) => {
    const dimension = row.dimension;
    const withValues: Record<string, number | string> = { dimension };
    series.forEach((s, idx) => {
      const key = keys[idx];
      const scores = s.scores;
      const value =
        rowIdx === 0 ? scores.speed :
          rowIdx === 1 ? scores.accessibility :
            rowIdx === 2 ? scores.clarity :
              rowIdx === 3 ? scores.navigation :
                scores.trust;
      withValues[key] = value;
    });
    return withValues;
  });

  return (
    <ResponsiveContainer width="100%" height={300}>
      <RadarChart cx="50%" cy="50%" outerRadius="80%" data={data}>
        <PolarGrid stroke={CHART_COLORS.grid} />
        <PolarAngleAxis
          dataKey="dimension"
          tick={{ fill: CHART_COLORS.tickText, fontSize: 10 }}
        />
        <PolarRadiusAxis tick={false} axisLine={false} />
        {series.map((s, idx) => (
          <Radar
            key={keys[idx]}
            name={s.label}
            dataKey={keys[idx]}
            stroke={s.color || SERIES_COLORS[idx % SERIES_COLORS.length]}
            fill={s.color || SERIES_COLORS[idx % SERIES_COLORS.length]}
            fillOpacity={0.2}
          />
        ))}
      </RadarChart>
    </ResponsiveContainer>
  );
}
