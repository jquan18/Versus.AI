import React from 'react';
import type { Persona } from '@/app/lib/types';
import PersonaIcon from './PersonaIcon';

interface PersonaSelectorProps {
  personas: Persona[];
  onToggle: (id: string, enabled: boolean) => void;
  disabled: boolean;
}

const ARCHETYPE_ACCENT: Record<string, string> = {
  accessibility_focused: 'border-l-purple',
  speed_focused: 'border-l-teal',
  security_focused: 'border-l-success',
  custom: 'border-l-text-faint',
};

export default function PersonaSelector({ personas, onToggle, disabled }: Readonly<PersonaSelectorProps>) {
  const enabledCount = personas.filter((p) => p.enabled).length;
  const totalAgents = enabledCount * 2;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold text-text-primary">Select Personas</h3>
          <p className="text-xs text-text-muted mt-0.5">Choose which AI personas will test both sites</p>
        </div>
        <span className="text-xs text-text-muted">
          {enabledCount} of {personas.length} enabled · {totalAgents} agents
        </span>
      </div>

      {personas.length === 0 ? (
        <div className="text-center py-10 text-text-faint text-sm">Loading personas…</div>
      ) : (
        <div className="space-y-2">
          {personas.map((persona) => {
            const accent = ARCHETYPE_ACCENT[persona.archetype] || ARCHETYPE_ACCENT.custom;
            return (
              <div
                key={persona.id}
                className={`card border-l-[3px] ${accent} p-4 transition-base ${
                  persona.enabled ? 'opacity-100' : 'opacity-50'
                }`}
              >
                <div className="flex items-start gap-4">
                  {/* Avatar */}
                  <PersonaIcon icon={persona.icon} className="w-10 h-10 shrink-0" alt={persona.name} />

                  {/* Info */}
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-text-primary">{persona.name}</span>
                      <span className="text-xs text-text-faint">
                        {persona.age} · {persona.archetype.replaceAll('_', ' ')}
                      </span>
                    </div>
                    <p className="text-xs text-text-muted mt-1 line-clamp-2 leading-relaxed">
                      {persona.traits}
                    </p>

                    {/* Meta tags */}
                    <div className="flex flex-wrap items-center gap-2 mt-2">
                      <span className="text-[11px] px-2 py-0.5 rounded bg-surface-active text-text-muted capitalize">
                        {persona.metric_name}
                      </span>
                      <span className="text-[11px] text-text-faint">
                        Quit @ {persona.quit_threshold}/10
                      </span>
                      <span className="text-[11px] text-text-faint">
                        {persona.browser_config.max_steps} max steps
                      </span>
                    </div>
                  </div>

                  {/* Toggle */}
                  <button
                    type="button"
                    role="switch"
                    aria-checked={persona.enabled}
                    onClick={() => !disabled && onToggle(persona.id, !persona.enabled)}
                    disabled={disabled}
                    className={`relative shrink-0 w-11 h-6 rounded-full transition-base ${
                      persona.enabled ? 'bg-primary' : 'bg-surface-active'
                    } disabled:opacity-40 disabled:cursor-not-allowed`}
                  >
                    <span
                      className={`absolute top-0.5 left-0.5 w-5 h-5 rounded-full bg-white transition-transform duration-200 ${
                        persona.enabled ? 'translate-x-5' : 'translate-x-0'
                      }`}
                    />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
