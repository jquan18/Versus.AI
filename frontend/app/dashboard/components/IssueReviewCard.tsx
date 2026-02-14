'use client';

import { useState, useCallback } from 'react';
import dynamic from 'next/dynamic';

// Lazy load Monaco to avoid SSR issues
const CodeDiffViewer = dynamic(() => import('./CodeDiffViewer'), { ssr: false });

type TabId = 'rca' | 'diff' | 'screenshots' | 'steps';

interface TracerReport {
  tracer_name: string;
  file_path: string | null;
  line_number: number | null;
  code_snippet: string | null;
  confidence: number;
  explanation: string;
}

interface CodeFix {
  file_path: string;
  language: string;
  code_before: string;
  code_after: string;
  explanation: string;
}

interface IssueReviewData {
  proposal_id: string;
  issue_id: string;
  issue_text: string;
  severity: string;  // P0, P1, P2
  category: string;
  tracer_reports: TracerReport[];
  code_fixes: CodeFix[];
  screenshots: string[];  // base64 or URLs
  reproduction_steps: string[];
  status: 'pending' | 'accepted' | 'refused' | 'regression_running' | 'merged';
}

interface IssueReviewCardProps {
  issue: IssueReviewData;
  onAccept: (proposalId: string) => Promise<void>;
  onRefuse: (proposalId: string) => Promise<void>;
}

const SEVERITY_COLORS: Record<string, string> = {
  P0: 'bg-danger text-white',
  P1: 'bg-warning text-black',
  P2: 'bg-primary/30 text-primary',
};

const STATUS_LABELS: Record<string, { label: string; color: string }> = {
  pending: { label: 'Pending Review', color: 'text-warning' },
  accepted: { label: 'Accepted', color: 'text-success' },
  refused: { label: 'Refused', color: 'text-danger' },
  regression_running: { label: 'Regression Running', color: 'text-primary animate-pulse' },
  merged: { label: 'Merged', color: 'text-success' },
};

const TABS: { id: TabId; label: string; icon: string }[] = [
  { id: 'rca', label: 'Root Cause', icon: 'search' },
  { id: 'diff', label: 'Code Diff', icon: 'compare' },
  { id: 'screenshots', label: 'Screenshots', icon: 'image' },
  { id: 'steps', label: 'Repro Steps', icon: 'list_alt' },
];

