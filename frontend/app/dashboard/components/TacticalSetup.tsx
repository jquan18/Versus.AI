'use client';

import React from 'react';
import PanelCard from './PanelCard';
import { NETWORK_PROFILES, DEVICE_PROFILES, LOCALE_PROFILES } from '../../lib/constants';
import type { NetworkProfile, DeviceProfile, TestTarget, Project } from '../../lib/types';

interface TacticalSetupProps {
  runMode: 'live' | 'ci';
  onRunModeChange: (mode: 'live' | 'ci') => void;
  projects?: Project[];
  projectsLoading?: boolean;
  projectsError?: string | null;
  selectedProjectId?: string | null;
  onSelectProjectId?: (id: string | null) => void;
  ciRef?: string;
  onCiRefChange?: (ref: string) => void;
  ciRepoUrl?: string;
  onCiRepoUrlChange?: (url: string) => void;
  ciTargetPaths?: string[];
  onCiTargetPathsChange?: (paths: string[]) => void;
  targets: TestTarget[];
  onTargetsChange: (targets: TestTarget[]) => void;
  controlTargetId: string | null;
  onControlTargetIdChange: (id: string | null) => void;
  networkProfile: NetworkProfile;
  onNetworkProfileChange: (profile: NetworkProfile) => void;
  deviceProfile: DeviceProfile;
  onDeviceProfileChange: (profile: DeviceProfile) => void;
  aiInstruction: string;
  onAiInstructionChange: (instruction: string) => void;
  locale?: string;
  onLocaleChange?: (locale: string) => void;
  disabled?: boolean;
}

