'use client';

import { useEffect, useState, useCallback } from 'react';
import { useParams } from 'next/navigation';
import Link from 'next/link';
import type { Project, CIRun, Persona, TestTargetResult, FixProposal } from '../../lib/types';
import { fetchPersonas, getProjectRuns, getProjectBranches, triggerCITest, updateProject } from '../../lib/api';
import { API_BASE_URL } from '../../lib/constants';
import ActionableInsights from '../../dashboard/components/ActionableInsights';

const STATUS_COLORS: Record<string, string> = {
  queued: 'bg-yellow-500/20 text-yellow-400',
  cloning: 'bg-blue-500/20 text-blue-400',
  building: 'bg-blue-500/20 text-blue-400',
  serving: 'bg-blue-500/20 text-blue-400',
  testing: 'bg-purple-500/20 text-purple-400',
  completed: 'bg-green-500/20 text-green-400',
  failed: 'bg-red-500/20 text-red-400',
};

const STATUS_ICONS: Record<string, string> = {
  queued: '⏳',
  cloning: '📥',
  building: '🔨',
  serving: '🌐',
  testing: '🧪',
  completed: '✅',
  failed: '❌',
};

function scoreForTarget(tr: TestTargetResult): number {
  return tr.composite_score != null ? Math.round(tr.composite_score) : Math.round(tr.completion_rate * 100);
}

