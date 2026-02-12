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
        <PolarGrid stroke="#1e3a4a" />
        <PolarAngleAxis
          dataKey="dimension"
          tick={{ fill: '#94a3b8', fontSize: 10 }}
        />
        <PolarRadiusAxis tick={false} axisLine={false} />
        <Radar
          name="Your Flow"
          dataKey="yours"
          stroke="#0da6f2"
          fill="#0da6f2"
          fillOpacity={0.3}
        />
        <Radar
          name="Competitor"
          dataKey="competitor"
          stroke="#ec4899"
          fill="#ec4899"
          fillOpacity={0.2}
        />
      </RadarChart>
    </ResponsiveContainer>
  );
}