export default function TacticalSetup({
  runMode,
  onRunModeChange,
  projects = [],
  projectsLoading = false,
  projectsError = null,
  selectedProjectId = null,
  onSelectProjectId,
  ciRef = 'master',
  onCiRefChange,
  ciRepoUrl = '',
  onCiRepoUrlChange,
  ciTargetPaths = [],
  onCiTargetPathsChange,
  targets,
  onTargetsChange,
  controlTargetId,
  onControlTargetIdChange,
  networkProfile,
  onNetworkProfileChange,
  deviceProfile,
  onDeviceProfileChange,
  aiInstruction,
  onAiInstructionChange,
  locale = 'en-US',
  onLocaleChange,
  disabled = false,
}: TacticalSetupProps) {
  const isCiMode = runMode === 'ci';
  const interactionDisabled = disabled || isCiMode;
  const selectedProject = projects.find((p) => p.id === selectedProjectId) || null;
  const targetSummary = selectedProject?.targets?.length
    ? selectedProject.targets
      .map((t) => t.name || t.url || 'Target')
      .join(', ')
    : 'self';
  const personaSummary = selectedProject?.enabled_persona_ids?.length
    ? `${selectedProject.enabled_persona_ids.length} agents`
    : 'server defaults';

  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
  const createTarget = (): TestTarget => ({
    id: (globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random()}`).slice(0, 8),
    url: '',
    name: '',
    type: 'url',
  });

  const updateTarget = (id: string, patch: Partial<TestTarget>) => {
    onTargetsChange(targets.map((t) => (t.id === id ? { ...t, ...patch } : t)));
  };

  const setControl = (id: string | null) => {
    onControlTargetIdChange(id);
    onTargetsChange(targets.map((t) => ({ ...t, is_control: id === t.id })));
  };

  const removeTarget = (id: string) => {
    const next = targets.filter((t) => t.id !== id);
    onTargetsChange(next);
    if (controlTargetId === id) {
      onControlTargetIdChange(null);
    }
  };

  const sectionLabelClass = 'text-[10px] font-mono uppercase tracking-[0.2em] text-text-faint';
  const controlLabel = targets.find((target) => target.id === controlTargetId)?.name?.trim() || 'None';
  const readyCount = targets.filter((target) => target.url.trim().length > 0).length;
  const inputBaseClass =
    'w-full rounded-lg border border-slate-700/80 bg-surface-darker/85 px-3 py-2 text-sm text-white placeholder:text-text-faint/50 transition-all focus:border-primary/70 focus:outline-none focus:shadow-[0_0_0_3px_rgba(13,166,242,0.14)] disabled:opacity-50';
  const selectBaseClass =
    'w-full rounded-lg border border-slate-700/80 bg-surface-darker/85 px-3 py-2 text-sm text-white transition-all focus:border-primary/70 focus:outline-none focus:shadow-[0_0_0_3px_rgba(13,166,242,0.14)] appearance-none cursor-pointer disabled:opacity-50';

  return (
    <PanelCard
      title="Tactical Setup"
      icon="tune"
      className="relative overflow-hidden border-primary/30 bg-gradient-to-b from-surface-dark via-surface-dark/90 to-surface-dark/80 shadow-[0_18px_45px_rgba(4,12,20,0.45)]"
    >
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-6 top-0 h-28 rounded-full bg-primary/10 blur-3xl"
      />

      <div className="relative space-y-5 max-h-[72vh] overflow-y-auto pr-2">
        {/* Run Mode Toggle */}
        <div className="space-y-2">
          <label className={sectionLabelClass}>Run Mode</label>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => onRunModeChange('live')}
              disabled={disabled}
              className={`flex-1 px-3 py-2 rounded-lg border text-xs font-mono uppercase tracking-wider transition ${runMode === 'live'
                ? 'bg-primary/20 border-primary/50 text-primary'
                : 'bg-surface-darker border-slate-700 text-text-faint hover:border-slate-500'
                }`}
            >
              Live URL
            </button>
            <button
              type="button"
              onClick={() => onRunModeChange('ci')}
              disabled={disabled}
              className={`flex-1 px-3 py-2 rounded-lg border text-xs font-mono uppercase tracking-wider transition ${runMode === 'ci'
                ? 'bg-primary/20 border-primary/50 text-primary'
                : 'bg-surface-darker border-slate-700 text-text-faint hover:border-slate-500'
                }`}
            >
              CI Build
            </button>
          </div>
        </div>

        {/* Stat badges (live mode) */}
        {!isCiMode && (
          <div className="grid grid-cols-3 gap-2">
            <div className="rounded-lg border border-primary/15 bg-surface-darker/80 px-2 py-2 text-center">
              <div className="text-[9px] font-mono uppercase tracking-widest text-text-faint">Targets</div>
              <div className="text-sm font-semibold text-white">{targets.length}</div>
            </div>
            <div className="rounded-lg border border-primary/15 bg-surface-darker/80 px-2 py-2 text-center">
              <div className="text-[9px] font-mono uppercase tracking-widest text-text-faint">Ready</div>
              <div className="text-sm font-semibold text-success">{readyCount}</div>
            </div>
            <div className="rounded-lg border border-primary/15 bg-surface-darker/80 px-2 py-2 text-center">
              <div className="text-[9px] font-mono uppercase tracking-widest text-text-faint">Control</div>
              <div className="truncate px-1 text-sm font-semibold text-primary">{controlLabel}</div>
            </div>
          </div>
        )}

        <div className="space-y-3">
          {/* Live mode: target cards */}
          {!isCiMode && (
            <>
              {targets.map((target, idx) => {
                const label = target.name?.trim() || `Target ${alphabet[idx] || idx + 1}`;
                const hasValue = target.url.trim().length > 0;
                const isControl = controlTargetId === target.id;

                return (
                  <div
                    key={target.id}
                    className={`space-y-3 rounded-xl border p-3 transition-all ${isControl
                        ? 'border-primary/60 bg-primary/10 shadow-glow-sm'
                        : 'border-slate-800 bg-surface-dark/65 hover:border-primary/35'
                      }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex min-w-0 items-center gap-2">
                        <span
                          className={`inline-flex h-6 min-w-6 items-center justify-center rounded-md border px-1 text-[10px] font-mono font-bold uppercase tracking-widest ${isControl
                              ? 'border-primary/40 bg-primary/15 text-primary'
                              : 'border-slate-700 bg-surface-darker text-text-muted'
                            }`}
                        >
                          {alphabet[idx] || idx + 1}
                        </span>
                        <label className="truncate text-[10px] font-mono uppercase tracking-[0.22em] text-text-secondary">
                          {label}
                        </label>
                      </div>

                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => setControl(isControl ? null : target.id)}
                          disabled={disabled}
                          className={`inline-flex items-center gap-1 rounded-full border px-2 py-1 text-[9px] font-mono font-bold uppercase tracking-wider transition-colors disabled:opacity-40 ${isControl
                              ? 'border-primary/50 bg-primary/15 text-primary'
                              : 'border-slate-700 text-text-muted hover:border-primary/40 hover:text-primary'
                            }`}
                        >
                          <span className="material-icons text-[12px]">
                            {isControl ? 'radio_button_checked' : 'radio_button_unchecked'}
                          </span>
                          Control
                        </button>

                        <button
                          type="button"
                          onClick={() => removeTarget(target.id)}
                          disabled={disabled || targets.length <= 1}
                          className="rounded-full border border-danger/30 bg-danger/10 px-2 py-1 text-[9px] font-mono font-bold uppercase tracking-wider text-danger transition-colors hover:border-danger hover:text-white disabled:opacity-40"
                        >
                          Remove
                        </button>

                        <span
                          className={`rounded-full border px-2 py-1 text-[9px] font-mono font-bold uppercase tracking-wider ${hasValue
                              ? 'border-success/30 bg-success/10 text-success'
                              : 'border-warning/30 bg-warning/10 text-warning'
                            }`}
                        >
                          {hasValue ? 'Verified' : 'Pending'}
                        </span>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 gap-2">
                      <input
                        type="text"
                        value={target.name || ''}
                        onChange={(e) => updateTarget(target.id, { name: e.target.value })}
                        disabled={disabled}
                        placeholder={`Name (${label})`}
                        className={`${inputBaseClass} font-mono`}
                      />

                      <div className="flex gap-2">
                        <div className="relative w-32 shrink-0">
                          <select
                            value={target.type || 'url'}
                            onChange={(e) => updateTarget(target.id, { type: e.target.value as 'url' | 'branch' })}
                            disabled={disabled}
                            className={selectBaseClass}
                          >
                            <option value="url">URL</option>
                            <option value="branch">Branch</option>
                          </select>
                          <span className="material-icons pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 text-sm text-text-faint">
                            expand_more
                          </span>
                        </div>

                        <input
                          type="url"
                          value={target.url}
                          onChange={(e) => updateTarget(target.id, { url: e.target.value })}
                          disabled={disabled}
                          placeholder="https://example.com"
                          className={`${inputBaseClass} flex-1 font-mono`}
                        />
                      </div>

                      {target.type === 'branch' && (
                        <input
                          type="text"
                          value={target.branch || ''}
                          onChange={(e) => updateTarget(target.id, { branch: e.target.value })}
                          disabled={disabled}
                          placeholder="Branch name (e.g., feature/signup-flow)"
                          className={`${inputBaseClass} font-mono`}
                        />
                      )}
                    </div>
                  </div>
                );
              })}

              <button
                type="button"
                onClick={() => onTargetsChange([...targets, createTarget()])}
                disabled={disabled}
                className="group inline-flex w-full items-center justify-center gap-2 rounded-lg border border-primary/40 bg-primary/10 px-4 py-2.5 text-[11px] font-mono font-bold uppercase tracking-[0.22em] text-primary transition-all hover:border-primary hover:bg-primary/20 hover:text-white disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <span className="material-icons text-sm transition-transform group-hover:rotate-90">add</span>
                Add Target
              </button>

              <button
                type="button"
                onClick={() => setControl(null)}
                disabled={disabled || !controlTargetId}
                className="inline-flex w-full items-center justify-center rounded-lg border border-slate-700/90 bg-surface-darker/75 px-4 py-2 text-[10px] font-mono uppercase tracking-[0.2em] text-text-muted transition-all hover:border-slate-500 hover:text-white disabled:opacity-40"
              >
                Clear Control
              </button>
            </>
          )}

          {/* CI mode: project selection or new project */}
          {isCiMode && (
            <div className="space-y-3">
              <div className="space-y-2">
                <label className={sectionLabelClass}>Project</label>
                {projectsLoading ? (
                  <div className="px-3 py-2 rounded-lg bg-surface-darker/85 border border-slate-700/80 text-xs text-text-muted">
                    Loading projects...
                  </div>
                ) : (
                  <div className="relative">
                    <select
                      value={selectedProjectId || 'new'}
                      onChange={(e) => {
                        const val = e.target.value;
                        if (val === 'new') {
                          onSelectProjectId?.(null);
                        } else {
                          onSelectProjectId?.(val);
                        }
                      }}
                      disabled={disabled}
                      className={selectBaseClass}
                    >
                      <option value="new">+ New Project</option>
                      {projects.map((project) => (
                        <option key={project.id} value={project.id}>
                          {project.name || project.github_repo}
                        </option>
                      ))}
                    </select>
                    <span className="material-icons pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-sm text-text-faint">
                      expand_more
                    </span>
                  </div>
                )}
                {projectsError && (
                  <p className="text-[10px] font-mono text-danger">
                    {projectsError}
                  </p>
                )}
              </div>

              {/* Show new project form when no project selected */}
              {!selectedProjectId && (
                <div className="space-y-3 rounded-xl border border-slate-800 bg-surface-dark/65 p-3">
                  <div className="space-y-2">
                    <label className="text-[10px] font-mono uppercase tracking-[0.2em] text-text-secondary">
                      Repository URL
                    </label>
                    <input
                      type="text"
                      value={ciRepoUrl}
                      onChange={(e) => onCiRepoUrlChange?.(e.target.value)}
                      disabled={disabled}
                      placeholder="owner/repo or https://github.com/owner/repo"
                      className={`${inputBaseClass} font-mono`}
                    />
                  </div>
                </div>
              )}

              {/* Show project summary when existing project selected */}
              {selectedProject && (
                <div className="rounded-xl border border-slate-800 bg-surface-dark/65 p-3 space-y-2">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-xs font-mono text-white">
                        {selectedProject.name || 'Project'}
                      </p>
                      <p className="text-[10px] text-text-faint">
                        {selectedProject.github_repo}
                      </p>
                    </div>
                    <a
                      href={`/projects/${selectedProject.id}`}
                      className="text-[10px] font-mono text-primary hover:underline"
                    >
                      Edit
                    </a>
                  </div>
                </div>
              )}

              {/* Target Paths editor (for both new and existing projects) */}
              <div className="space-y-2">
                <label className="text-[10px] font-mono uppercase tracking-[0.2em] text-text-secondary">
                  Target Paths
                  {selectedProject && (
                    <span className="ml-2 text-[9px] text-text-faint normal-case">
                      (override for this run)
                    </span>
                  )}
                </label>
                {ciTargetPaths.map((path, idx) => (
                  <div key={idx} className="flex gap-2">
                    <input
                      type="text"
                      value={path}
                      onChange={(e) => {
                        const newPaths = [...ciTargetPaths];
                        newPaths[idx] = e.target.value;
                        onCiTargetPathsChange?.(newPaths);
                      }}
                      disabled={disabled}
                      placeholder="/signin"
                      className={`${inputBaseClass} flex-1 font-mono`}
                    />
                    <button
                      type="button"
                      onClick={() => {
                        const newPaths = ciTargetPaths.filter((_, i) => i !== idx);
                        onCiTargetPathsChange?.(newPaths);
                      }}
                      disabled={disabled}
                      className="inline-flex items-center justify-center rounded-lg border border-slate-700/90 bg-surface-darker/75 px-3 text-xs text-text-muted transition hover:border-danger hover:text-danger disabled:opacity-40"
                    >
                      <span className="material-icons text-sm">close</span>
                    </button>
                  </div>
                ))}
                <button
                  type="button"
                  onClick={() => onCiTargetPathsChange?.([...ciTargetPaths, '/'])}
                  disabled={disabled}
                  className="group inline-flex w-full items-center justify-center gap-2 rounded-lg border border-primary/40 bg-primary/10 px-3 py-2 text-[10px] font-mono font-bold uppercase tracking-[0.2em] text-primary transition-all hover:border-primary hover:bg-primary/20 hover:text-white disabled:opacity-50"
                >
                  <span className="material-icons text-sm transition-transform group-hover:rotate-90">add</span>
                  Add Path
                </button>
              </div>

              <div className="space-y-2">
                <label className={sectionLabelClass}>Git Ref</label>
                <input
                  type="text"
                  value={ciRef}
                  onChange={(e) => onCiRefChange?.(e.target.value)}
                  disabled={disabled}
                  placeholder="master"
                  className={`${inputBaseClass} font-mono`}
                />
              </div>
            </div>
          )}
        </div>

        <div className="h-px bg-gradient-to-r from-transparent via-primary/30 to-transparent" />

        <div className="space-y-2">
          <label className={sectionLabelClass}>Network Profile</label>
          <div className="relative">
            <select
              value={networkProfile}
              onChange={(e) => onNetworkProfileChange(e.target.value as NetworkProfile)}
              disabled={interactionDisabled}
              className={selectBaseClass}
            >
              {NETWORK_PROFILES.map((p) => (
                <option key={p.value} value={p.value}>
                  {p.label} — {p.description}
                </option>
              ))}
            </select>
            <span className="material-icons pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-sm text-text-faint">
              expand_more
            </span>
          </div>
        </div>

        <div className="space-y-2">
          <label className={sectionLabelClass}>Device Emulation</label>
          <div className="relative">
            <select
              value={deviceProfile}
              onChange={(e) => onDeviceProfileChange(e.target.value as DeviceProfile)}
              disabled={interactionDisabled}
              className={selectBaseClass}
            >
              {DEVICE_PROFILES.map((d) => (
                <option key={d.value} value={d.value}>
                  {d.label} — {d.description}
                </option>
              ))}
            </select>
            <span className="material-icons pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-sm text-text-faint">
              expand_more
            </span>
          </div>
        </div>

        <div className="space-y-2">
          <label className={sectionLabelClass}>Locale / Language</label>
          <div className="relative">
            <select
              value={locale}
              onChange={(e) => onLocaleChange?.(e.target.value)}
              disabled={interactionDisabled}
              className={selectBaseClass}
            >
              {LOCALE_PROFILES.map((l) => (
                <option key={l.value} value={l.value}>
                  {l.label} — {l.description}
                </option>
              ))}
            </select>
            <span className="material-icons pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-sm text-text-faint">
              expand_more
            </span>
          </div>
        </div>

        <div className="h-px bg-gradient-to-r from-transparent via-primary/30 to-transparent" />

        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className={sectionLabelClass}>AI Task Instruction</label>
            <div className="flex flex-wrap gap-1.5">
              {[
                { label: 'Signup Flow', text: 'Go to /signup. Create account with valid credentials. Verify success.' },
                { label: 'Checkout Stress', text: 'Add random item to cart. Proceed to checkout. Trigger 3 validation errors then fix.' },
                { label: 'Exploratory', text: 'Browse homepage for 2 minutes. Click 5 random links. Report dead ends.' },
              ].map((template) => (
                <button
                  key={template.label}
                  type="button"
                  onClick={() => !interactionDisabled && onAiInstructionChange(template.text)}
                  disabled={interactionDisabled}
                  className="rounded-full border border-primary/30 bg-primary/10 px-2 py-1 text-[9px] font-mono uppercase tracking-wider text-primary transition-colors hover:border-primary hover:text-white disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {template.label}
                </button>
              ))}
            </div>
          </div>
          <textarea
            value={aiInstruction}
            onChange={(e) => onAiInstructionChange(e.target.value)}
            disabled={interactionDisabled}
            placeholder="e.g., Navigate to the sign-up page and complete registration..."
            className={`${inputBaseClass} h-24 resize-none font-mono`}
          />
        </div>

        <div className="grid grid-cols-3 gap-2 border-t border-primary/10 pt-2">
          <div className="rounded-lg border border-primary/15 bg-surface-darker/75 px-2 py-2 text-center">
            <div className="text-[9px] font-mono uppercase tracking-widest text-text-faint">Est. Bandwidth</div>
            <div className="text-xs font-mono text-text-secondary">4 Mbps</div>
          </div>
          <div className="rounded-lg border border-primary/15 bg-surface-darker/75 px-2 py-2 text-center">
            <div className="text-[9px] font-mono uppercase tracking-widest text-text-faint">Proxy Region</div>
            <div className="text-xs font-mono text-text-secondary">US-East</div>
          </div>
          <div className="rounded-lg border border-primary/15 bg-surface-darker/75 px-2 py-2 text-center">
            <div className="text-[9px] font-mono uppercase tracking-widest text-text-faint">Tunnel</div>
            <div className="text-xs font-mono text-success">Secure</div>
          </div>
        </div>
      </div>
    </PanelCard>
  );
}
