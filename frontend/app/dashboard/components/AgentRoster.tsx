'use client';

import React from 'react';
import type { Persona } from '../../lib/types';
import PanelCard from './PanelCard';
import PersonaIcon from './PersonaIcon';
import { ARCHETYPE_COLORS } from '../../lib/constants';

interface AgentRosterProps {
  personas: Persona[];
  enabledPersonaIds: string[];
  onTogglePersona: (id: string) => void;
  disabled?: boolean;
  onOpenRecruit?: () => void;
  readOnlyNote?: string;
}

function ToggleSwitch({
  checked,
  onChange,
  disabled,
  label,
}: {
  checked: boolean;
  onChange: () => void;
  disabled?: boolean;
  label: string;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={`Toggle ${label}`}
      onClick={onChange}
      disabled={disabled}
      className={`relative inline-flex h-5 w-9 items-center rounded-full transition-colors cursor-pointer disabled:opacity-50 ${checked ? 'bg-primary' : 'bg-slate-700'
        }`}
    >
      <span
        className={`inline-block h-3.5 w-3.5 rounded-full bg-white transition-transform ${checked ? 'translate-x-[18px]' : 'translate-x-[3px]'
          }`}
      />
    </button>
  );
}

export default function AgentRoster({
  personas,
  enabledPersonaIds,
  onTogglePersona,
  disabled = false,
  onOpenRecruit,
  readOnlyNote,
}: AgentRosterProps) {
  const enabledCount = enabledPersonaIds.length;

  return (
    <PanelCard className="flex flex-col">
      {/* Custom header */}
      <div className="flex items-center justify-between mb-6 border-b border-primary/10 pb-4">
        <div className="flex items-center gap-2">
          <span className="material-icons text-primary/70 text-lg">groups</span>
          <h2 className="text-white font-bold tracking-wide uppercase text-sm">
            Agent Roster
          </h2>
        </div>
        <div className="flex items-center gap-2">
          {onOpenRecruit && (
            <button
              onClick={onOpenRecruit}
              disabled={disabled}
              className="flex items-center gap-1 text-[10px] font-mono font-bold uppercase tracking-wider text-primary hover:text-white border border-primary/20 hover:border-primary px-2.5 py-1 rounded-full transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <span className="material-icons text-xs">person_add</span>
              Recruit
            </button>
          )}
          <span className="text-[10px] font-mono font-bold text-primary bg-primary/10 border border-primary/30 px-2 py-0.5 rounded-full uppercase tracking-wider">
            {enabledCount} Available
          </span>
        </div>
      </div>

      {readOnlyNote && (
        <div className="mb-4 rounded-lg border border-primary/10 bg-surface-darker/60 px-3 py-2 text-[10px] font-mono uppercase tracking-widest text-text-faint">
          {readOnlyNote}
        </div>
      )}

      {/* Scrollable agent list */}
      <div className="space-y-3 max-h-[600px] overflow-y-auto pr-1">
        {personas.map((persona) => {
          const isActive = enabledPersonaIds.includes(persona.id);
          const archStyle = ARCHETYPE_COLORS[persona.archetype] || ARCHETYPE_COLORS.custom;

          return (
            <div
              key={persona.id}
              className={`rounded-xl p-4 transition-all cursor-pointer ${isActive
                ? 'border-2 border-primary shadow-glow-sm bg-surface-dark'
                : 'border border-slate-700/50 bg-surface-dark/50 opacity-70 hover:opacity-100 hover:border-slate-600'
                }`}
              onClick={() => !disabled && onTogglePersona(persona.id)}
            >
              <div className="flex items-start gap-3">
                {/* Avatar */}
                <div className={`shrink-0 ${!isActive ? 'grayscale' : ''}`}>
                  <PersonaIcon icon={persona.icon} className="w-10 h-10" alt={persona.name} />
                </div>

                {/* Info */}
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between mb-1">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-bold text-white">{persona.name}</span>
                      <span
                        className={`${archStyle.bg} ${archStyle.text} text-[10px] px-2 py-0.5 rounded font-mono uppercase tracking-wider`}
                      >
                        {persona.archetype.replace('_', ' ')}
                      </span>
                    </div>
                    <ToggleSwitch
                      checked={isActive}
                      onChange={() => onTogglePersona(persona.id)}
                      disabled={disabled}
                      label={persona.name}
                    />
                  </div>

                  <p className="text-xs text-text-muted line-clamp-2 mb-2">
                    {persona.traits}
                  </p>

                  {/* Status badge */}
                  {isActive && (
                    <div className="flex items-center gap-1.5">
                      <span className="w-1.5 h-1.5 rounded-full bg-success animate-pulse" />
                      <span className="text-[9px] font-mono font-bold text-success uppercase tracking-widest">
                        Ready to Deploy
                      </span>
                    </div>
                  )}

                  {/* Stat bars */}
                  <div className="mt-2 space-y-1.5">
                    <div>
                      <div className="flex justify-between mb-0.5">
                        <span className="text-[9px] font-mono uppercase tracking-widest text-text-faint">
                          Quit Threshold
                        </span>
                        <span className="text-[9px] font-mono text-text-muted">
                          {persona.quit_threshold}/10
                        </span>
                      </div>
                      <div className="h-1.5 bg-surface-darker rounded-full overflow-hidden">
                        <div
                          className="h-full bg-primary/60 rounded-full transition-all"
                          style={{ width: `${(persona.quit_threshold / 10) * 100}%` }}
                        />
                      </div>
                    </div>
                    <div>
                      <div className="flex justify-between mb-0.5">
                        <span className="text-[9px] font-mono uppercase tracking-widest text-text-faint">
                          Max Steps
                        </span>
                        <span className="text-[9px] font-mono text-text-muted">
                          {persona.browser_config.max_steps}
                        </span>
                      </div>
                      <div className="h-1.5 bg-surface-darker rounded-full overflow-hidden">
                        <div
                          className="h-full bg-primary/40 rounded-full transition-all"
                          style={{ width: `${Math.min(100, (persona.browser_config.max_steps / 50) * 100)}%` }}
                        />
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </PanelCard>
  );
}
