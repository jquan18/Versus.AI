'use client';

import React, { useState } from 'react';
import type { Severity, FixProposal, CodeFix } from '../../lib/types';
import { API_BASE_URL } from '../../lib/constants';

// ── Unified Diff Utilities ──

type DiffLineType = 'unchanged' | 'removed' | 'added';
interface DiffLine { type: DiffLineType; content: string; oldNum: number | null; newNum: number | null; }

function computeUnifiedDiff(original: string, modified: string): DiffLine[] {
  const a = original.split('\n');
  const b = modified.split('\n');
  const m = a.length, n = b.length;

  // LCS table
  const dp: number[][] = Array.from({ length: m + 1 }, () => Array(n + 1).fill(0));
  for (let i = 1; i <= m; i++)
    for (let j = 1; j <= n; j++)
      dp[i][j] = a[i - 1] === b[j - 1] ? dp[i - 1][j - 1] + 1 : Math.max(dp[i - 1][j], dp[i][j - 1]);

  // Backtrack
  const raw: { type: DiffLineType; content: string; oldIdx?: number; newIdx?: number }[] = [];
  let i = m, j = n;
  while (i > 0 || j > 0) {
    if (i > 0 && j > 0 && a[i - 1] === b[j - 1]) {
      raw.unshift({ type: 'unchanged', content: a[i - 1], oldIdx: i, newIdx: j });
      i--; j--;
    } else if (j > 0 && (i === 0 || dp[i][j - 1] >= dp[i - 1][j])) {
      raw.unshift({ type: 'added', content: b[j - 1], newIdx: j });
      j--;
    } else {
      raw.unshift({ type: 'removed', content: a[i - 1], oldIdx: i });
      i--;
    }
  }

  // Assign sequential line numbers
  let oldNum = 0, newNum = 0;
  return raw.map((entry) => {
    if (entry.type === 'unchanged') { oldNum++; newNum++; return { ...entry, oldNum, newNum }; }
    if (entry.type === 'removed')   { oldNum++; return { ...entry, oldNum, newNum: null }; }
    /* added */                       newNum++; return { ...entry, oldNum: null, newNum };
  });
}

/** Character-level LCS to highlight intra-line changes */
function highlightIntraLine(
  oldText: string,
  newText: string,
): { oldSegs: { text: string; hi: boolean }[]; newSegs: { text: string; hi: boolean }[] } {
  const oc = oldText.split(''), nc = newText.split('');
  const m = oc.length, n = nc.length;
  if (m > 400 || n > 400) {
    return { oldSegs: [{ text: oldText, hi: true }], newSegs: [{ text: newText, hi: true }] };
  }
  const dp: number[][] = Array.from({ length: m + 1 }, () => Array(n + 1).fill(0));
  for (let i = 1; i <= m; i++)
    for (let j = 1; j <= n; j++)
      dp[i][j] = oc[i - 1] === nc[j - 1] ? dp[i - 1][j - 1] + 1 : Math.max(dp[i - 1][j], dp[i][j - 1]);
  const oldMatch = new Set<number>(), newMatch = new Set<number>();
  let ii = m, jj = n;
  while (ii > 0 && jj > 0) {
    if (oc[ii - 1] === nc[jj - 1]) { oldMatch.add(ii - 1); newMatch.add(jj - 1); ii--; jj--; }
    else if (dp[ii - 1][jj] >= dp[ii][jj - 1]) ii--;
    else jj--;
  }
  const build = (chars: string[], matched: Set<number>) => {
    const segs: { text: string; hi: boolean }[] = [];
    let cur = '', curHi = false;
    for (let k = 0; k < chars.length; k++) {
      const hi = !matched.has(k);
      if (hi !== curHi && cur) { segs.push({ text: cur, hi: curHi }); cur = ''; }
      cur += chars[k]; curHi = hi;
    }
    if (cur) segs.push({ text: cur, hi: curHi });
    return segs;
  };
  return { oldSegs: build(oc, oldMatch), newSegs: build(nc, newMatch) };
}

/** Group consecutive removed+added pairs for word highlighting */
function pairChangedLines(lines: DiffLine[]): Map<number, number> {
  const pairs = new Map<number, number>();
  let i = 0;
  while (i < lines.length) {
    if (lines[i].type === 'removed') {
      const removeStart = i;
      const removed: number[] = [];
      while (i < lines.length && lines[i].type === 'removed') { removed.push(i); i++; }
      const added: number[] = [];
      while (i < lines.length && lines[i].type === 'added') { added.push(i); i++; }
      const pairLen = Math.min(removed.length, added.length);
      for (let k = 0; k < pairLen; k++) { pairs.set(removed[k], added[k]); pairs.set(added[k], removed[k]); }
    } else {
      i++;
    }
  }
  return pairs;
}