export default function IssueReviewCard({ issue, onAccept, onRefuse }: IssueReviewCardProps) {
  const [activeTab, setActiveTab] = useState<TabId>('rca');
  const [loading, setLoading] = useState(false);

  const handleAccept = useCallback(async () => {
    setLoading(true);
    try { await onAccept(issue.proposal_id); } finally { setLoading(false); }
  }, [issue.proposal_id, onAccept]);

  const handleRefuse = useCallback(async () => {
    setLoading(true);
    try { await onRefuse(issue.proposal_id); } finally { setLoading(false); }
  }, [issue.proposal_id, onRefuse]);

  const statusInfo = STATUS_LABELS[issue.status] || STATUS_LABELS.pending;
  const sevColor = SEVERITY_COLORS[issue.severity] || SEVERITY_COLORS.P2;

  return (
    <div className="bg-surface-dark/60 rounded-lg border border-primary/10 overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-primary/10">
        <div className="flex items-center gap-3">
          <span className={`px-2 py-0.5 rounded text-xs font-bold ${sevColor}`}>
            {issue.severity}
          </span>
          <span className="text-sm text-text-secondary">{issue.issue_text}</span>
        </div>
        <div className="flex items-center gap-3">
          <span className="text-xs text-text-faint">{issue.category}</span>
          <span className={`text-xs font-medium ${statusInfo.color}`}>{statusInfo.label}</span>
        </div>
      </div>

      {/* Tab navigation */}
      <div className="flex border-b border-primary/10">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`flex items-center gap-1.5 px-4 py-2 text-xs font-medium transition-colors ${
              activeTab === tab.id
                ? 'text-primary border-b-2 border-primary bg-primary/5'
                : 'text-text-muted hover:text-text-secondary'
            }`}
          >
            <span className="material-icons text-sm">{tab.icon}</span>
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab content */}
      <div className="p-4 min-h-[300px]">
        {activeTab === 'rca' && (
          <div className="space-y-3">
            {issue.tracer_reports.length === 0 ? (
              <p className="text-text-faint text-sm">No tracer reports available.</p>
            ) : (
              issue.tracer_reports
                .sort((a, b) => b.confidence - a.confidence)
                .map((report, i) => (
                  <div key={i} className="p-3 bg-surface-darker/50 rounded border border-primary/5">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-xs font-mono text-primary">{report.tracer_name}</span>
                      <span className={`text-xs font-bold ${
                        report.confidence >= 0.7 ? 'text-success' : report.confidence >= 0.4 ? 'text-warning' : 'text-text-faint'
                      }`}>
                        {(report.confidence * 100).toFixed(0)}% confidence
                      </span>
                    </div>
                    <p className="text-sm text-text-secondary mb-2">{report.explanation}</p>
                    {report.file_path && (
                      <div className="flex items-center gap-2 text-xs text-text-faint">
                        <span className="material-icons text-xs">folder</span>
                        <span className="font-mono">{report.file_path}{report.line_number ? `:${report.line_number}` : ''}</span>
                      </div>
                    )}
                    {report.code_snippet && (
                      <pre className="mt-2 p-2 bg-surface-dark rounded text-xs font-mono text-text-secondary overflow-x-auto">
                        {report.code_snippet}
                      </pre>
                    )}
                  </div>
                ))
            )}
          </div>
        )}

        {activeTab === 'diff' && (
          <div className="space-y-4">
            {issue.code_fixes.length === 0 ? (
              <p className="text-text-faint text-sm">No code fixes proposed.</p>
            ) : (
              issue.code_fixes.map((fix, i) => (
                <div key={i} className="border border-primary/10 rounded-lg overflow-hidden">
                  <CodeDiffViewer
                    language={fix.language}
                    original={fix.code_before}
                    modified={fix.code_after}
                    filePath={fix.file_path}
                  />
                  <div className="px-3 py-2 bg-surface-darker/50 text-xs text-text-muted border-t border-primary/10">
                    {fix.explanation}
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {activeTab === 'screenshots' && (
          <div className="grid grid-cols-2 gap-3">
            {issue.screenshots.length === 0 ? (
              <p className="text-text-faint text-sm col-span-2">No screenshots available.</p>
            ) : (
              issue.screenshots.map((src, i) => (
                <div key={i} className="border border-primary/10 rounded overflow-hidden">
                  <img
                    src={src.startsWith('data:') ? src : `data:image/png;base64,${src}`}
                    alt={`Screenshot ${i + 1}`}
                    className="w-full h-auto"
                  />
                </div>
              ))
            )}
          </div>
        )}

        {activeTab === 'steps' && (
          <div className="space-y-2">
            {issue.reproduction_steps.length === 0 ? (
              <p className="text-text-faint text-sm">No reproduction steps available.</p>
            ) : (
              <ol className="list-decimal list-inside space-y-2">
                {issue.reproduction_steps.map((step, i) => (
                  <li key={i} className="text-sm text-text-secondary">
                    {step}
                  </li>
                ))}
              </ol>
            )}
          </div>
        )}
      </div>

      {/* Accept / Refuse buttons */}
      {issue.status === 'pending' && (
        <div className="flex items-center justify-end gap-3 px-4 py-3 border-t border-primary/10 bg-surface-darker/30">
          <button
            onClick={handleRefuse}
            disabled={loading}
            className="px-4 py-2 rounded text-sm font-medium text-danger border border-danger/30 hover:bg-danger/10 transition disabled:opacity-50"
          >
            <span className="material-icons text-sm mr-1 align-middle">close</span>
            Refuse
          </button>
          <button
            onClick={handleAccept}
            disabled={loading}
            className="px-4 py-2 rounded text-sm font-medium text-white bg-success hover:bg-success/80 transition disabled:opacity-50"
          >
            <span className="material-icons text-sm mr-1 align-middle">check</span>
            Accept Fix
          </button>
        </div>
      )}
    </div>
  );
}
