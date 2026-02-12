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

interface RadarScoreChartProps {
  yourScores: {
    speed: number;
    clarity: number;
    navigation: number;
    trust: number;
    accessibility: number;
  };
  competitorScores: {
    speed: number;
    clarity: number;
    navigation: number;
    trust: number;
    accessibility: number;
  };
}

export default function RadarScoreChart({ yourScores, competitorScores }: RadarScoreChartProps) {
  const data = [
    { dimension: 'Speed', yours: yourScores.speed, competitor: competitorScores.speed },
    { dimension: 'Accessibility', yours: yourScores.accessibility, competitor: competitorScores.accessibility },
    { dimension: 'Clarity', yours: yourScores.clarity, competitor: competitorScores.clarity },
    { dimension: 'Navigation', yours: yourScores.navigation, competitor: competitorScores.navigation },
    { dimension: 'Trust', yours: yourScores.trust, competitor: competitorScores.trust },
  ];

  return (
    <ResponsiveContainer width="100%" height={300}>
      <RadarChart cx="50%" cy="50%" outerRadius="80%" data={data}>
        <PolarGrid stroke={CHART_COLORS.grid} />
        <PolarAngleAxis
          dataKey="dimension"
          tick={{ fill: CHART_COLORS.tickText, fontSize: 10 }}
        />
        <PolarRadiusAxis tick={false} axisLine={false} />
        <Radar
          name="Your Flow"
          dataKey="yours"
          stroke={CHART_COLORS.primary}
          fill={CHART_COLORS.primary}
          fillOpacity={0.3}
        />
        <Radar
          name="Competitor"
          dataKey="competitor"
          stroke={CHART_COLORS.competitor}
          fill={CHART_COLORS.competitor}
          fillOpacity={0.2}
        />
      </RadarChart>
    </ResponsiveContainer>
  );
}

