import React from 'react';
import type { Persona } from '@/app/lib/types';
import PersonaIcon from './PersonaIcon';

interface PersonaSelectorProps {
  personas: Persona[];
  onToggle: (id: string, enabled: boolean) => void;
  disabled: boolean;
}

const ARCHETYPE_ACCENT: Record<string, { border: string; glow: string; badge: string }> = {
  accessibility_focused: { border: 'border-l-purple', glow: 'shadow-purple/5', badge: 'bg-purple-muted text-purple' },
  speed_focused: { border: 'border-l-teal', glow: 'shadow-teal/5', badge: 'bg-teal-muted text-teal' },
  security_focused: { border: 'border-l-success', glow: 'shadow-success/5', badge: 'bg-success-muted text-success' },
  custom: { border: 'border-l-text-faint', glow: '', badge: 'bg-surface-active text-text-muted' },
};

export default function PersonaSelector({ personas, onToggle, disabled }: Readonly<PersonaSelectorProps>) {
  const enabledCount = personas.filter((p) => p.enabled).length;
  const totalAgents = enabledCount * 2;

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <div className="w-1 h-5 rounded-full bg-gradient-to-b from-purple to-teal" />
            <h3 className="text-sm font-bold text-text-primary tracking-wide">Select Personas</h3>
          </div>
          <p className="text-xs text-text-muted ml-3">Choose which AI personas will test both sites</p>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold text-primary bg-primary-muted px-3 py-1 rounded-full">
            {enabledCount}/{personas.length}
          </span>
          <span className="text-xs text-text-faint">
            · {totalAgents} agents
          </span>
        </div>
      </div>

      {personas.length === 0 ? (
        <div className="text-center py-14 text-text-faint text-sm">
          <div className="w-8 h-8 mx-auto mb-3 rounded-full bg-surface-active animate-pulse" />
          Loading personas…
        </div>
      ) : (
        <div className="space-y-3">
          {personas.map((persona, idx) => {
            const accentConfig = ARCHETYPE_ACCENT[persona.archetype] || ARCHETYPE_ACCENT.custom;
            return (
              <div
                key={persona.id}
                className={`card border-l-[3px] ${accentConfig.border} p-4 transition-all duration-300 hover:border-l-[4px] ${
                  persona.enabled
                    ? `opacity-100 hover:shadow-lg ${accentConfig.glow}`
                    : 'opacity-40 hover:opacity-60'
                }`}
                style={{ animationDelay: `${idx * 80}ms` }}
              >
                <div className="flex items-start gap-4">
                  {/* Avatar */}
                  <div className={`relative ${persona.enabled ? '' : 'grayscale'} transition-all duration-300`}>
                    <PersonaIcon icon={persona.icon} className="w-11 h-11 shrink-0" alt={persona.name} />
                    {persona.enabled && (
                      <div className="absolute -bottom-0.5 -right-0.5 w-3 h-3 rounded-full bg-success border-2 border-surface" />
                    )}
                  </div>

                  {/* Info */}
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2.5 flex-wrap">
                      <span className="text-sm font-bold text-text-primary">{persona.name}</span>
                      <span className={`text-[11px] font-medium px-2 py-0.5 rounded-full ${accentConfig.badge}`}>
                        {persona.archetype.replaceAll('_', ' ')}
                      </span>
                      <span className="text-[11px] text-text-faint">
                        Age {persona.age}
                      </span>
                    </div>
                    <p className="text-xs text-text-muted mt-1.5 line-clamp-2 leading-relaxed">
                      {persona.traits}
                    </p>

                    {/* Meta tags */}
                    <div className="flex flex-wrap items-center gap-2 mt-2.5">
                      <span className="text-[11px] font-medium px-2.5 py-0.5 rounded-lg bg-surface-active/80 text-text-muted capitalize border border-border/50">
                        📊 {persona.metric_name}
                      </span>
                      <span className="text-[11px] font-medium px-2.5 py-0.5 rounded-lg bg-danger-muted/50 text-danger/70 border border-danger/10">
                        🚪 Quit @ {persona.quit_threshold}/10
                      </span>
                      <span className="text-[11px] font-medium px-2.5 py-0.5 rounded-lg bg-surface-active/80 text-text-faint border border-border/50">
                        🔄 {persona.browser_config.max_steps} steps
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
                    className={`relative shrink-0 w-12 h-7 rounded-full transition-all duration-300 ${
                      persona.enabled
                        ? 'bg-gradient-to-r from-primary to-primary-hover shadow-md shadow-primary/20'
                        : 'bg-surface-active hover:bg-border'
                    } disabled:opacity-40 disabled:cursor-not-allowed`}
                  >
                    <span
                      className={`absolute top-0.5 left-0.5 w-6 h-6 rounded-full bg-white shadow-sm transition-all duration-300 ${
                        persona.enabled ? 'translate-x-5 shadow-primary/20' : 'translate-x-0'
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
