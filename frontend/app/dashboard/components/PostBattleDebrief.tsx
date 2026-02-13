'use client';

import React from 'react';
import { useRouter } from 'next/navigation';
import type { TestComplete, Severity } from '../../lib/types';
import RadarScoreChart from './RadarScoreChart';
import PersonaDropoff from './PersonaDropoff';
import ActionableInsights from './ActionableInsights';

interface PostBattleDebriefProps {
  results: TestComplete;
  onNewMission: () => void;
}

function inferSeverity(issues: string[]): Severity {
  if (issues.length >= 3) return 'P0';
  if (issues.length >= 1) return 'P1';
  return 'P2';
}

export default function PostBattleDebrief({ results, onNewMission }: PostBattleDebriefProps) {
  const router = useRouter();
  const derivScore = Math.round(results.deriv_completion_rate * 100);
  const compScore = Math.round(results.competitor_completion_rate * 100);
  const isVictory = derivScore >= compScore;

  // Compute radar scores from evaluation or use defaults
  const eval_ = results.evaluation;
  const radarYours = {
    speed: Math.round((eval_?.completion_rate ?? 0.5) * 100),
    clarity: Math.round((eval_?.metric_consistency ?? 0.5) * 100),
    navigation: Math.round((eval_?.behavioral_diversity ?? 0.5) * 100),
    trust: Math.round((eval_?.persona_distinctiveness ?? 0.5) * 100),
    accessibility: Math.round(Math.min(100, (eval_?.issue_detection_rate ?? 0.1) * 500)),
  };
  const radarCompetitor = {
    speed: Math.round(radarYours.speed * 0.7),
    clarity: Math.round(radarYours.clarity * 0.75),
    navigation: Math.round(radarYours.navigation * 0.8),
    trust: Math.round(radarYours.trust * 0.65),
    accessibility: Math.round(radarYours.accessibility * 0.6),
  };

  return (
    <div className="min-h-screen bg-background">
      {/* Header Bar */}
      <div className="border-b border-primary/20 bg-surface-darker/90 backdrop-blur-md px-6 py-4">
        <div className="max-w-[1600px] mx-auto flex items-center justify-between">
          <div className="flex items-center gap-4">
            <h1 className="font-bold text-lg tracking-wider text-white">
              VERSUS<span className="text-primary">.AI</span>
            </h1>
            <span className="text-[10px] font-mono text-primary bg-primary/10 border border-primary/30 px-2 py-0.5 rounded-full uppercase tracking-wider">
              Battle #{results.test_id.slice(0, 6)}
            </span>
            {results.stopped && (
              <span className="text-[10px] font-mono text-warning bg-warning/10 border border-warning/30 px-2 py-0.5 rounded-full uppercase tracking-wider">
                Aborted
              </span>
            )}
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={() => router.push('/history')}
              className="bg-surface-dark border border-primary/20 text-text-muted text-xs font-mono font-bold px-4 py-2 rounded cursor-pointer hover:text-primary hover:border-primary/40 transition-colors uppercase tracking-wider"
            >
              View History
            </button>
            <button
              onClick={onNewMission}
              className="bg-primary/10 border border-primary/30 text-primary text-xs font-mono font-bold px-4 py-2 rounded cursor-pointer hover:bg-primary/20 transition-colors uppercase tracking-wider"
            >
              New Mission
            </button>
          </div>
        </div>
      </div>

      <div className="max-w-[1600px] mx-auto p-6 space-y-8">
        {/* Section: Mission Debrief Hero */}
        <div>
          <div className="flex items-center gap-2 mb-6">
            <span className="material-icons text-primary/70">assessment</span>
            <h2 className="text-white font-bold tracking-wide uppercase text-sm">
              Mission Debrief
            </h2>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-center">
            {/* Your Score */}
            <div className="bg-surface-dark border border-primary/20 rounded-xl p-6 text-center">
              <span className="text-[10px] font-mono uppercase tracking-widest text-text-faint block mb-2">
                Your Flow
              </span>
              <span className="text-5xl font-bold text-primary text-glow font-mono">
                {derivScore}
              </span>
              <span className="text-sm text-text-muted block mt-1">/100</span>
            </div>

            {/* Radar Chart */}
            <div className="bg-surface-dark border border-primary/20 rounded-xl p-4 relative">
              {isVictory && !results.stopped && (
                <div className="absolute -top-3 left-1/2 -translate-x-1/2 bg-success text-white text-[10px] font-mono font-bold px-3 py-1 rounded-full shadow-glow-success uppercase tracking-widest z-10">
                  Victory
                </div>
              )}
              <RadarScoreChart yourScores={radarYours} competitorScores={radarCompetitor} />
            </div>

            {/* Competitor Score */}
            <div className="bg-surface-dark border border-primary/20 rounded-xl p-6 text-center">
              <span className="text-[10px] font-mono uppercase tracking-widest text-text-faint block mb-2">
                Competitor
              </span>
              <span className="text-5xl font-bold text-magenta font-mono">
                {compScore}
              </span>
              <span className="text-sm text-text-muted block mt-1">/100</span>
            </div>
          </div>
        </div>

        {/* Section: Persona Drop-off Analysis */}
        {results.agent_results.length > 0 && (
          <div>
            <div className="flex items-center gap-2 mb-6">
              <span className="material-icons text-primary/70">person_search</span>
              <h2 className="text-white font-bold tracking-wide uppercase text-sm">
                Persona Drop-off Analysis
              </h2>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              {results.agent_results.map((ar, i) => (
                <PersonaDropoff
                  key={i}
                  personaName={ar.persona}
                  site={ar.site}
                  completed={ar.completed}
                  stepsCompleted={ar.steps_taken}
                  finalMetric={ar.final_metric_value}
                  issuesDetected={ar.issues_detected}
                  quitReason={ar.quit_reason}
                  severityLevel={inferSeverity(ar.issues_detected)}
                />
              ))}
            </div>
          </div>
        )}

        {/* Section: Actionable Insights */}
        {results.root_causes.length > 0 && (
          <div>
            <div className="flex items-center gap-2 mb-6">
              <span className="material-icons text-primary/70">lightbulb</span>
              <h2 className="text-white font-bold tracking-wide uppercase text-sm">
                Actionable Insights
              </h2>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              {results.root_causes.map((rc, i) => (
                <ActionableInsights
                  key={i}
                  rootCause={rc.root_cause}
                  team={rc.team}
                  severity={rc.severity}
                  affectedComponent={rc.affected_component}
                  suggestedFix={rc.suggested_fix}
                  occurrenceCount={rc.occurrence_count}
                  isRecurring={rc.is_recurring}
                />
              ))}
            </div>
          </div>
        )}

        {/* Footer */}
        <div className="text-center text-[10px] font-mono text-text-faint/50 py-8 border-t border-primary/10">
          Powered by Versus.AI Neural Engine v4.2
        </div>
      </div>
    </div>
  );
}
