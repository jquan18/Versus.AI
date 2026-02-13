'use client';

import React, { useState } from 'react';
import type { Severity, FixProposal, CodeFix } from '../../lib/types';
import { API_BASE_URL } from '../../lib/constants';

interface InsightCardProps {
  rootCause: string;
  team: string;
  severity: Severity;
  affectedComponent: string;
  suggestedFix: string;
  occurrenceCount: number;
  isRecurring: boolean;
  testId: string;
  /** Pre-loaded fix proposal (from auto-generation or a prior call) */
  fixProposal?: FixProposal | null;
}

const SEVERITY_STYLES: Record<Severity, { bg: string; text: string; border: string }> = {
  P0: { bg: 'bg-danger/10', text: 'text-danger', border: 'border-danger/30' },
  P1: { bg: 'bg-warning/10', text: 'text-warning', border: 'border-warning/30' },
  P2: { bg: 'bg-primary/10', text: 'text-primary', border: 'border-primary/30' },
};

type FixStatus = 'idle' | 'generating' | 'ready' | 'error';
type PrStatus = 'idle' | 'creating' | 'done' | 'error';

export default function ActionableInsights({
  rootCause,
  team,
  severity,
  affectedComponent,
  suggestedFix,
  occurrenceCount,
  isRecurring,
  testId,
  fixProposal: initialProposal = null,
}: InsightCardProps) {
  const sevStyle = SEVERITY_STYLES[severity];

  const [fixStatus, setFixStatus] = useState<FixStatus>(initialProposal ? 'ready' : 'idle');
  const [prStatus, setPrStatus] = useState<PrStatus>(initialProposal?.github_pr_url ? 'done' : 'idle');
  const [proposal, setProposal] = useState<FixProposal | null>(initialProposal);
  const [prUrl, setPrUrl] = useState<string | null>(initialProposal?.github_pr_url ?? null);
  const [errorMsg, setErrorMsg] = useState<string>('');
  const [showDiff, setShowDiff] = useState(false);

  // ---- Generate Fix ----
  async function handleGenerateFix() {
    setFixStatus('generating');
    setErrorMsg('');
    try {
      const res = await fetch(`${API_BASE_URL}/api/fixes/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ test_id: testId, severity_filter: severity }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || 'Fix generation failed');
      }
      const proposals: FixProposal[] = data.proposals ?? [];
      // Find the proposal matching this root cause (or take first)
      const match = proposals.find(
        (p) => p.affected_component === affectedComponent || p.issue_text === rootCause,
      ) ?? proposals[0] ?? null;

      if (match) {
        setProposal(match);
        setFixStatus('ready');
      } else {
        setFixStatus('error');
        setErrorMsg('No fix could be generated');
      }
    } catch (err: any) {
      setFixStatus('error');
      setErrorMsg(err.message ?? 'Unknown error');
    }
  }

  // ---- Create PR ----
  async function handleCreatePR() {
    if (!proposal) return;
    setPrStatus('creating');
    setErrorMsg('');
    try {
      const res = await fetch(`${API_BASE_URL}/api/fixes/${proposal.proposal_id}/github-pr`, {
        method: 'POST',
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || 'PR creation failed');
      }
      setPrUrl(data.github_pr_url);
      setPrStatus('done');
    } catch (err: any) {
      setPrStatus('error');
      setErrorMsg(err.message ?? 'Unknown error');
    }
  }

  return (
    <div className="bg-surface-dark border border-primary/20 rounded-xl p-5">
      {/* Header */}
      <div className="flex items-start justify-between gap-3 mb-3">
        <h3 className="text-sm font-bold text-white line-clamp-2 flex-1">{rootCause}</h3>
        <span
          className={`shrink-0 text-[10px] font-mono font-bold px-2 py-0.5 rounded-full border ${sevStyle.bg} ${sevStyle.text} ${sevStyle.border}`}
        >
          {severity}
        </span>
      </div>

      {/* Team + Component */}
      <div className="flex items-center gap-2 mb-3">
        <span className="text-[10px] font-mono text-primary bg-primary/10 px-2 py-0.5 rounded-full uppercase tracking-wider">
          {team}
        </span>
        {isRecurring && (
          <span className="text-[10px] font-mono text-warning bg-warning/10 px-2 py-0.5 rounded-full uppercase tracking-wider">
            Recurring
          </span>
        )}
      </div>

      {/* Affected component */}
      <div className="mb-2">
        <span className="text-[10px] font-mono uppercase tracking-widest text-text-faint">
          Affected:
        </span>
        <span className="text-[10px] font-mono text-text-muted ml-1">{affectedComponent}</span>
      </div>

      {/* Impact */}
      <div className="flex items-center gap-2 mb-3">
        <span className="text-[10px] font-mono uppercase tracking-widest text-text-faint">
          Occurrences:
        </span>
        <div className="flex gap-0.5">
          {Array.from({ length: Math.min(occurrenceCount, 5) }, (_, i) => (
            <div key={i} className="w-2 h-2 rounded-sm bg-danger/60" />
          ))}
          {occurrenceCount > 5 && (
            <span className="text-[9px] font-mono text-text-faint ml-1">+{occurrenceCount - 5}</span>
          )}
        </div>
      </div>

      {/* Suggested fix */}
      <p className="text-xs text-text-secondary mb-4 line-clamp-3">{suggestedFix}</p>

      {/* ── Code Diff (when fix is ready) ── */}
      {fixStatus === 'ready' && proposal && proposal.code_fixes.length > 0 && (
        <div className="mb-4">
          <button
            onClick={() => setShowDiff(!showDiff)}
            className="flex items-center gap-1 text-[10px] font-mono text-primary hover:text-primary/80 transition-colors mb-2"
          >
            <span className="material-icons text-xs">{showDiff ? 'expand_less' : 'expand_more'}</span>
            {showDiff ? 'Hide' : 'Show'} Code Fix ({proposal.code_fixes.length} file{proposal.code_fixes.length > 1 ? 's' : ''})
          </button>

          {showDiff && (
            <div className="space-y-3">
              {proposal.code_fixes.map((fix: CodeFix, i: number) => (
                <div key={i} className="bg-background/60 border border-primary/10 rounded-lg overflow-hidden">
                  <div className="flex items-center gap-2 px-3 py-1.5 bg-primary/5 border-b border-primary/10">
                    <span className="material-icons text-xs text-primary/60">description</span>
                    <span className="text-[10px] font-mono text-primary/80">{fix.file_path}</span>
                    <span className="text-[9px] font-mono text-text-faint uppercase ml-auto">{fix.language}</span>
                  </div>
                  <div className="p-3 font-mono text-[11px] leading-relaxed overflow-x-auto">
                    {fix.code_before.split('\n').map((line, j) => (
                      <div key={`b-${j}`} className="text-danger/80 bg-danger/5 px-1 -mx-1 rounded-sm">
                        <span className="text-danger/40 select-none mr-2">-</span>{line}
                      </div>
                    ))}
                    {fix.code_after.split('\n').map((line, j) => (
                      <div key={`a-${j}`} className="text-success/80 bg-success/5 px-1 -mx-1 rounded-sm">
                        <span className="text-success/40 select-none mr-2">+</span>{line}
                      </div>
                    ))}
                  </div>
                  <div className="px-3 py-2 text-[10px] text-text-muted border-t border-primary/10">
                    {fix.explanation}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* ── Error message ── */}
      {errorMsg && (
        <div className="text-[10px] font-mono text-danger bg-danger/10 border border-danger/20 rounded px-3 py-2 mb-3">
          {errorMsg}
        </div>
      )}

      {/* ── Action buttons ── */}
      <div className="flex gap-2">
        {/* Generate Fix button */}
        {fixStatus === 'idle' && (
          <button
            onClick={handleGenerateFix}
            className="flex-1 bg-primary/10 border border-primary/30 text-primary text-xs font-mono font-bold px-3 py-2 rounded cursor-pointer hover:bg-primary/20 transition-colors uppercase tracking-wider flex items-center justify-center gap-2"
          >
            <span className="material-icons text-sm">auto_fix_high</span>
            Generate Fix
          </button>
        )}
        {fixStatus === 'generating' && (
          <button
            disabled
            className="flex-1 bg-primary/5 border border-primary/20 text-primary/50 text-xs font-mono font-bold px-3 py-2 rounded uppercase tracking-wider flex items-center justify-center gap-2"
          >
            <span className="material-icons text-sm animate-spin">autorenew</span>
            Generating Fix...
          </button>
        )}
        {fixStatus === 'error' && (
          <button
            onClick={handleGenerateFix}
            className="flex-1 bg-danger/10 border border-danger/30 text-danger text-xs font-mono font-bold px-3 py-2 rounded cursor-pointer hover:bg-danger/20 transition-colors uppercase tracking-wider flex items-center justify-center gap-2"
          >
            <span className="material-icons text-sm">refresh</span>
            Retry Fix
          </button>
        )}

        {/* Create PR button (shown when fix is ready) */}
        {fixStatus === 'ready' && prStatus === 'idle' && (
          <button
            onClick={handleCreatePR}
            className="flex-1 bg-success/10 border border-success/30 text-success text-xs font-mono font-bold px-3 py-2 rounded cursor-pointer hover:bg-success/20 transition-colors uppercase tracking-wider flex items-center justify-center gap-2"
          >
            <span className="material-icons text-sm">merge_type</span>
            Create PR
          </button>
        )}
        {prStatus === 'creating' && (
          <button
            disabled
            className="flex-1 bg-success/5 border border-success/20 text-success/50 text-xs font-mono font-bold px-3 py-2 rounded uppercase tracking-wider flex items-center justify-center gap-2"
          >
            <span className="material-icons text-sm animate-spin">autorenew</span>
            Creating PR...
          </button>
        )}
        {prStatus === 'done' && prUrl && (
          <a
            href={prUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="flex-1 bg-success/10 border border-success/30 text-success text-xs font-mono font-bold px-3 py-2 rounded cursor-pointer hover:bg-success/20 transition-colors uppercase tracking-wider flex items-center justify-center gap-2 no-underline"
          >
            <span className="material-icons text-sm">open_in_new</span>
            View PR
          </a>
        )}
        {prStatus === 'error' && (
          <button
            onClick={handleCreatePR}
            className="flex-1 bg-danger/10 border border-danger/30 text-danger text-xs font-mono font-bold px-3 py-2 rounded cursor-pointer hover:bg-danger/20 transition-colors uppercase tracking-wider flex items-center justify-center gap-2"
          >
            <span className="material-icons text-sm">refresh</span>
            Retry PR
          </button>
        )}

        {/* Fix ready badge (when fix generated but viewing code) */}
        {fixStatus === 'ready' && prStatus !== 'idle' && prStatus !== 'creating' && prStatus !== 'done' && prStatus !== 'error' && (
          <span className="text-[10px] font-mono text-success">Fix ready</span>
        )}
      </div>
    </div>
  );
}
