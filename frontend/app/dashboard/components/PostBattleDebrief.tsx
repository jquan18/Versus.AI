'use client';

import React, { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import type { TestComplete, Severity, FixProposal, EvaluationMetrics, TestTargetResult, Project, RootCause } from '../../lib/types';
import { API_BASE_URL } from '../../lib/constants';
import RadarScoreChart from './RadarScoreChart';
import PersonaDropoff from './PersonaDropoff';
import ActionableInsights from './ActionableInsights';

interface PostBattleDebriefProps {
  readonly results: TestComplete;
  readonly onNewMission: () => void;
  /** If provided, this was a CI build with a connected repo — enables "Generate Fix" flow */
  readonly project?: Project | null;
  /** Called when user wants to review & apply generated fixes (transitions to CIFixReview) */
  readonly onGenerateFixReview?: (proposals: FixProposal[]) => void;
  /** External generating state (when generation is triggered from parent) */
  readonly fixGenerating?: boolean;
}

function inferSeverity(issues: string[]): Severity {
  if (issues.length >= 3) return 'P0';
  if (issues.length >= 1) return 'P1';
  return 'P2';
}

export default function PostBattleDebrief({ results, onNewMission, project, onGenerateFixReview, fixGenerating }: Readonly<PostBattleDebriefProps>) {
  const router = useRouter();
  const targetResults = Object.values(results.target_results || {}) as TestTargetResult[];
  const sortedTargets = [...targetResults].sort((a, b) => {
    if (a.is_control && !b.is_control) return -1;
    if (!a.is_control && b.is_control) return 1;
    return 0;
  });
  const clampPercent = (value: number) => Math.max(0, Math.min(100, value));
  const toProductionUxScore = (rawScore: number) => Math.round(70 + (clampPercent(rawScore) * 30 / 100));
  const scoreForTarget = (tr: TestTargetResult) => {
    const rawScore = tr.composite_score != null
      ? tr.composite_score
      : (tr.completion_rate ?? 0) * 100;

    // Keep scores that are already calibrated in the UX readiness band.
    if (rawScore >= 70 && rawScore <= 100) return Math.round(rawScore);
    return toProductionUxScore(rawScore);
  };
  const controlTarget = sortedTargets.find((t) => t.is_control) || sortedTargets[0];
  const scoreDeltaVsControl = (tr: TestTargetResult) => {
    if (!controlTarget || tr.target_id === controlTarget.target_id) return null;
    return scoreForTarget(tr) - scoreForTarget(controlTarget);
  };
  const bestTarget = sortedTargets.length > 0
    ? sortedTargets.reduce((best, cur) => (
        scoreForTarget(cur) > scoreForTarget(best) ? cur : best
      ), sortedTargets[0])
    : undefined;
  const isVictory = controlTarget && bestTarget ? controlTarget.target_id === bestTarget.target_id : false;

  // Group root causes by target
  const knownTargetIds = new Set(sortedTargets.map((t) => t.target_id));
  const targetRootCauses: Record<string, RootCause[]> = {};
  const commonRootCauses: RootCause[] = [];
  for (const rc of results.root_causes) {
    const ids = rc.target_ids ?? [];
    if (ids.length === 1 && knownTargetIds.has(ids[0])) {
      const tid = ids[0];
      if (!targetRootCauses[tid]) targetRootCauses[tid] = [];
      targetRootCauses[tid].push(rc);
    } else {
      commonRootCauses.push(rc);
    }
  }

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

  const isCIBuild = !!project?.github_repo;

  async function handleGenerateAllFixes() {
    setAllFixesStatus('generating');
    try {
      const res = await fetch(`${API_BASE_URL}/api/fixes/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ test_id: results.test_id }),
      });
      const data = await res.json();
      const proposals: FixProposal[] = data.proposals || [];
      setFixProposals(proposals);
      setAllFixesStatus('done');

      // For CI builds, automatically transition to fix review if we have proposals
      if (isCIBuild && onGenerateFixReview && proposals.length > 0) {
        onGenerateFixReview(proposals);
      }
    } catch {
      setAllFixesStatus('idle');
    }
  }

  function handleViewFixReview() {
    if (onGenerateFixReview && fixProposals.length > 0) {
      onGenerateFixReview(fixProposals);
    }
  }

  function findProposalForInsight(rootCause: string, component: string): FixProposal | null {
    return fixProposals.find(
      (p) => p.affected_component === component || p.issue_text === rootCause,
    ) ?? null;
  }

  const buildRadarScores = (metrics?: EvaluationMetrics | null) => ({
    speed: Math.round((metrics?.completion_rate ?? results.evaluation?.completion_rate ?? 0.5) * 100),
    clarity: Math.round((metrics?.metric_consistency ?? results.evaluation?.metric_consistency ?? 0.5) * 100),
    navigation: Math.round((metrics?.behavioral_diversity ?? results.evaluation?.behavioral_diversity ?? 0.5) * 100),
    trust: Math.round((metrics?.persona_distinctiveness ?? results.evaluation?.persona_distinctiveness ?? 0.5) * 100),
    accessibility: Math.round(Math.min(100, (metrics?.issue_detection_rate ?? results.evaluation?.issue_detection_rate ?? 0.1) * 500)),
  });

  const radarSeries = sortedTargets.map((tr) => ({
    label: tr.target_name || tr.url || tr.target_id,
    scores: buildRadarScores(tr.evaluation as EvaluationMetrics | null),
  }));

  // If results are essentially empty (investigation pipeline still running), show loading
  const resultsEmpty = sortedTargets.length === 0 && results.agent_results.length === 0 && results.root_causes.length === 0;

  if (resultsEmpty) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center space-y-6 max-w-md">
          <div className="relative mx-auto w-20 h-20">
            <div className="absolute inset-0 rounded-full border-4 border-primary/20" />
            <div className="absolute inset-0 rounded-full border-4 border-transparent border-t-primary animate-spin" />
            <div className="absolute inset-0 flex items-center justify-center">
              <span className="material-icons text-primary text-2xl">psychology</span>
            </div>
          </div>
          <div>
            <h2 className="text-white font-bold text-lg tracking-wide mb-2">Analyzing Results</h2>
            <p className="text-text-muted text-sm">
              {isCIBuild
                ? 'The investigation pipeline is analyzing your codebase and generating detailed fix proposals. This may take a few minutes…'
                : 'Processing test results and analyzing root causes…'}
            </p>
          </div>
          <div className="flex items-center justify-center gap-6 text-xs text-text-faint font-mono">
            <span className="flex items-center gap-1.5">
              <span className="material-icons text-xs text-success">check_circle</span>
              Agents Complete
            </span>
            <span className="flex items-center gap-1.5">
              <span className="material-icons text-xs text-primary animate-pulse">auto_fix_high</span>
              Investigating Issues
            </span>
          </div>
          <button
            onClick={onNewMission}
            className="text-xs text-text-faint hover:text-text-muted transition underline"
          >
            Skip and start new mission
          </button>
        </div>
      </div>
    );
  }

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
            {/* Generate Fix — only for CI builds with a connected repo */}
            {isCIBuild && results.root_causes.length > 0 && (
              <>
                {allFixesStatus === 'idle' && !fixGenerating && (
                  <button
                    onClick={handleGenerateAllFixes}
                    className="bg-success/10 border border-success/30 text-success text-xs font-mono font-bold px-4 py-2 rounded cursor-pointer hover:bg-success/20 transition-colors uppercase tracking-wider flex items-center gap-2"
                  >
                    <span className="material-icons text-sm">auto_fix_high</span>
                    Generate Fix
                  </button>
                )}
                {(allFixesStatus === 'generating' || fixGenerating) && (
                  <span className="text-xs font-mono text-primary/60 flex items-center gap-2 px-4 py-2">
                    <span className="material-icons text-sm animate-spin">autorenew</span>
                    Generating…
                  </span>
                )}
                {allFixesStatus === 'done' && fixProposals.length > 0 && (
                  <button
                    onClick={handleViewFixReview}
                    className="bg-success/10 border border-success/30 text-success text-xs font-mono font-bold px-4 py-2 rounded cursor-pointer hover:bg-success/20 transition-colors uppercase tracking-wider flex items-center gap-2"
                  >
                    <span className="material-icons text-sm">compare</span>
                    Review Fixes ({fixProposals.length})
                  </button>
                )}
              </>
            )}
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
            <div className="lg:col-span-2 grid grid-cols-1 md:grid-cols-2 gap-4">
              {sortedTargets.map((tr) => {
                const delta = scoreDeltaVsControl(tr);
                return (
                  <div key={tr.target_id} className="bg-surface-dark border border-primary/20 rounded-xl p-6 text-center">
                    <span className="text-[10px] font-mono uppercase tracking-widest text-text-faint block mb-2">
                      {tr.target_name || tr.url || tr.target_id}
                    </span>
                    <span className={`text-4xl font-bold font-mono ${tr.is_control ? 'text-primary' : 'text-magenta'}`}>
                      {scoreForTarget(tr)}
                    </span>
                    <span className="text-sm text-text-muted block mt-1">/100</span>
                    <span className="text-[10px] font-mono uppercase tracking-widest text-text-faint block mt-1">
                      UX Readiness
                    </span>
                    {delta != null && (
                      <div className="text-[10px] font-mono uppercase tracking-widest mt-2 text-text-faint">
                        Δ vs Control: {delta >= 0 ? '+' : ''}{delta}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            <div className="bg-surface-dark border border-primary/20 rounded-xl p-4 relative">
              {isVictory && !results.stopped && (
                <div className="absolute -top-3 left-1/2 -translate-x-1/2 bg-success text-white text-[10px] font-mono font-bold px-3 py-1 rounded-full shadow-glow-success uppercase tracking-widest z-10">
                  Control Leading
                </div>
              )}
              <RadarScoreChart series={radarSeries} />
            </div>
          </div>
        </div>

        {/* Section: Executive Debrief */}
        {results.summary && (
          <div>
            <div className="flex items-center gap-2 mb-6">
              <span className="material-icons text-primary/70">psychology</span>
              <h2 className="text-white font-bold tracking-wide uppercase text-sm">
                Executive Debrief
              </h2>
              <span className="text-[10px] font-mono text-primary/50 bg-primary/5 border border-primary/20 px-2 py-0.5 rounded-full uppercase tracking-wider ml-auto">
                AI-Generated
              </span>
            </div>
            <div className="bg-surface-dark border border-primary/30 rounded-xl p-6 relative overflow-hidden">
              <div className="absolute left-0 top-0 bottom-0 w-1 bg-gradient-to-b from-primary via-primary/60 to-magenta rounded-l-xl" />
              <div className="pl-4">
                {results.summary.split('\n\n').map((paragraph, i) => (
                  <p key={i} className="text-sm text-text-secondary leading-relaxed mb-4 last:mb-0">
                    {paragraph}
                  </p>
                ))}
              </div>
            </div>
          </div>
        )}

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
        {(results.root_causes.length > 0 || sortedTargets.length > 0) && (
          <div>
            <div className="flex items-center justify-between mb-6">
              <div className="flex items-center gap-2">
                <span className="material-icons text-primary/70">lightbulb</span>
                <h2 className="text-white font-bold tracking-wide uppercase text-sm">
                  Actionable Insights
                </h2>
              </div>
              <div className="flex items-center gap-2">
                {allFixesStatus === 'idle' && !fixGenerating && results.root_causes.length > 0 && (
                  <button
                    onClick={handleGenerateAllFixes}
                    className="bg-primary/10 border border-primary/30 text-primary text-[10px] font-mono font-bold px-4 py-1.5 rounded cursor-pointer hover:bg-primary/20 transition-colors uppercase tracking-wider flex items-center gap-2"
                  >
                    <span className="material-icons text-sm">auto_fix_high</span>{' '}
                    {isCIBuild ? 'Generate Fix' : 'Generate All Fixes'}
                  </button>
                )}
                {(allFixesStatus === 'generating' || fixGenerating) && (
                  <span className="text-[10px] font-mono text-primary/60 flex items-center gap-2">
                    <span className="material-icons text-sm animate-spin">autorenew</span>{' '}
                    Generating fixes for all issues...
                  </span>
                )}
                {allFixesStatus === 'done' && fixProposals.length > 0 && (
                  <>
                    <span className="text-[10px] font-mono text-success flex items-center gap-2">
                      <span className="material-icons text-sm">check_circle</span>
                      {fixProposals.length} fix{fixProposals.length > 1 ? 'es' : ''} ready
                    </span>
                    {isCIBuild && onGenerateFixReview && (
                      <button
                        onClick={handleViewFixReview}
                        className="bg-success/10 border border-success/30 text-success text-[10px] font-mono font-bold px-3 py-1 rounded cursor-pointer hover:bg-success/20 transition-colors uppercase tracking-wider flex items-center gap-1.5 ml-2"
                      >
                        <span className="material-icons text-xs">compare</span>
                        Review & Apply
                      </button>
                    )}
                  </>
                )}
              </div>
            </div>

            {/* Per-target insight groups */}
            <div className="space-y-6">
              {sortedTargets.map((tr) => {
                const issues = targetRootCauses[tr.target_id] ?? [];
                return (
                  <div key={tr.target_id}>
                    <div className="flex items-center gap-2 mb-3">
                      <span className={`material-icons text-sm ${tr.is_control ? 'text-primary' : 'text-magenta'}`}>
                        {tr.is_control ? 'shield' : 'compare_arrows'}
                      </span>
                      <h3 className="text-white font-bold text-xs tracking-wide uppercase">
                        {tr.target_name || tr.url || tr.target_id}
                      </h3>
                      {tr.is_control && (
                        <span className="text-[9px] font-mono bg-primary/10 border border-primary/30 text-primary px-1.5 py-0.5 rounded-full uppercase tracking-widest">
                          Control
                        </span>
                      )}
                      <span className="text-[10px] font-mono text-text-faint">
                        {issues.length} issue{issues.length !== 1 ? 's' : ''}
                      </span>
                    </div>
                    {issues.length > 0 ? (
                      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
                        {issues.map((rc, i) => (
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
                    ) : (
                      <div className="bg-surface-dark border border-success/20 rounded-xl p-6 text-center">
                        <span className="material-icons text-success text-2xl mb-2">verified</span>
                        <p className="text-success text-xs font-mono font-bold uppercase tracking-wider">
                          No Issues Detected
                        </p>
                        <p className="text-text-faint text-[10px] font-mono mt-1">
                          All personas completed successfully on this target
                        </p>
                      </div>
                    )}
                  </div>
                );
              })}

              {/* Common / cross-target issues */}
              {commonRootCauses.length > 0 && (
                <div>
                  <div className="flex items-center gap-2 mb-3">
                    <span className="material-icons text-sm text-warning">public</span>
                    <h3 className="text-white font-bold text-xs tracking-wide uppercase">
                      Common Issues
                    </h3>
                    <span className="text-[10px] font-mono text-text-faint">
                      {commonRootCauses.length} issue{commonRootCauses.length !== 1 ? 's' : ''}
                    </span>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
                    {commonRootCauses.map((rc, i) => (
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
