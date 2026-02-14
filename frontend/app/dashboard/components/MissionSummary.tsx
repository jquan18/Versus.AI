'use client';

import React from 'react';
import type { Persona, TestTarget, Project } from '../../lib/types';
import PanelCard from './PanelCard';
import PersonaIcon from './PersonaIcon';

interface MissionSummaryProps {
  runMode: 'live' | 'ci';
  project?: Project | null;
  ciRef?: string;
  targets: TestTarget[];
  networkProfile: string;
  deviceProfile: string;
  enabledPersonas: Persona[];
  onStartTest: () => void;
  canStart: boolean;
  disabled?: boolean;
}

function ConfigItem({ label, value, ok }: { label: string; value: string; ok: boolean }) {
  return (
    <div className="flex items-center gap-2">
      <span className={`material-icons text-sm ${ok ? 'text-success' : 'text-text-faint/40'}`}>
        {ok ? 'check_circle' : 'remove_circle'}
      </span>
      <div className="flex-1 min-w-0">
        <span className="text-[10px] font-mono uppercase tracking-widest text-text-faint block">
          {label}
        </span>
        <span className="text-xs text-text-secondary truncate block">
          {value || 'Not configured'}
        </span>
      </div>
    </div>
  );
}

export default function MissionSummary({
  runMode,
  project = null,
  ciRef = 'master',
  targets,
  networkProfile,
  deviceProfile,
  enabledPersonas,
  onStartTest,
  canStart,
  disabled = false,
}: MissionSummaryProps) {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
  const isCiMode = runMode === 'ci';
  const projectTargetSummary = project?.targets?.length
    ? project.targets.map((t) => t.name || t.url || 'Target').join(', ')
    : 'self';
  const personaSummary = project?.enabled_persona_ids?.length
    ? `${project.enabled_persona_ids.length} agents`
    : 'server defaults';

  return (
    <PanelCard title="Mission Summary" icon="assessment">
      <div className="space-y-4">
        {/* Configuration recap */}
        <div className="space-y-3">
          {isCiMode ? (
            <>
              <ConfigItem
                label="Project"
                value={project?.name || project?.github_repo || 'Select a project'}
                ok={!!project}
              />
              <ConfigItem
                label="Repo"
                value={project?.github_repo || 'Not configured'}
                ok={!!project?.github_repo}
              />
              <ConfigItem
                label="Target Path"
                value={project?.target_path || '/'}
                ok={!!project}
              />
              <ConfigItem
                label="Targets"
                value={projectTargetSummary}
                ok={!!project}
              />
              <ConfigItem
                label="Personas"
                value={personaSummary}
                ok={!!project}
              />
              <ConfigItem
                label="Git Ref"
                value={ciRef || 'master'}
                ok={!!ciRef?.trim()}
              />
            </>
          ) : (
            <>
              {targets.map((target, idx) => {
                const label = target.name?.trim() || `Target ${alphabet[idx] || idx + 1}`;
                return (
                  <ConfigItem
                    key={target.id}
                    label={label}
                    value={target.url}
                    ok={!!target.url.trim()}
                  />
                );
              })}
              <ConfigItem label="Network Profile" value={networkProfile} ok={true} />
              <ConfigItem label="Device Profile" value={deviceProfile} ok={true} />
            </>
          )}
        </div>

        <div className="h-px bg-primary/10" />

        {/* Deployed Agents */}
        <div>
          <span className="text-[10px] font-mono uppercase tracking-widest text-text-faint mb-2 block">
            Deployed Agents
          </span>
          {enabledPersonas.length === 0 ? (
            <p className="text-xs text-text-faint/50 italic">
              {isCiMode ? 'Project uses server defaults' : 'No agents selected'}
            </p>
          ) : (
            <div className="space-y-2">
              {enabledPersonas.map((p) => (
                <div key={p.id} className="flex items-center gap-2">
                  <PersonaIcon icon={p.icon} className="w-6 h-6" alt={p.name} />
                  <span className="text-xs text-white font-medium">{p.name}</span>
                  <span className="text-[9px] font-mono text-success ml-auto">ARMED</span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="h-px bg-primary/10" />

        {/* Estimated Runtime */}
        <div>
          <span className="text-[10px] font-mono uppercase tracking-widest text-text-faint mb-1 block">
            Estimated Runtime
          </span>
          <div className="flex items-center gap-2">
            <span className="material-icons text-primary/50 text-sm">schedule</span>
            <span className="text-sm font-mono text-white">~3-5 min</span>
          </div>
          <div className="h-1 bg-surface-darker rounded-full mt-2 overflow-hidden">
            <div className="h-full w-1/3 bg-primary/30 rounded-full" />
          </div>
        </div>

        {/* Authorization text */}
        <p className="text-[10px] font-mono text-primary/40 text-center">
          {'// AUTHORIZATION REQUIRED //'}
        </p>

        {/* INITIATE SIEGE button */}
        <button
          onClick={onStartTest}
          disabled={!canStart || disabled}
          className="group relative w-full overflow-hidden rounded-lg bg-primary p-4 text-center font-bold text-white shadow-glow-lg hover:scale-[1.02] active:scale-[0.98] transition-transform cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:scale-100 animate-pulse-glow"
        >
          {/* Scanline texture inside button */}
          <div className="scanlines absolute inset-0 opacity-[0.08] pointer-events-none" />
          <div className="relative flex items-center justify-center gap-2">
            <span className="material-icons">stars</span>
            <span className="tracking-widest uppercase">Initiate Siege</span>
          </div>
        </button>

        {/* Disclaimer */}
        <p className="text-[9px] font-mono text-text-faint/50 text-center">
          By initiating, you authorize autonomous agents to navigate and test the specified targets.
          All actions are logged and auditable.
        </p>
      </div>
    </PanelCard>
  );
}
