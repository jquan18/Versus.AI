'use client';

import React, { useState, useEffect } from 'react';
import type { TestComplete, AgentUpdate, Persona, RootCause, TestCompleteAgentResult } from '@/app/lib/types';
import PersonaIcon from './PersonaIcon';

// ============================================
// Color configs
// ============================================

const SEVERITY: Record<string, { bg: string; text: string; label: string; pulse?: boolean }> = {
  P0: { bg: 'bg-red-500/15', text: 'text-red-400', label: 'CRITICAL', pulse: true },
  P1: { bg: 'bg-orange-500/15', text: 'text-orange-400', label: 'HIGH' },
  P2: { bg: 'bg-yellow-500/15', text: 'text-yellow-400', label: 'MEDIUM' },
};

const TEAM: Record<string, string> = {
  Frontend: 'text-blue-400',
  Backend: 'text-purple-400',
  UX: 'text-emerald-400',
  Infrastructure: 'text-slate-400',
  Mobile: 'text-cyan-400',
};

// ============================================
// Props
// ============================================

interface ResultsScorecardProps {
  testResults: TestComplete;
  agentUpdates: Record<string, AgentUpdate>;
  derivUrl: string;
  competitorUrl: string;
  personas: Persona[];
  onDismiss: () => void;
}

// ============================================
// Helpers
// ============================================

function normalizeUrl(url: string): string {
  return url.replace(/\/+$/, '');
}

function metricColor(value: number): string {
  if (value <= 3) return 'bg-emerald-500';
  if (value <= 6) return 'bg-yellow-500';
  return 'bg-red-500';
}

function metricTextColor(value: number): string {
  if (value <= 3) return 'text-emerald-400';
  if (value <= 6) return 'text-yellow-400';
  return 'text-red-400';
}

function extractDomain(url: string): string {
  try {
    return new URL(url).hostname.replace('www.', '');
  } catch {
    return url;
  }
}

// ============================================
// Component
// ============================================

