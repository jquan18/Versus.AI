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

  const metricLabel = (m: string) => {
    if (!m) return '';
    return m === 'frustration' ? 'Frustration' : m === 'impatience' ? 'Impatience' : m === 'alarm_level' ? 'Alarm Level' : m;
  };

  const computeSteps = (p: Persona) => p.browser_config?.max_steps ?? 0;

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <div className="w-1 h-5 rounded-full bg-gradient-to-b from-purple to-teal" />
            <h3 className="text-sm font-bold text-text-primary tracking-wide">Select Personas</h3>
          </div>
          <p className="text-xs text-text-muted ml-3">Pick up to three personas to simulate user behavior</p>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold text-primary bg-primary-muted px-3 py-1 rounded-full">
            {enabledCount}/{personas.length}
          </span>
          <span className="text-xs text-text-faint">· {totalAgents} agents</span>
        </div>
      </div>

      {personas.length === 0 ? (
        <div className="text-center py-14 text-text-faint text-sm">Loading personas…</div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4">
          {personas.map((persona, idx) => {
            const accentConfig = ARCHETYPE_ACCENT[persona.archetype] || ARCHETYPE_ACCENT.custom;
            const steps = computeSteps(persona);
            return (
              <button
                key={persona.id}
                type="button"
                aria-pressed={persona.enabled}
                onClick={() => !disabled && onToggle(persona.id, !persona.enabled)}
                disabled={disabled}
                style={{ animationDelay: `${idx * 60}ms` }}
                className={`relative bg-surface border rounded-lg p-4 text-left transition-transform duration-200 overflow-hidden focus:outline-none
                  ${persona.enabled ? `shadow-lg -translate-y-1 ${accentConfig.glow}` : 'hover:-translate-y-1 hover:shadow-md'}
                `}
              >
                {/* Top status */}
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-2">
                    <span className={`text-[11px] font-semibold px-2 py-1 rounded-full ${persona.enabled ? 'bg-success text-white' : 'bg-surface-active text-text-muted'}`}>
                      {persona.enabled ? 'ON' : 'OFF'}
                    </span>
                    <span className={`text-[11px] font-medium px-2 py-0.5 rounded ${accentConfig.badge}`}>{persona.enabled ? 'ACTIVE' : 'INACTIVE'}</span>
                  </div>
                </div>

                {/* Avatar centered */}
                <div className="flex flex-col items-center gap-3">
                  <div className={`rounded-full p-1 ${persona.enabled ? 'ring-4 ring-offset-2 ring-primary/30' : ''}`}>
                    <PersonaIcon icon={persona.icon} className={`w-20 h-20 rounded-full ${persona.enabled ? '' : 'grayscale'}`} alt={persona.name} />
                  </div>

                  <div className="text-center">
                    <div className={`text-sm font-bold ${persona.enabled ? 'text-white' : 'text-text-primary'}`}>{persona.name}</div>
                    <div className={`text-xs ${persona.enabled ? 'text-white/90' : 'text-text-faint'}`}>Age: {persona.age}</div>
                  </div>

                  <div className="mt-2 text-center">
                    <span className={`text-[11px] font-medium px-3 py-1 rounded-full ${accentConfig.badge}`}>{persona.archetype.replaceAll('_', ' ')}</span>
                  </div>

                  <p className={`mt-3 text-xs px-2 leading-relaxed line-clamp-4 ${persona.enabled ? 'text-white/90' : 'text-text-muted'}`}>
                    {persona.traits}
                  </p>
                </div>

                {/* Stats box */}
                <div className={`mt-4 pt-3 border-t ${persona.enabled ? 'border-white/20' : 'border-border/40'}`}>
                  <div className="flex items-center justify-between text-[12px] mb-2">
                    <div className="font-semibold">{metricLabel(persona.metric_name)}</div>
                    <div className="text-text-faint">STATS</div>
                  </div>

                  <div className="flex items-center justify-between text-[13px] mb-1">
                    <div className="flex items-center gap-2">
                      <span className="text-[13px]">{persona.metric_name === 'frustration' ? '!' : persona.metric_name === 'impatience' ? '!' : '!'}</span>
                      <span className={`${persona.enabled ? 'font-semibold' : 'text-text-faint'}`}>{metricLabel(persona.metric_name)}</span>
                    </div>
                    <div className={`${persona.enabled ? 'text-white' : 'text-text-faint'}`}> </div>
                  </div>

                  <div className="flex items-center justify-between text-[13px]">
                    <div className="text-[13px]">{persona.quit_threshold ? `Quit @ ${persona.quit_threshold}/10` : 'Quit @ -'}</div>
                    <div className="text-[13px]">{steps ? `${steps} Steps` : '- Steps'}</div>
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
