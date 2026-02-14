'use client';

import { useEffect, useState } from 'react';
import Image from 'next/image';
import { API_BASE_URL } from '../lib/constants';
import type { Project, UserInfo, Persona } from '../lib/types';
import { getProjects, getCurrentUser, createProject, fetchPersonas } from '../lib/api';

export default function ProjectsPage() {
  const [user, setUser] = useState<UserInfo | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [newRepo, setNewRepo] = useState('');
  const [newPath, setNewPath] = useState('/signup');
  const [newTargetsText, setNewTargetsText] = useState('');
  const [personas, setPersonas] = useState<Persona[]>([]);
  const [personasLoading, setPersonasLoading] = useState(false);
  const [selectedPersonaIds, setSelectedPersonaIds] = useState<string[]>([]);
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    loadData();
  }, []);

  useEffect(() => {
    if (!showCreate) return;

    let cancelled = false;
    async function loadPersonas() {
      setPersonasLoading(true);
      try {
        const p = await fetchPersonas();
        if (cancelled) return;
        setPersonas(p);

        // Default to all enabled personas (user can uncheck as needed)
        const enabledIds = p.filter((x) => x.enabled).map((x) => x.id);
        setSelectedPersonaIds((prev) => (prev.length > 0 ? prev : enabledIds));
      } catch {
        // If personas can't be fetched, keep UI usable (no selection)
        if (!cancelled) setPersonas([]);
      } finally {
        if (!cancelled) setPersonasLoading(false);
      }
    }

    loadPersonas();
    return () => {
      cancelled = true;
    };
  }, [showCreate]);

  function togglePersona(id: string) {
    setSelectedPersonaIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  }

  async function loadData() {
    try {
      const u = await getCurrentUser();
      setUser(u);
      const p = await getProjects();
      setProjects(p);
    } catch {
      // Not authenticated
      setUser(null);
    } finally {
      setLoading(false);
    }
  }

  async function handleCreate() {
    if (!newRepo) return;
    setCreating(true);
    try {
      const targetUrls = newTargetsText
        .split(',')
        .map((u) => u.trim())
        .filter(Boolean);
      const targets = targetUrls.map((url) => ({
        id: (globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random()}`).slice(0, 8),
        url,
      }));

      const project = await createProject({
        github_repo: newRepo,
        target_path: newPath,
        targets: targets.length > 0 ? targets : undefined,
        enabled_persona_ids: selectedPersonaIds.length > 0 ? selectedPersonaIds : undefined,
      });
      setProjects([project, ...projects]);
      setShowCreate(false);
      setNewRepo('');
      setNewTargetsText('');
      setSelectedPersonaIds([]);
    } catch (err) {
      alert(`Failed to create project: ${err}`);
    } finally {
      setCreating(false);
    }
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center">
        <div className="text-gray-400 text-lg">Loading...</div>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="min-h-screen bg-gray-950 flex flex-col items-center justify-center gap-6">
        <h1 className="text-3xl font-bold text-white">Versus.AI</h1>
        <p className="text-gray-400">CI/CD UX Testing Platform</p>
        <a
          href={`${API_BASE_URL}/api/auth/github`}
          className="px-6 py-3 bg-white text-black rounded-lg font-medium hover:bg-gray-200 transition flex items-center gap-2"
        >
          <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
            <path d="M12 0C5.374 0 0 5.373 0 12c0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.033-1.416-4.033-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.381 1.236-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.322 3.301 1.23A11.509 11.509 0 0112 5.803c1.02.005 2.047.138 3.006.404 2.291-1.552 3.297-1.23 3.297-1.23.653 1.653.242 2.874.118 3.176.77.84 1.235 1.911 1.235 3.221 0 4.609-2.807 5.624-5.479 5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576C20.566 21.797 24 17.3 24 12c0-6.627-5.373-12-12-12z" />
          </svg>
          Sign in with GitHub
        </a>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-950 text-white">
      {/* Header */}
      <header className="border-b border-gray-800 px-6 py-4 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <h1 className="text-xl font-bold">Versus.AI</h1>
          <span className="text-gray-500">|</span>
          <span className="text-gray-400">Projects</span>
        </div>
        <div className="flex items-center gap-4">
          <a href="/dashboard" className="text-gray-400 hover:text-white text-sm">
            Live Testing
          </a>
          {user.github_avatar_url && (
            <Image
              src={user.github_avatar_url}
              alt=""
              width={32}
              height={32}
              className="w-8 h-8 rounded-full"
            />
          )}
          <span className="text-sm text-gray-400">{user.github_username}</span>
        </div>
      </header>

      {/* Content */}
      <main className="max-w-4xl mx-auto px-6 py-8">
        <div className="flex items-center justify-between mb-8">
          <h2 className="text-2xl font-semibold">Connected Repositories</h2>
          <button
            onClick={() => setShowCreate(true)}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-500 rounded-lg text-sm font-medium transition"
          >
            Connect Repo
          </button>
        </div>

        {/* Create modal */}
        {showCreate && (
          <div className="mb-6 p-4 bg-gray-900 border border-gray-700 rounded-lg">
            <h3 className="text-lg font-medium mb-3">Connect a GitHub Repository</h3>
            <div className="flex flex-col gap-3">
              <input
                type="text"
                placeholder="owner/repo"
                value={newRepo}
                onChange={(e) => setNewRepo(e.target.value)}
                className="px-3 py-2 bg-gray-800 border border-gray-700 rounded text-white"
              />
              <input
                type="text"
                placeholder="Target path (e.g., /signup)"
                value={newPath}
                onChange={(e) => setNewPath(e.target.value)}
                className="px-3 py-2 bg-gray-800 border border-gray-700 rounded text-white"
              />

              <input
                type="text"
                placeholder="Additional targets (comma-separated URLs)"
                value={newTargetsText}
                onChange={(e) => setNewTargetsText(e.target.value)}
                className="px-3 py-2 bg-gray-800 border border-gray-700 rounded text-white"
              />
              <p className="text-xs text-gray-500 -mt-1">
                Leave blank to self-compare (only your app). Add competitors or branch previews as needed.
              </p>

              <div className="mt-1">
                <div className="flex items-center justify-between mb-2">
                  <p className="text-sm text-gray-300">Agents (personas)</p>
                  {personasLoading && <span className="text-xs text-gray-500">Loading...</span>}
                </div>

                {personas.length === 0 ? (
                  <p className="text-xs text-gray-500">No personas loaded. Project will use server defaults.</p>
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
                          checked={selectedPersonaIds.includes(p.id)}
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

              <div className="flex gap-2">
                <button
                  onClick={handleCreate}
                  disabled={creating || !newRepo}
                  className="px-4 py-2 bg-green-600 hover:bg-green-500 rounded text-sm font-medium disabled:opacity-50"
                >
                  {creating ? 'Connecting...' : 'Connect'}
                </button>
                <button
                  onClick={() => setShowCreate(false)}
                  className="px-4 py-2 bg-gray-700 hover:bg-gray-600 rounded text-sm"
                >
                  Cancel
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Project list */}
        {projects.length === 0 ? (
          <div className="text-center py-16 text-gray-500">
            <p className="text-lg mb-2">No projects connected yet</p>
            <p className="text-sm">Click &quot;Connect Repo&quot; to get started with CI/CD testing</p>
          </div>
        ) : (
          <div className="space-y-3">
            {projects.map((project) => (
              <a
                key={project.id}
                href={`/projects/${project.id}`}
                className="block p-4 bg-gray-900 border border-gray-800 rounded-lg hover:border-gray-600 transition"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="font-medium text-lg">{project.name}</h3>
                    <p className="text-sm text-gray-400">{project.github_repo}</p>
                    <p className="text-xs text-gray-500 mt-1">
                      Agents: {(project.enabled_persona_ids?.length ?? 0) || 'default'}
                      {project.targets && project.targets.length > 0
                        ? ` • Targets: ${project.targets.length}`
                        : ' • Compare: self'}
                    </p>
                  </div>
                  <div className="flex items-center gap-3 text-sm text-gray-500">
                    <span>Path: {project.target_path}</span>
                    <span className="text-gray-700">|</span>
                    <span>
                      {[
                        project.trigger_on_push && 'push',
                        project.trigger_on_pr && 'PR',
                        project.trigger_on_release && 'release',
                      ]
                        .filter(Boolean)
                        .join(', ')}
                    </span>
                    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                    </svg>
                  </div>
                </div>
              </a>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