export default function ResultsScorecard({
  testResults,
  agentUpdates,
  derivUrl,
  competitorUrl,
  personas,
  onDismiss,
}: Readonly<ResultsScorecardProps>) {
  const [animatedDeriv, setAnimatedDeriv] = useState(0);
  const [animatedCompetitor, setAnimatedCompetitor] = useState(0);
  const [expandedCards, setExpandedCards] = useState<Set<number>>(new Set());

  // Animate completion rate bars on mount
  useEffect(() => {
    const timer = setTimeout(() => {
      setAnimatedDeriv(testResults.deriv_completion_rate * 100);
      setAnimatedCompetitor(testResults.competitor_completion_rate * 100);
    }, 100);
    return () => clearTimeout(timer);
  }, [testResults.deriv_completion_rate, testResults.competitor_completion_rate]);

  // Group agent results by persona name
  const personaGroups: Record<string, { deriv?: TestCompleteAgentResult; competitor?: TestCompleteAgentResult }> = {};
  const normalizedDeriv = normalizeUrl(derivUrl);

  for (const result of testResults.agent_results || []) {
    const name = result.persona;
    if (!personaGroups[name]) personaGroups[name] = {};
    const normalizedSite = normalizeUrl(result.site);
    if (normalizedSite === normalizedDeriv || result.site.includes(extractDomain(derivUrl))) {
      personaGroups[name].deriv = result;
    } else {
      personaGroups[name].competitor = result;
    }
  }

  // Find persona object by name
  const findPersona = (name: string): Persona | undefined =>
    personas.find((p) => p.name === name);

  // Sort root causes by severity
  const sortedRootCauses = [...(testResults.root_causes || [])].sort((a, b) => {
    const order: Record<string, number> = { P0: 0, P1: 1, P2: 2 };
    return (order[a.severity] ?? 3) - (order[b.severity] ?? 3);
  });

  const toggleExpand = (index: number) => {
    setExpandedCards((prev) => {
      const next = new Set(prev);
      if (next.has(index)) next.delete(index);
      else next.add(index);
      return next;
    });
  };

  // Determine winner
  const derivRate = testResults.deriv_completion_rate;
  const compRate = testResults.competitor_completion_rate;
  const derivWins = derivRate > compRate;
  const tied = derivRate === compRate;
  const diff = Math.abs(derivRate - compRate) * 100;

  const derivDomain = extractDomain(derivUrl);
  const competitorDomain = extractDomain(competitorUrl);

  return (
    <div className="h-full overflow-y-auto space-y-6 pb-6 animate-fade-in">
      {/* ── Section 1: Head-to-Head Completion Rate ── */}
      <div className="card p-6">
        <div className="flex items-center justify-between mb-5">
          <h2 className="text-lg font-bold text-text-primary">Head-to-Head Results</h2>
          <button
            onClick={onDismiss}
            className="text-[11px] font-medium text-text-faint hover:text-text-muted transition-colors"
          >
            View Live Agents
          </button>
        </div>

        <div className="space-y-4">
          {/* Deriv bar */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <span className={`text-sm font-semibold ${derivWins && !tied ? 'text-teal-400' : 'text-text-secondary'}`}>
                {derivDomain}
              </span>
              <span className={`text-2xl font-black tabular-nums ${derivWins && !tied ? 'text-teal-400' : 'text-text-secondary'}`}>
                {Math.round(animatedDeriv)}%
              </span>
            </div>
            <div className="relative w-full h-4 bg-surface-active rounded-full overflow-hidden">
              <div
                className={`h-full rounded-full transition-all duration-1000 ease-out ${
                  derivWins && !tied ? 'bg-gradient-to-r from-teal-600 to-teal-400 shadow-lg shadow-teal-500/20' : 'bg-teal-600/60'
                }`}
                style={{ width: `${animatedDeriv}%` }}
              />
            </div>
          </div>

          {/* Competitor bar */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <span className={`text-sm font-semibold ${!derivWins && !tied ? 'text-purple-400' : 'text-text-secondary'}`}>
                {competitorDomain}
              </span>
              <span className={`text-2xl font-black tabular-nums ${!derivWins && !tied ? 'text-purple-400' : 'text-text-secondary'}`}>
                {Math.round(animatedCompetitor)}%
              </span>
            </div>
            <div className="relative w-full h-4 bg-surface-active rounded-full overflow-hidden">
              <div
                className={`h-full rounded-full transition-all duration-1000 ease-out ${
                  !derivWins && !tied ? 'bg-gradient-to-r from-purple-600 to-purple-400 shadow-lg shadow-purple-500/20' : 'bg-purple-600/60'
                }`}
                style={{ width: `${animatedCompetitor}%` }}
              />
            </div>
          </div>

          {/* Difference callout */}
          {!tied && diff > 0 && (
            <div className={`text-center text-sm font-medium mt-3 px-3 py-1.5 rounded-lg ${
              derivWins
                ? 'text-teal-400 bg-teal-500/10'
                : 'text-purple-400 bg-purple-500/10'
            }`}>
              {derivWins ? derivDomain : competitorDomain} outperformed by {Math.round(diff)}%
            </div>
          )}
          {tied && (
            <div className="text-center text-sm font-medium mt-3 px-3 py-1.5 rounded-lg text-text-muted bg-surface-active/60">
              Both sites performed equally
            </div>
          )}
        </div>
      </div>

      {/* ── Section 2: Per-Persona Breakdown ── */}
      {Object.keys(personaGroups).length > 0 && (
        <div className="card p-6">
          <h2 className="text-lg font-bold text-text-primary mb-4">Per-Persona Breakdown</h2>

          <div className="space-y-3">
            {/* Column headers */}
            <div className="grid grid-cols-[1fr_1fr_1fr] gap-3 px-2">
              <div />
              <div className="text-center text-[11px] font-bold text-teal-400 uppercase tracking-wider">{derivDomain}</div>
              <div className="text-center text-[11px] font-bold text-purple-400 uppercase tracking-wider">{competitorDomain}</div>
            </div>

            {Object.entries(personaGroups).map(([name, group]) => {
              const persona = findPersona(name);
              return (
                <div key={name} className="grid grid-cols-[1fr_1fr_1fr] gap-3 items-center bg-surface-active/30 rounded-xl p-3">
                  {/* Persona info */}
                  <div className="flex items-center gap-2.5">
                    {persona && <PersonaIcon icon={persona.icon} className="w-7 h-7" alt={name} />}
                    <div>
                      <div className="text-sm font-semibold text-text-primary">{name}</div>
                      {persona && (
                        <div className="text-[10px] text-text-faint capitalize">{persona.metric_name}</div>
                      )}
                    </div>
                  </div>

                  {/* Deriv result */}
                  <AgentResultCell result={group.deriv} />

                  {/* Competitor result */}
                  <AgentResultCell result={group.competitor} />
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* ── Section 3: Root Cause Cards ── */}
      {sortedRootCauses.length > 0 && (
        <div className="card p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-bold text-text-primary">Root Cause Analysis</h2>
            <span className="text-[11px] text-text-faint bg-surface-active px-2 py-0.5 rounded">
              {sortedRootCauses.length} issue{sortedRootCauses.length !== 1 ? 's' : ''} found
            </span>
          </div>

          <div className="space-y-3">
            {sortedRootCauses.map((rc, i) => (
              <RootCauseCard
                key={i}
                rootCause={rc}
                expanded={expandedCards.has(i)}
                onToggle={() => toggleExpand(i)}
              />
            ))}
          </div>
        </div>
      )}

      {/* No issues found */}
      {sortedRootCauses.length === 0 && (
        <div className="card p-6 text-center">
          <div className="text-3xl mb-2">&#10003;</div>
          <p className="text-sm text-text-muted">No UX issues detected during this test run.</p>
        </div>
      )}
    </div>
  );
}

// ============================================
// Sub-components
// ============================================

function AgentResultCell({ result }: { result?: TestCompleteAgentResult }) {
  if (!result) {
    return (
      <div className="text-center text-[11px] text-text-faint">
        N/A
      </div>
    );
  }

  return (
    <div className="text-center space-y-1.5">
      {/* Completion badge */}
      <div className="flex items-center justify-center gap-1.5">
        <span className={`inline-flex items-center justify-center w-5 h-5 rounded-full text-[10px] font-bold ${
          result.completed
            ? 'bg-emerald-500/20 text-emerald-400'
            : 'bg-red-500/20 text-red-400'
        }`}>
          {result.completed ? '\u2713' : '\u2717'}
        </span>
        <span className="text-[11px] font-medium text-text-secondary">
          {result.steps_taken} steps
        </span>
      </div>

      {/* Metric bar */}
      <div className="flex items-center justify-center gap-1.5">
        <div className="w-16 h-1.5 bg-surface-active rounded-full overflow-hidden">
          <div
            className={`h-full rounded-full transition-all duration-500 ${metricColor(result.final_metric_value)}`}
            style={{ width: `${result.final_metric_value * 10}%` }}
          />
        </div>
        <span className={`text-[10px] font-bold tabular-nums ${metricTextColor(result.final_metric_value)}`}>
          {result.final_metric_value}/10
        </span>
      </div>

      {/* Issue count */}
      {result.issues_detected.length > 0 && (
        <div className="text-[10px] text-red-400/80">
          {result.issues_detected.length} issue{result.issues_detected.length !== 1 ? 's' : ''}
        </div>
      )}

      {/* Quit reason */}
      {result.quit_reason && (
        <div className="text-[10px] text-text-faint truncate max-w-[140px] mx-auto" title={result.quit_reason}>
          {result.quit_reason}
        </div>
      )}
    </div>
  );
}

function RootCauseCard({
  rootCause,
  expanded,
  onToggle,
}: {
  rootCause: RootCause;
  expanded: boolean;
  onToggle: () => void;
}) {
  const sev = SEVERITY[rootCause.severity] || SEVERITY.P2;
  const teamColor = TEAM[rootCause.team] || 'text-text-muted';

  return (
    <div
      className={`rounded-xl border border-border/30 overflow-hidden transition-all duration-200 ${sev.bg}`}
    >
      {/* Header — always visible */}
      <button
        onClick={onToggle}
        className="w-full flex items-start gap-3 p-4 text-left hover:bg-white/[0.02] transition-colors"
      >
        {/* Severity badge */}
        <span className={`shrink-0 inline-flex items-center px-2 py-0.5 rounded text-[10px] font-black tracking-wider ${sev.bg} ${sev.text} border border-current/20 ${
          sev.pulse ? 'animate-pulse' : ''
        }`}>
          {sev.label}
        </span>

        {/* Content */}
        <div className="flex-1 min-w-0">
          <p className="text-sm font-semibold text-text-primary leading-tight">
            {rootCause.root_cause}
          </p>
          <div className="flex items-center gap-2 mt-1.5">
            <span className={`text-[10px] font-bold ${teamColor}`}>
              {rootCause.team}
            </span>
            {rootCause.affected_component && (
              <>
                <span className="text-text-faint text-[10px]">&middot;</span>
                <span className="text-[10px] text-text-faint">
                  {rootCause.affected_component}
                </span>
              </>
            )}
            {rootCause.is_recurring && (
              <>
                <span className="text-text-faint text-[10px]">&middot;</span>
                <span className="text-[10px] font-bold text-orange-400">
                  Recurring ({rootCause.occurrence_count}x)
                </span>
              </>
            )}
          </div>
        </div>

        {/* Expand icon */}
        <svg
          className={`w-4 h-4 text-text-faint shrink-0 transition-transform duration-200 ${expanded ? 'rotate-180' : ''}`}
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
          strokeWidth={2}
        >
          <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {/* Expanded details */}
      {expanded && (
        <div className="px-4 pb-4 space-y-3 border-t border-border/20 pt-3">
          {/* Suggested fix */}
          <div>
            <span className="text-[10px] font-bold text-text-faint uppercase tracking-wider">Suggested Fix</span>
            <p className="text-sm text-text-secondary mt-0.5">{rootCause.suggested_fix}</p>
          </div>

          {/* Reproduction steps */}
          {rootCause.reproduction_steps?.length > 0 && (
            <div>
              <span className="text-[10px] font-bold text-text-faint uppercase tracking-wider">Reproduction Steps</span>
              <ol className="mt-1 space-y-1">
                {rootCause.reproduction_steps.map((step, i) => (
                  <li key={i} className="text-[12px] text-text-muted flex gap-2">
                    <span className="text-text-faint shrink-0">{i + 1}.</span>
                    <span>{step}</span>
                  </li>
                ))}
              </ol>
            </div>
          )}

          {/* Historical context */}
          {rootCause.historical_context && (
            <div>
              <span className="text-[10px] font-bold text-text-faint uppercase tracking-wider">Historical Context</span>
              <p className="text-[12px] text-text-muted mt-0.5">{rootCause.historical_context}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
