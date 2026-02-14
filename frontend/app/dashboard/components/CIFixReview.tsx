'use client';

import React, { useState, useCallback, useEffect, useRef } from 'react';
import dynamic from 'next/dynamic';
import type { FixProposal, Project } from '../../lib/types';
import { API_BASE_URL } from '../../lib/constants';
import PanelCard from './PanelCard';

const CodeDiffViewer = dynamic(() => import('./CodeDiffViewer'), { ssr: false });

// ── Status types ──
type PipelineStage = 'idle' | 'applying' | 'regression' | 'merging' | 'done' | 'error';

const SEVERITY_COLORS: Record<string, string> = {
  P0: 'bg-danger text-white',
  P1: 'bg-warning text-black',
  P2: 'bg-primary/30 text-primary',
};

interface CIFixReviewProps {
  proposals: FixProposal[];
  project: Project;
  onBack: () => void;
}

export default function CIFixReview({ proposals, project, onBack }: CIFixReviewProps) {
  const [activeProposalIdx, setActiveProposalIdx] = useState(0);
  const [acceptLoading, setAcceptLoading] = useState(false);
  const [refuseLoading, setRefuseLoading] = useState(false);
  const [pipelineStage, setPipelineStage] = useState<PipelineStage>('idle');
  const [pipelineMessage, setPipelineMessage] = useState('');
  const [decided, setDecided] = useState(false);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const activeProposal = proposals[activeProposalIdx] ?? null;

  // Poll proposal status after accept
  const pollStatus = useCallback(
    (proposalId: string) => {
      if (pollRef.current) clearInterval(pollRef.current);

      const check = async () => {
        try {
          const res = await fetch(`${API_BASE_URL}/api/fixes/${proposalId}/status`);
          if (!res.ok) return;
          const data = await res.json();

          if (data.status === 'regression_running') {
            setPipelineStage('regression');
            setPipelineMessage('Running regression tests on fix branch…');
          } else if (data.auto_merged) {
            setPipelineStage('done');
            setPipelineMessage(
              `Fix merged to main successfully.${data.pr_url ? ` PR: ${data.pr_url}` : ''}`
            );
            if (pollRef.current) clearInterval(pollRef.current);
          } else if (data.status === 'accepted' && data.regression_passed === false) {
            setPipelineStage('error');
            setPipelineMessage(
              'Regression test failed — fix did not resolve the issue. PR left open for manual review.'
            );
            if (pollRef.current) clearInterval(pollRef.current);
          } else if (data.status === 'merged') {
            setPipelineStage('done');
            setPipelineMessage(
              `Fix merged to main.${data.pr_url ? ` PR: ${data.pr_url}` : ''}`
            );
            if (pollRef.current) clearInterval(pollRef.current);
          } else if (data.status === 'error') {
            setPipelineStage('error');
            setPipelineMessage('Pipeline encountered an error.');
            if (pollRef.current) clearInterval(pollRef.current);
          }
        } catch {
          // Ignore poll errors
        }
      };

      void check();
      pollRef.current = setInterval(() => void check(), 4000);
    },
    []
  );

  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  // ── Accept all proposals ──
  const handleAcceptAll = useCallback(async () => {
    setAcceptLoading(true);
    setDecided(true);
    setPipelineStage('applying');
    setPipelineMessage('Applying AI-generated fixes…');

    try {
      // Accept each proposal sequentially
      for (const p of proposals) {
        const res = await fetch(`${API_BASE_URL}/api/fixes/${p.proposal_id}/accept`, {
          method: 'POST',
        });
        if (!res.ok) {
          const detail = await res.text();
          throw new Error(`Accept failed for ${p.proposal_id}: ${detail}`);
        }
      }

      // Start polling the first proposal's status for pipeline progress
      if (proposals.length > 0) {
        pollStatus(proposals[0].proposal_id);
      }
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to accept fixes';
      setPipelineStage('error');
      setPipelineMessage(message);
    } finally {
      setAcceptLoading(false);
    }
  }, [proposals, pollStatus]);

  // ── Refuse all proposals ──
  const handleRefuseAll = useCallback(async () => {
    setRefuseLoading(true);
    setDecided(true);

    try {
      for (const p of proposals) {
        const res = await fetch(`${API_BASE_URL}/api/fixes/${p.proposal_id}/refuse`, {
          method: 'POST',
        });
        if (!res.ok) {
          const detail = await res.text();
          throw new Error(`Refuse failed for ${p.proposal_id}: ${detail}`);
        }
      }
      setPipelineStage('done');
      setPipelineMessage(
        'Ticket created and Telegram notification sent with reproduction steps and screenshots.'
      );
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to refuse fixes';
      setPipelineStage('error');
      setPipelineMessage(message);
    } finally {
      setRefuseLoading(false);
    }
  }, [proposals]);

  // ── Pipeline progress indicator ──
  const PIPELINE_STEPS = [
    { key: 'applying', label: 'Apply Fix', icon: 'build' },
    { key: 'regression', label: 'Regression Test', icon: 'science' },
    { key: 'merging', label: 'Merge to Main', icon: 'merge' },
  ];

  const stageIndex = { idle: -1, applying: 0, regression: 1, merging: 2, done: 3, error: -2 };
  const currentStageIdx = stageIndex[pipelineStage] ?? -1;

  return (
    <div className="max-w-[1200px] mx-auto p-6 space-y-4">
      {/* Header */}
      <PanelCard title="AI Fix Review" icon="auto_fix_high">
        <div className="space-y-1">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-lg font-semibold text-white">{project.name || 'Project'}</p>
              <p className="text-xs text-text-faint font-mono">{project.github_repo}</p>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-xs text-text-faint">
                {proposals.length} fix{proposals.length !== 1 ? 'es' : ''} proposed
              </span>
            </div>
          </div>
        </div>
      </PanelCard>

      {/* Post-decision pipeline progress */}
      {decided && pipelineStage !== 'idle' && (
        <div className="bg-surface-dark/60 rounded-lg border border-primary/10 p-5 space-y-4">
          {/* Pipeline step indicators (only for accept flow) */}
          {pipelineStage !== 'done' || !pipelineMessage.includes('Ticket') ? (
            <div className="flex items-center gap-1">
              {PIPELINE_STEPS.map((step, i) => {
                const isActive = currentStageIdx === i;
                const isPast = currentStageIdx > i;
                const isFailed = pipelineStage === 'error';

                return (
                  <React.Fragment key={step.key}>
                    <div className="flex-1 flex flex-col items-center gap-1.5">
                      <div
                        className={`w-9 h-9 rounded-full flex items-center justify-center border transition-all ${
                          isFailed && currentStageIdx <= i
                            ? 'bg-danger/20 border-danger/40 text-danger'
                            : isActive
                              ? 'bg-primary/20 border-primary/40 text-primary animate-pulse'
                              : isPast
                                ? 'bg-success/20 border-success/40 text-success'
                                : 'bg-surface-darker border-primary/10 text-text-faint'
                        }`}
                      >
                        <span className="material-icons text-sm">
                          {isFailed && currentStageIdx <= i
                            ? 'close'
                            : isPast
                              ? 'check'
                              : step.icon}
                        </span>
                      </div>
                      <span
                        className={`text-[10px] font-mono uppercase tracking-wider ${
                          isActive ? 'text-primary font-semibold' : isPast ? 'text-success' : 'text-text-faint'
                        }`}
                      >
                        {step.label}
                      </span>
                    </div>
                    {i < PIPELINE_STEPS.length - 1 && (
                      <div
                        className={`h-0.5 flex-1 rounded-full -mt-5 ${
                          isPast ? 'bg-success' : isFailed ? 'bg-danger/30' : 'bg-primary/10'
                        }`}
                      />
                    )}
                  </React.Fragment>
                );
              })}
            </div>
          ) : null}

          {/* Status message */}
          <div
            className={`px-4 py-3 rounded-lg text-sm ${
              pipelineStage === 'error'
                ? 'bg-danger/10 border border-danger/20 text-danger'
                : pipelineStage === 'done'
                  ? 'bg-success/10 border border-success/20 text-success'
                  : 'bg-primary/10 border border-primary/20 text-primary'
            }`}
          >
            <div className="flex items-center gap-2">
              <span className="material-icons text-sm">
                {pipelineStage === 'error'
                  ? 'error'
                  : pipelineStage === 'done'
                    ? 'check_circle'
                    : 'hourglass_top'}
              </span>
              {pipelineMessage}
            </div>
          </div>
        </div>
      )}

      {/* Proposal tabs (if multiple) */}
      {proposals.length > 1 && (
        <div className="flex gap-2 overflow-x-auto pb-1">
          {proposals.map((p, idx) => (
            <button
              key={p.proposal_id}
              onClick={() => setActiveProposalIdx(idx)}
              className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-mono transition whitespace-nowrap ${
                idx === activeProposalIdx
                  ? 'bg-primary/20 border border-primary/40 text-primary'
                  : 'bg-surface-darker border border-primary/10 text-text-faint hover:text-white hover:border-primary/30'
              }`}
            >
              <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${SEVERITY_COLORS[p.severity] || SEVERITY_COLORS.P2}`}>
                {p.severity}
              </span>
              Issue {idx + 1}
            </button>
          ))}
        </div>
      )}

      {/* Active proposal diff view */}
      {activeProposal && (
        <div className="space-y-4">
          {/* Issue description */}
          <div className="bg-surface-dark/60 rounded-lg border border-primary/10 p-4">
            <div className="flex items-center gap-3 mb-2">
              <span className={`px-2 py-0.5 rounded text-xs font-bold ${SEVERITY_COLORS[activeProposal.severity] || SEVERITY_COLORS.P2}`}>
                {activeProposal.severity}
              </span>
              <span className="text-sm text-text-secondary font-medium">{activeProposal.issue_text}</span>
            </div>
            <div className="flex items-center gap-4 text-xs text-text-faint">
              <span className="flex items-center gap-1">
                <span className="material-icons text-xs">widgets</span>
                {activeProposal.affected_component}
              </span>
              <span className="flex items-center gap-1">
                <span className="material-icons text-xs">code</span>
                {activeProposal.code_fixes.length} file{activeProposal.code_fixes.length !== 1 ? 's' : ''}
              </span>
            </div>
          </div>

          {/* Code diff panels */}
          {activeProposal.code_fixes.length === 0 ? (
            <div className="bg-surface-dark/60 rounded-lg border border-primary/10 p-8 text-center">
              <span className="material-icons text-3xl text-text-faint mb-2">code_off</span>
              <p className="text-sm text-text-muted">No code changes proposed for this issue.</p>
            </div>
          ) : (
            activeProposal.code_fixes.map((fix, i) => (
              <div key={i} className="rounded-lg border border-primary/10 overflow-hidden">
                <CodeDiffViewer
                  language={fix.language}
                  original={fix.code_before}
                  modified={fix.code_after}
                  filePath={fix.file_path}
                />
                <div className="px-4 py-2.5 bg-surface-darker/50 text-xs text-text-muted border-t border-primary/10 flex items-start gap-2">
                  <span className="material-icons text-xs text-primary mt-0.5">lightbulb</span>
                  {fix.explanation}
                </div>
              </div>
            ))
          )}

          {/* Verification steps */}
          {activeProposal.verification_steps.length > 0 && (
            <div className="bg-surface-dark/60 rounded-lg border border-primary/10 p-4">
              <p className="text-xs font-mono uppercase tracking-widest text-text-faint mb-2">Verification Steps</p>
              <ol className="list-decimal list-inside space-y-1">
                {activeProposal.verification_steps.map((step, i) => (
                  <li key={i} className="text-sm text-text-secondary">{step}</li>
                ))}
              </ol>
            </div>
          )}
        </div>
      )}

      {/* Footer: Accept / Refuse buttons */}
      <div className="flex items-center justify-between pt-2 pb-4">
        <button
          type="button"
          onClick={onBack}
          className="px-4 py-2 rounded-lg border border-slate-700 text-xs font-mono uppercase tracking-wider text-text-faint hover:text-white hover:border-slate-500 transition"
        >
          Back to Pipeline
        </button>
        {!decided && (
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={handleRefuseAll}
              disabled={refuseLoading || acceptLoading}
              className="flex items-center gap-2 px-5 py-2.5 rounded-lg text-sm font-medium text-danger border border-danger/30 hover:bg-danger/10 transition disabled:opacity-50"
            >
              {refuseLoading ? (
                <>
                  <span className="material-icons text-sm animate-spin">autorenew</span>
                  Refusing…
                </>
              ) : (
                <>
                  <span className="material-icons text-sm">close</span>
                  Refuse
                </>
              )}
            </button>
            <button
              type="button"
              onClick={handleAcceptAll}
              disabled={acceptLoading || refuseLoading}
              className="flex items-center gap-2 px-5 py-2.5 rounded-lg text-sm font-medium text-white bg-success hover:bg-success/80 transition disabled:opacity-50"
            >
              {acceptLoading ? (
                <>
                  <span className="material-icons text-sm animate-spin">autorenew</span>
                  Accepting…
                </>
              ) : (
                <>
                  <span className="material-icons text-sm">check</span>
                  Accept Changes
                </>
              )}
            </button>
          </div>
        )}
        {decided && pipelineStage === 'done' && (
          <button
            type="button"
            onClick={onBack}
            className="flex items-center gap-2 px-5 py-2.5 rounded-lg text-sm font-medium text-white bg-primary hover:bg-primary/80 transition"
          >
            <span className="material-icons text-sm">arrow_back</span>
            Back to Dashboard
          </button>
        )}
      </div>
    </div>
  );
}