export default function ProjectDetailPage() {
  const params = useParams();
  const projectId = params?.id as string;

  const [project, setProject] = useState<Project | null>(null);
  const [runs, setRuns] = useState<CIRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [triggering, setTriggering] = useState(false);
  const [triggerRef, setTriggerRef] = useState('main');
  const [triggerRefTouched, setTriggerRefTouched] = useState(false);
  const [branches, setBranches] = useState<{ name: string; sha?: string }[]>([]);
  const [branchesLoading, setBranchesLoading] = useState(false);
  const [branchesError, setBranchesError] = useState<string | null>(null);
  const [expandedRun, setExpandedRun] = useState<string | null>(null);

  const [personas, setPersonas] = useState<Persona[]>([]);
  const [personasLoading, setPersonasLoading] = useState(false);
  const [configTargetPath, setConfigTargetPath] = useState('/');
  const [configTargetsText, setConfigTargetsText] = useState('');
  const [invalidTargets, setInvalidTargets] = useState<string[]>([]);
  const [configPersonaIds, setConfigPersonaIds] = useState<string[]>([]);
  const [savingConfig, setSavingConfig] = useState(false);

  // Fix proposal state (keyed by run.id)
  const [fixProposals, setFixProposals] = useState<Record<string, FixProposal[]>>({});
  const [allFixesStatus, setAllFixesStatus] = useState<Record<string, 'idle' | 'generating' | 'done'>>({});

  const loadRuns = useCallback(async () => {
    if (!projectId) return;
    try {
      const data = await getProjectRuns(projectId);
      setRuns(data);
    } catch {
      // ignore
    }
  }, [projectId]);

  useEffect(() => {
    async function load() {
      try {
        const resp = await fetch(`${API_BASE_URL}/api/projects/${projectId}`, {
          credentials: 'include',
        });
        if (resp.ok) {
          const p = (await resp.json()) as Project;
          setProject(p);
          setConfigTargetPath(p.target_path || '/');
          const targetUrls = (p.targets || []).map((t) => t.url).filter(Boolean);
          setConfigTargetsText(targetUrls.join(', '));
          setConfigPersonaIds(p.enabled_persona_ids || []);
        }
        await loadRuns();
      } finally {
        setLoading(false);
      }
    }
    load();

    // Poll for updates every 5s when there are active runs
    const interval = setInterval(loadRuns, 5000);
    return () => clearInterval(interval);
  }, [projectId, loadRuns]);

  useEffect(() => {
    if (!projectId) return;
    let cancelled = false;
    async function loadPersonas() {
      setPersonasLoading(true);
      try {
        const p = await fetchPersonas();
        if (cancelled) return;
        setPersonas(p);

        // If project has no explicit persona list yet, default to enabled ones
        setConfigPersonaIds((prev) => {
          if (prev.length > 0) return prev;
          const enabledIds = p.filter((x) => x.enabled).map((x) => x.id);
          return enabledIds;
        });
      } catch {
        if (!cancelled) setPersonas([]);
      } finally {
        if (!cancelled) setPersonasLoading(false);
      }
    }

    loadPersonas();
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return;
    let cancelled = false;

    async function loadBranches() {
      setBranchesLoading(true);
      setBranchesError(null);
      try {
        const data = await getProjectBranches(projectId);
        if (cancelled) return;
        const branchList = data.branches || [];
        setBranches(branchList);
        if (!triggerRefTouched) {
          const names = branchList.map((b) => b.name);
          const preferred =
            (names.includes('main') && 'main') ||
            (names.includes('master') && 'master') ||
            names[0] ||
            'main';
          setTriggerRef(preferred);
        }
      } catch (err) {
        if (!cancelled) {
          setBranchesError('Failed to load branches');
        }
      } finally {
        if (!cancelled) setBranchesLoading(false);
      }
    }

    void loadBranches();
    return () => {
      cancelled = true;
    };
  }, [projectId, triggerRefTouched]);

  // Auto-load existing fix proposals when a run is expanded
  const loadedFixRuns = useState<Set<string>>(() => new Set())[0];
  useEffect(() => {
    if (!expandedRun) return;
    if (loadedFixRuns.has(expandedRun)) return;
    const run = runs.find((r) => r.id === expandedRun);
    if (!run?.test_id || !run.root_causes?.length) return;

    loadedFixRuns.add(expandedRun);
    fetch(`${API_BASE_URL}/api/fixes/${run.test_id}`)
      .then((r) => r.json())
      .then((data) => {
        if (data.proposals?.length > 0) {
          setFixProposals((prev) => ({ ...prev, [run.id]: data.proposals }));
          setAllFixesStatus((prev) => ({ ...prev, [run.id]: 'done' }));
        }
      })
      .catch(() => {});
  }, [expandedRun, runs, loadedFixRuns]);

  async function handleGenerateAllFixes(run: CIRun) {
    if (!run.test_id) return;
    setAllFixesStatus((prev) => ({ ...prev, [run.id]: 'generating' }));
    try {
      const res = await fetch(`${API_BASE_URL}/api/fixes/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ test_id: run.test_id }),
      });
      const data = await res.json();
      if (data.proposals) {
        setFixProposals((prev) => ({ ...prev, [run.id]: data.proposals }));
      }
      setAllFixesStatus((prev) => ({ ...prev, [run.id]: 'done' }));
    } catch {
      setAllFixesStatus((prev) => ({ ...prev, [run.id]: 'idle' }));
    }
  }

  function findProposalForInsight(runId: string, rootCause: string, component: string): FixProposal | null {
    const proposals = fixProposals[runId] || [];
    return proposals.find(
      (p) => p.affected_component === component || p.issue_text === rootCause,
    ) ?? null;
  }

  function togglePersona(id: string) {
    setConfigPersonaIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  }

  function buildTargetsFromText(text: string) {
    const urls = text
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean);
    const validTargets: { id: string; url: string }[] = [];
    const invalid: string[] = [];

    for (const raw of urls) {
      if (raw.startsWith('/')) {
        invalid.push(raw);
        continue;
      }

      let normalized = raw;
      if (!/^https?:\/\//i.test(normalized)) {
        normalized = `https://${normalized}`;
      }

      try {
        const parsed = new URL(normalized);
        if (!['http:', 'https:'].includes(parsed.protocol)) {
          invalid.push(raw);
          continue;
        }
        validTargets.push({
          id: (globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random()}`).slice(0, 8),
          url: parsed.toString(),
        });
      } catch {
        invalid.push(raw);
      }
    }

    return { targets: validTargets, invalid };
  }

  async function handleSaveConfig() {
    if (!projectId) return;
    const { targets, invalid } = buildTargetsFromText(configTargetsText);
    if (invalid.length > 0) {
      setInvalidTargets(invalid);
      alert(`Invalid target URL(s): ${invalid.join(', ')}. Use full URLs (https://...) or move routes to Target path.`);
      return;
    }
    setSavingConfig(true);
    try {
      const updated = await updateProject(projectId, {
        target_path: configTargetPath,
        targets,
        enabled_persona_ids: configPersonaIds,
      });
      setProject(updated);
    } catch (err) {
      alert(`Failed to save config: ${err}`);
    } finally {
      setSavingConfig(false);
    }
  }

  async function handleTrigger() {
    const { targets, invalid } = buildTargetsFromText(configTargetsText);
    if (invalid.length > 0) {
      setInvalidTargets(invalid);
      alert(`Invalid target URL(s): ${invalid.join(', ')}. Use full URLs (https://...) or move routes to Target path.`);
      return;
    }
    setTriggering(true);
    try {
      await triggerCITest(projectId, triggerRef, {
        targets,
        enabled_persona_ids: configPersonaIds.length > 0 ? configPersonaIds : undefined,
      });
      await loadRuns();
    } catch (err) {
      alert(`Failed to trigger: ${err}`);
    } finally {
      setTriggering(false);
    }
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center">
        <div className="text-gray-400">Loading...</div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-950 text-white">
      {/* Header */}
      <header className="border-b border-gray-800 px-6 py-4 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <Link href="/projects" className="text-gray-400 hover:text-white">
            &larr; Projects
          </Link>
          <span className="text-gray-700">|</span>
          <h1 className="text-xl font-bold">{project?.name || 'Project'}</h1>
          <span className="text-sm text-gray-500">{project?.github_repo}</span>
        </div>
        <a href="/dashboard" className="text-gray-400 hover:text-white text-sm">
          Live Testing
        </a>
      </header>

      <main className="max-w-5xl mx-auto px-6 py-8">
        {/* Configuration */}
        <div className="mb-4 p-4 bg-gray-900 border border-gray-800 rounded-lg">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-gray-300">Run Configuration</h2>
            <button
              onClick={handleSaveConfig}
              disabled={savingConfig}
              className="px-3 py-1.5 bg-gray-700 hover:bg-gray-600 rounded text-sm disabled:opacity-50"
            >
              {savingConfig ? 'Saving...' : 'Save'}
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs text-gray-500 mb-1">Target path (e.g., /signup)</label>
              <input
                type="text"
                value={configTargetPath}
                onChange={(e) => setConfigTargetPath(e.target.value)}
                placeholder="/signup"
                className="w-full px-3 py-2 bg-gray-800 border border-gray-700 rounded text-sm text-white"
              />
              <p className="text-[11px] text-gray-600 mt-1">
                The route your app should open during CI tests.
              </p>
            </div>

            <div>
              <label className="block text-xs text-gray-500 mb-1">Targets (comma-separated URLs)</label>
              <input
                type="text"
                value={configTargetsText}
                onChange={(e) => {
                  const next = e.target.value;
                  const { invalid } = buildTargetsFromText(next);
                  setInvalidTargets(invalid);
                  setConfigTargetsText(next);
                }}
                placeholder="https://competitor.example.com, https://preview.example.com"
                className="w-full px-3 py-2 bg-gray-800 border border-gray-700 rounded text-sm text-white"
              />
              <p className="text-[11px] text-gray-600 mt-1">
                Leave blank to self-compare; use full URLs for competitors or previews.
              </p>
              {invalidTargets.length > 0 && (
                <p className="text-[11px] text-red-400 mt-1">
                  Invalid URL(s): {invalidTargets.join(', ')}. Use full URLs or move routes to Target path.
                </p>
              )}
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="block text-xs text-gray-500">Agents (personas)</label>
                {personasLoading && <span className="text-xs text-gray-500">Loading...</span>}
              </div>
              {personas.length === 0 ? (
                <p className="text-xs text-gray-600">No personas loaded. Saved IDs will still be used if set.</p>
              ) : (
                <div className="max-h-40 overflow-auto border border-gray-800 rounded-lg">
                  {personas.map((p) => (
                    <label
                      key={p.id}
                      className={`flex items-center gap-2 px-3 py-2 border-b border-gray-800 last:border-b-0 cursor-pointer hover:bg-gray-800/40 ${
                        p.enabled ? '' : 'opacity-60'
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={configPersonaIds.includes(p.id)}
                        onChange={() => togglePersona(p.id)}
                        className="accent-blue-600"
                      />
                      <span className="text-sm text-gray-200">{p.name}</span>
                      <span className="text-xs text-gray-500">({p.id})</span>
                    </label>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Trigger section */}
        <div className="flex items-center gap-3 mb-8 p-4 bg-gray-900 border border-gray-800 rounded-lg">
          <span className="text-sm text-gray-400">Manual trigger:</span>
          <div className="flex flex-col">
            <input
              type="text"
              value={triggerRef}
              onChange={(e) => {
                setTriggerRefTouched(true);
                setTriggerRef(e.target.value);
              }}
              placeholder="branch or SHA"
              list="project-branches"
              className="px-3 py-1.5 bg-gray-800 border border-gray-700 rounded text-sm text-white w-48"
            />
            {branches.length > 0 && (
              <datalist id="project-branches">
                {branches.map((branch) => (
                  <option key={branch.name} value={branch.name} />
                ))}
              </datalist>
            )}
            {branchesLoading && (
              <span className="text-[10px] text-gray-600 mt-1">Loading branches…</span>
            )}
            {branchesError && (
              <span className="text-[10px] text-red-400 mt-1">{branchesError}</span>
            )}
          </div>
          <button
            onClick={handleTrigger}
            disabled={triggering}
            className="px-4 py-1.5 bg-blue-600 hover:bg-blue-500 rounded text-sm font-medium disabled:opacity-50"
          >
            {triggering ? 'Triggering...' : 'Run Test'}
          </button>
        </div>

        {/* Pipeline history */}
        <h2 className="text-lg font-semibold mb-4">Pipeline History</h2>

        {runs.length === 0 ? (
          <div className="text-center py-12 text-gray-500">
            No CI runs yet. Push to your repo or trigger manually.
          </div>
        ) : (
          <div className="space-y-2">
            {runs.map((run) => (
              <div key={run.id} className="bg-gray-900 border border-gray-800 rounded-lg overflow-hidden">
                {/* Run header */}
                <button
                  onClick={() => setExpandedRun(expandedRun === run.id ? null : run.id)}
                  className="w-full px-4 py-3 flex items-center justify-between hover:bg-gray-800/50 transition"
                >
                  <div className="flex items-center gap-3">
                    <span className={`px-2 py-0.5 rounded text-xs font-mono ${STATUS_COLORS[run.status] || 'bg-gray-700 text-gray-400'}`}>
                      {STATUS_ICONS[run.status] || '?'} {run.status}
                    </span>
                    <span className="font-mono text-sm text-gray-300">
                      {run.github_sha?.slice(0, 8) || '—'}
                    </span>
                    <span className="text-sm text-gray-500">
                      {run.github_ref?.replace('refs/heads/', '').replace('refs/tags/', '') || '—'}
                    </span>
                    {run.github_event && (
                      <span className="text-xs text-gray-600 bg-gray-800 px-2 py-0.5 rounded">
                        {run.github_event}
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-4 text-sm">
                    {Object.values(run.target_results || {}).slice(0, 2).map((tr) => (
                      <span
                        key={tr.target_id}
                        className={scoreForTarget(tr) > 50 ? 'text-green-400' : 'text-red-400'}
                      >
                        {scoreForTarget(tr)}% {tr.target_name || 'Target'}
                      </span>
                    ))}
                    <span className="text-gray-600 text-xs">
                      {run.started_at ? new Date(run.started_at).toLocaleString() : ''}
                    </span>
                    <svg
                      className={`w-4 h-4 text-gray-500 transition ${expandedRun === run.id ? 'rotate-180' : ''}`}
                      fill="none" stroke="currentColor" viewBox="0 0 24 24"
                    >
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                    </svg>
                  </div>
                </button>

                {/* Expanded details */}
                {expandedRun === run.id && (
                  <div className="px-4 pb-4 border-t border-gray-800">
                    {/* Pipeline progress bar */}
                    <div className="flex items-center gap-1 my-3">
                      {['queued', 'cloning', 'building', 'testing', 'completed'].map((step) => {
                        const isActive = run.status === step;
                        const isPast = ['queued', 'cloning', 'building', 'serving', 'testing', 'completed']
                          .indexOf(run.status) >= ['queued', 'cloning', 'building', 'testing', 'completed'].indexOf(step);
                        const isFailed = run.status === 'failed';
                        return (
                          <div
                            key={step}
                            className={`flex-1 h-2 rounded-full ${
                              isFailed ? 'bg-red-500/30' :
                              isActive ? 'bg-blue-500 animate-pulse' :
                              isPast ? 'bg-green-500' : 'bg-gray-800'
                            }`}
                          />
                        );
                      })}
                    </div>
                    <div className="flex justify-between text-[10px] text-gray-600 font-mono mt-1 px-1">
                      {['queued', 'cloning', 'building', 'testing', 'completed'].map((step) => (
                        <span key={step}>{step}</span>
                      ))}
                    </div>

                    {/* Error message */}
                    {run.error_message && (
                      <div className="mt-2 p-2 bg-red-500/10 border border-red-500/30 rounded text-red-400 text-sm">
                        {run.error_message}
                      </div>
                    )}

                    {/* Completion rates */}
                    {Object.values(run.target_results || {}).length > 0 && (
                      <div className="mt-3 flex items-center gap-6 p-3 bg-gray-800/50 rounded-lg flex-wrap">
                        {Object.values(run.target_results || {}).map((tr) => (
                          <div key={tr.target_id}>
                            <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-1">
                              {tr.target_name || 'Target'}
                            </p>
                            <p className={`text-2xl font-mono font-bold ${scoreForTarget(tr) > 50 ? 'text-green-400' : 'text-red-400'}`}>
                              {scoreForTarget(tr)}%
                            </p>
                            {tr.delta_vs_control != null && (
                              <p className="text-[10px] text-gray-500">Δ {tr.delta_vs_control >= 0 ? '+' : ''}{tr.delta_vs_control.toFixed(1)}</p>
                            )}
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Agent results */}
                    {run.agent_results && run.agent_results.length > 0 && (
                      <div className="mt-3">
                        <h4 className="text-sm font-medium text-gray-400 mb-2">Agent Results:</h4>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                          {run.agent_results.map((agent, i) => (
                            <div key={i} className="p-3 bg-gray-800 border border-gray-700 rounded-lg">
                              <div className="flex items-center justify-between mb-1">
                                <span className="text-sm font-bold text-gray-200">{agent.persona}</span>
                                <span className={`text-[10px] font-mono ${agent.completed ? 'text-green-400' : 'text-red-400'}`}>
                                  {agent.completed ? 'COMPLETED' : 'QUIT'}
                                </span>
                              </div>
                              <p className="text-[10px] text-gray-500 font-mono truncate mb-1">{agent.site}</p>
                              <div className="flex items-center gap-3 text-[10px] font-mono text-gray-400">
                                <span>{agent.steps_taken} steps</span>
                                <span>metric: {agent.final_metric_value}/10</span>
                              </div>
                              {agent.issues_detected && agent.issues_detected.length > 0 && (
                                <div className="mt-2 space-y-0.5">
                                  {agent.issues_detected.slice(0, 2).map((issue, j) => (
                                    <p key={j} className="text-[10px] text-red-400/80 truncate">{issue}</p>
                                  ))}
                                  {agent.issues_detected.length > 2 && (
                                    <p className="text-[10px] text-gray-500">+{agent.issues_detected.length - 2} more</p>
                                  )}
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Root causes + Generate Fix */}
                    {run.root_causes && run.root_causes.length > 0 && (
                      <div className="mt-3">
                        <div className="flex items-center justify-between mb-3">
                          <h4 className="text-sm font-medium text-gray-400">
                            Issues Found ({run.root_causes.length})
                          </h4>
                          {run.test_id && (allFixesStatus[run.id] ?? 'idle') === 'idle' && (
                            <button
                              onClick={() => handleGenerateAllFixes(run)}
                              className="flex items-center gap-2 px-3 py-1.5 bg-blue-600/20 border border-blue-500/30 text-blue-400 text-xs font-mono font-bold rounded hover:bg-blue-600/30 transition-colors uppercase tracking-wider"
                            >
                              <span className="material-icons text-sm">auto_fix_high</span>
                              Generate All Fixes
                            </button>
                          )}
                          {(allFixesStatus[run.id]) === 'generating' && (
                            <span className="text-xs font-mono text-blue-400/60 flex items-center gap-2">
                              <span className="material-icons text-sm animate-spin">autorenew</span>
                              Generating fixes...
                            </span>
                          )}
                          {(allFixesStatus[run.id]) === 'done' && (fixProposals[run.id]?.length ?? 0) > 0 && (
                            <span className="text-xs font-mono text-green-400 flex items-center gap-2">
                              <span className="material-icons text-sm">check_circle</span>
                              {fixProposals[run.id].length} fix{fixProposals[run.id].length > 1 ? 'es' : ''} ready
                            </span>
                          )}
                        </div>
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                          {run.root_causes.map((rc, i) => (
                            <ActionableInsights
                              key={i}
                              rootCause={rc.root_cause}
                              team={rc.team}
                              severity={rc.severity}
                              affectedComponent={rc.affected_component}
                              suggestedFix={rc.suggested_fix}
                              occurrenceCount={rc.occurrence_count}
                              isRecurring={rc.is_recurring}
                              testId={run.test_id || ''}
                              fixProposal={findProposalForInsight(run.id, rc.root_cause, rc.affected_component)}
                            />
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Build log toggle */}
                    {run.build_log && (
                      <details className="mt-3">
                        <summary className="text-sm text-gray-500 cursor-pointer hover:text-gray-300">
                          Build log
                        </summary>
                        <pre className="mt-1 p-2 bg-gray-800 rounded text-xs text-gray-400 overflow-x-auto max-h-48">
                          {run.build_log}
                        </pre>
                      </details>
                    )}

                    {/* View full results link */}
                    {run.test_id && (run.status === 'completed' || run.status === 'testing') && (
                      <a
                        href={`/history?run=${run.test_id}`}
                        className="mt-4 inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-500 rounded text-sm font-medium transition"
                      >
                        View Full Results
                        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 7l5 5m0 0l-5 5m5-5H6" />
                        </svg>
                      </a>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
