'use client';

import { useEffect, useState } from 'react';
import type { Project } from '../../lib/types';
import { getProjects } from '../../lib/api';

interface ProjectSelectorProps {
  selectedProjectId: string | null;
  onSelect: (projectId: string | null) => void;
}

export default function ProjectSelector({ selectedProjectId, onSelect }: ProjectSelectorProps) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const data = await getProjects();
        setProjects(data);
      } catch {
        // Not authenticated or no projects
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const selected = projects.find((p) => p.id === selectedProjectId);

  if (loading) {
    return (
      <div className="px-3 py-1.5 rounded-lg bg-surface-dark/60 border border-primary/10 text-xs text-text-muted">
        Loading...
      </div>
    );
  }

  if (projects.length === 0) {
    return (
      <a
        href="/projects"
        className="px-3 py-1.5 rounded-lg bg-surface-dark/60 border border-primary/10 text-xs text-text-muted hover:text-primary hover:border-primary/30 transition-colors"
      >
        Connect Repo
      </a>
    );
  }

  return (
    <div className="relative">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-surface-dark/60 border border-primary/10 hover:border-primary/30 transition-colors text-sm"
      >
        <span className="material-icons text-primary text-sm">folder</span>
        <span className="text-text-secondary max-w-[160px] truncate">
          {selected ? selected.name || selected.github_repo : 'Live Test'}
        </span>
        <svg
          className={`w-3 h-3 text-text-muted transition ${open ? 'rotate-180' : ''}`}
          fill="none"
          stroke="currentColor"
          viewBox="0 0 24 24"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {open && (
        <>
          <div className="fixed inset-0 z-40" onClick={() => setOpen(false)} />
          <div className="absolute top-full left-0 mt-1 z-50 w-64 bg-surface-darker border border-primary/20 rounded-lg shadow-xl overflow-hidden">
            {/* Live test mode */}
            <button
              onClick={() => {
                onSelect(null);
                setOpen(false);
              }}
              className={`w-full px-3 py-2 flex items-center gap-2 text-sm hover:bg-primary/10 transition ${
                !selectedProjectId ? 'text-primary bg-primary/5' : 'text-text-secondary'
              }`}
            >
              <span className="material-icons text-sm">play_circle</span>
              Live Testing
            </button>

            <div className="h-px bg-primary/10" />

            {/* Project list */}
            {projects.map((project) => (
              <button
                key={project.id}
                onClick={() => {
                  onSelect(project.id);
                  setOpen(false);
                }}
                className={`w-full px-3 py-2 flex items-center gap-2 text-sm hover:bg-primary/10 transition ${
                  selectedProjectId === project.id
                    ? 'text-primary bg-primary/5'
                    : 'text-text-secondary'
                }`}
              >
                <span className="material-icons text-sm">folder</span>
                <div className="flex flex-col items-start min-w-0">
                  <span className="truncate w-full">{project.name || project.github_repo}</span>
                  <span className="text-[10px] text-text-faint truncate w-full">
                    {project.github_repo}
                  </span>
                </div>
              </button>
            ))}

            <div className="h-px bg-primary/10" />

            {/* Manage projects */}
            <a
              href="/projects"
              className="w-full px-3 py-2 flex items-center gap-2 text-xs text-text-muted hover:text-primary hover:bg-primary/10 transition"
            >
              <span className="material-icons text-sm">settings</span>
              Manage Projects
            </a>
          </div>
        </>
      )}
    </div>
  );
}
