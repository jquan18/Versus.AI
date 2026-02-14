'use client';

import { useEffect, useState, useCallback } from 'react';
import { useParams } from 'next/navigation';
import dynamic from 'next/dynamic';
import { API_BASE_URL } from '../../lib/constants';

const IssueReviewCard = dynamic(
  () => import('../../dashboard/components/IssueReviewCard'),
  { ssr: false }
);

// Types matching IssueReviewCard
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
  severity: string;
  category: string;
  tracer_reports: TracerReport[];
  code_fixes: CodeFix[];
  screenshots: string[];
  reproduction_steps: string[];
  status: 'pending' | 'accepted' | 'refused' | 'regression_running' | 'merged';
}

const SEVERITY_ORDER: Record<string, number> = { P0: 0, P1: 1, P2: 2 };

export default function IssueReviewPage() {
  const params = useParams();
  const testId = params.testId as string;
  const [issues, setIssues] = useState<IssueReviewData[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchIssues = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/api/fixes/${testId}`);
      if (!res.ok) throw new Error(`Failed to fetch: ${res.status}`);
      const data = await res.json();
      setIssues(data.proposals || []);
      setError(null);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [testId]);

  useEffect(() => {
    fetchIssues();
    const interval = setInterval(fetchIssues, 10000);
    return () => clearInterval(interval);
  }, [fetchIssues]);

  const handleAccept = useCallback(async (proposalId: string) => {
    const res = await fetch(`${API_BASE_URL}/api/fixes/${proposalId}/accept`, { method: 'POST' });
    if (!res.ok) throw new Error('Accept failed');
    await fetchIssues();
  }, [fetchIssues]);

  const handleRefuse = useCallback(async (proposalId: string) => {
    const res = await fetch(`${API_BASE_URL}/api/fixes/${proposalId}/refuse`, { method: 'POST' });
    if (!res.ok) throw new Error('Refuse failed');
    await fetchIssues();
  }, [fetchIssues]);

  const handleBulkAccept = useCallback(async (severityFilter?: string) => {
    const toAccept = issues.filter(
      (i) => i.status === 'pending' && (!severityFilter || i.severity === severityFilter)
    );
    await Promise.allSettled(toAccept.map((i) => handleAccept(i.proposal_id)));
  }, [issues, handleAccept]);

  const sortedIssues = [...issues].sort(
    (a, b) => (SEVERITY_ORDER[a.severity] ?? 99) - (SEVERITY_ORDER[b.severity] ?? 99)
  );

  const pendingCount = issues.filter((i) => i.status === 'pending').length;
  const p0Count = issues.filter((i) => i.severity === 'P0' && i.status === 'pending').length;

  if (loading) {
    return (
      <div className="min-h-screen bg-background p-8">
        <div className="max-w-5xl mx-auto">
          <div className="text-text-muted text-sm animate-pulse">Loading issues...</div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background p-8">
      <div className="max-w-5xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold text-text-primary">Issue Review</h1>
            <p className="text-sm text-text-muted mt-1">
              Test <span className="font-mono text-primary">{testId}</span> — {issues.length} issues found
            </p>
          </div>
          <div className="flex items-center gap-3">
            {p0Count > 0 && (
              <button
                onClick={() => handleBulkAccept('P0')}
                className="px-3 py-1.5 rounded text-xs font-medium bg-danger/20 text-danger hover:bg-danger/30 transition"
              >
                Accept All P0 ({p0Count})
              </button>
            )}
            {pendingCount > 0 && (
              <button
                onClick={() => handleBulkAccept()}
                className="px-3 py-1.5 rounded text-xs font-medium bg-success/20 text-success hover:bg-success/30 transition"
              >
                Accept All ({pendingCount})
              </button>
            )}
          </div>
        </div>

        {error && (
          <div className="p-3 bg-danger/10 border border-danger/20 rounded text-danger text-sm">
            {error}
          </div>
        )}

        {/* Issue cards */}
        <div className="space-y-4">
          {sortedIssues.map((issue) => (
            <IssueReviewCard
              key={issue.proposal_id}
              issue={issue}
              onAccept={handleAccept}
              onRefuse={handleRefuse}
            />
          ))}
        </div>

        {issues.length === 0 && !error && (
          <div className="text-center py-12">
            <span className="material-icons text-4xl text-text-faint">check_circle</span>
            <p className="text-text-muted mt-2">No issues found for this test run.</p>
          </div>
        )}
      </div>
    </div>
  );
}
