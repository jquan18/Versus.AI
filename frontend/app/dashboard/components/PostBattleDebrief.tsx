'use client';

import React, { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import type { TestComplete, Severity, FixProposal } from '../../lib/types';
import { API_BASE_URL } from '../../lib/constants';
import RadarScoreChart from './RadarScoreChart';
import PersonaDropoff from './PersonaDropoff';
import ActionableInsights from './ActionableInsights';

interface PostBattleDebriefProps {
  readonly results: TestComplete;
  readonly onNewMission: () => void;
}

function inferSeverity(issues: string[]): Severity {
  if (issues.length >= 3) return 'P0';
  if (issues.length >= 1) return 'P1';
  return 'P2';
}

export default function PostBattleDebrief({ results, onNewMission }: Readonly<PostBattleDebriefProps>) {
  const router = useRouter();
  const derivScore = results.deriv_composite_score != null
    ? Math.round(results.deriv_composite_score)
    : Math.round(results.deriv_completion_rate * 100);
  const compScore = results.competitor_composite_score != null
    ? Math.round(results.competitor_composite_score)
    : Math.round(results.competitor_completion_rate * 100);
  const isVictory = derivScore >= compScore;

  // Fix proposals state — try to load existing proposals on mount
  const [fixProposals, setFixProposals] = useState<FixProposal[]>([]);
  const [allFixesStatus, setAllFixesStatus] = useState<'idle' | 'generating' | 'done'>('idle');

  useEffect(() => {
    // Check if fixes were already auto-generated
    fetch(`${API_BASE_URL}/api/fixes/${results.test_id}`)
      .then((r) => r.json())
      .then((data) => {
        if (data.proposals && data.proposals.length > 0) {
          setFixProposals(data.proposals);
          setAllFixesStatus('done');
        }
      })
      .catch(() => {});
  }, [results.test_id]);

  async function handleGenerateAllFixes() {
    setAllFixesStatus('generating');
    try {
      const res = await fetch(`${API_BASE_URL}/api/fixes/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ test_id: results.test_id }),
      });
      const data = await res.json();
      if (data.proposals) {
        setFixProposals(data.proposals);
      }
      setAllFixesStatus('done');
    } catch {
      setAllFixesStatus('idle');
    }
  }

  function findProposalForInsight(rootCause: string, component: string): FixProposal | null {
    return fixProposals.find(
      (p) => p.affected_component === component || p.issue_text === rootCause,
    ) ?? null;
  }

  // Compute radar scores from per-site evaluation, falling back to combined eval
  const derivEval = results.deriv_evaluation;
  const compEval = results.competitor_evaluation;
  const fallbackEval = results.evaluation;

  const radarYours = {
    speed: Math.round((derivEval?.completion_rate ?? fallbackEval?.completion_rate ?? 0.5) * 100),
    clarity: Math.round((derivEval?.metric_consistency ?? fallbackEval?.metric_consistency ?? 0.5) * 100),
    navigation: Math.round((derivEval?.behavioral_diversity ?? fallbackEval?.behavioral_diversity ?? 0.5) * 100),
    trust: Math.round((derivEval?.persona_distinctiveness ?? fallbackEval?.persona_distinctiveness ?? 0.5) * 100),
    accessibility: Math.round(Math.min(100, (derivEval?.issue_detection_rate ?? fallbackEval?.issue_detection_rate ?? 0.1) * 500)),
  };
  const radarCompetitor = compEval
    ? {
        speed: Math.round(compEval.completion_rate * 100),
        clarity: Math.round(compEval.metric_consistency * 100),
        navigation: Math.round(compEval.behavioral_diversity * 100),
        trust: Math.round(compEval.persona_distinctiveness * 100),
        accessibility: Math.round(Math.min(100, compEval.issue_detection_rate * 500)),
      }
    : {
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
            <div className="flex items-center justify-between mb-6">
              <div className="flex items-center gap-2">
                <span className="material-icons text-primary/70">lightbulb</span>
                <h2 className="text-white font-bold tracking-wide uppercase text-sm">
                  Actionable Insights
                </h2>
              </div>
              {allFixesStatus === 'idle' && (
                <button
                  onClick={handleGenerateAllFixes}
                  className="bg-primary/10 border border-primary/30 text-primary text-[10px] font-mono font-bold px-4 py-1.5 rounded cursor-pointer hover:bg-primary/20 transition-colors uppercase tracking-wider flex items-center gap-2"
                >
                    <span className="material-icons text-sm">auto_fix_high</span>{' '}
                  Generate All Fixes
                </button>
              )}
              {allFixesStatus === 'generating' && (
                <span className="text-[10px] font-mono text-primary/60 flex items-center gap-2">
                  <span className="material-icons text-sm animate-spin">autorenew</span>{' '}
                  Generating fixes for all issues...
                </span>
              )}
              {allFixesStatus === 'done' && fixProposals.length > 0 && (
                <span className="text-[10px] font-mono text-success flex items-center gap-2">
                  <span className="material-icons text-sm">check_circle</span>
                  {fixProposals.length} fix{fixProposals.length > 1 ? 'es' : ''} ready
                </span>
              )}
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
                  testId={results.test_id}
                  fixProposal={findProposalForInsight(rc.root_cause, rc.affected_component)}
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