// ── Unified Diff Viewer Component ──

function UnifiedDiff({ codeBefore, codeAfter, filePath, language }: {
  codeBefore: string; codeAfter: string; filePath: string; language: string;
}) {
  const lines = computeUnifiedDiff(codeBefore, codeAfter);
  const pairs = pairChangedLines(lines);
  const removedCount = lines.filter((l) => l.type === 'removed').length;
  const addedCount = lines.filter((l) => l.type === 'added').length;

  // Precompute word highlights for paired lines
  const highlights = new Map<number, { text: string; hi: boolean }[]>();
  pairs.forEach((pairedIdx, idx) => {
    if (idx < pairedIdx) { // only compute once per pair
      const { oldSegs, newSegs } = highlightIntraLine(lines[idx].content, lines[pairedIdx].content);
      highlights.set(idx, oldSegs);
      highlights.set(pairedIdx, newSegs);
    }
  });

  return (
    <div className="bg-[#0d1117] border border-[#30363d] rounded-md overflow-hidden">
      {/* File header */}
      <div className="flex items-center gap-2 px-3 py-2 bg-[#161b22] border-b border-[#30363d]">
        <span className="material-icons text-sm text-[#8b949e]">description</span>
        <span className="text-xs font-mono text-[#c9d1d9] font-semibold flex-1 truncate">{filePath}</span>
        <span className="text-[10px] font-mono text-[#8b949e] uppercase">{language}</span>
        <div className="flex items-center gap-2 ml-2 text-xs font-mono font-bold">
          {addedCount > 0 && <span className="text-[#3fb950]">+{addedCount}</span>}
          {removedCount > 0 && <span className="text-[#f85149]">&minus;{removedCount}</span>}
        </div>
      </div>

      {/* Hunk header */}
      <div className="px-3 py-1 bg-[#1c2433] border-b border-[#30363d] text-xs font-mono text-[#79c0ff]">
        @@ -{1},{removedCount + lines.filter(l => l.type === 'unchanged').length} +{1},{addedCount + lines.filter(l => l.type === 'unchanged').length} @@
      </div>

      {/* Diff lines */}
      <div className="overflow-x-auto">
        <table className="w-full font-mono text-[11px] leading-[20px] border-collapse">
          <tbody>
            {lines.map((line, idx) => {
              const segs = highlights.get(idx);
              const isRemoved = line.type === 'removed';
              const isAdded = line.type === 'added';
              const isUnchanged = line.type === 'unchanged';

              // Row background
              const rowBg = isRemoved ? 'bg-[#3d1f1f]' : isAdded ? 'bg-[#1a3326]' : '';
              // Line number colors
              const numColor = isRemoved ? 'text-[#f8514966]' : isAdded ? 'text-[#3fb95066]' : 'text-[#484f58]';
              // Indicator
              const indicator = isRemoved ? '\u2212' : isAdded ? '+' : ' ';
              const indicatorColor = isRemoved ? 'text-[#f85149]' : isAdded ? 'text-[#3fb950]' : 'text-transparent';
              // Content color
              const contentColor = isRemoved ? 'text-[#ffa198]' : isAdded ? 'text-[#7ee787]' : 'text-[#c9d1d9]';

              return (
                <tr key={idx} className={`${rowBg} border-0 hover:brightness-110`}>
                  {/* Old line number */}
                  <td className={`w-[1px] min-w-[40px] text-right pr-1.5 pl-2 select-none ${numColor} border-r border-[#30363d20]`}>
                    {line.oldNum ?? ''}
                  </td>
                  {/* New line number */}
                  <td className={`w-[1px] min-w-[40px] text-right pr-1.5 select-none ${numColor} border-r border-[#30363d40]`}>
                    {line.newNum ?? ''}
                  </td>
                  {/* +/- indicator */}
                  <td className={`w-[1px] min-w-[20px] text-center select-none font-bold ${indicatorColor}`}>
                    {indicator}
                  </td>
                  {/* Code content */}
                  <td className={`px-2 whitespace-pre-wrap break-all ${contentColor}`}>
                    {segs ? (
                      segs.map((seg, si) => (
                        <span
                          key={si}
                          className={seg.hi ? (
                            isRemoved ? 'bg-[#f851494d] rounded-[2px]' : 'bg-[#3fb9504d] rounded-[2px]'
                          ) : ''}
                        >
                          {seg.text}
                        </span>
                      ))
                    ) : (
                      line.content
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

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
                <div key={i}>
                  <UnifiedDiff
                    codeBefore={fix.code_before}
                    codeAfter={fix.code_after}
                    filePath={fix.file_path}
                    language={fix.language}
                  />
                  <div className="px-3 py-2 text-[10px] text-text-muted bg-[#0d1117] border border-t-0 border-[#30363d] rounded-b-md -mt-[1px]">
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
