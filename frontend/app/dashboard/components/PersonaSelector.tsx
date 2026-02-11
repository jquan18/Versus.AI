import React, { useState } from 'react';
import type { Persona } from '@/app/lib/types';
import PersonaIcon from './PersonaIcon';
import { apiClient } from '@/app/lib/api';

interface PersonaSelectorProps {
  personas: Persona[];
  onToggle: (id: string, enabled: boolean) => void;
  onPersonasGenerated?: (personas: Persona[]) => void;
  disabled: boolean;
}

const ARCHETYPE_ACCENT: Record<string, { border: string; glow: string; badge: string }> = {
  accessibility_focused: { border: 'border-l-purple', glow: 'shadow-purple/5', badge: 'bg-purple-muted text-purple' },
  speed_focused: { border: 'border-l-teal', glow: 'shadow-teal/5', badge: 'bg-teal-muted text-teal' },
  security_focused: { border: 'border-l-success', glow: 'shadow-success/5', badge: 'bg-success-muted text-success' },
  custom: { border: 'border-l-text-faint', glow: '', badge: 'bg-surface-active text-text-muted' },
};

export default function PersonaSelector({ personas, onToggle, onPersonasGenerated, disabled }: Readonly<PersonaSelectorProps>) {
  const enabledCount = personas.filter((p) => p.enabled).length;
  const totalAgents = enabledCount * 2;

  // Population Generator state
  const [showGenerator, setShowGenerator] = useState(false);
  const [demographicSpec, setDemographicSpec] = useState('');
  const [personaCount, setPersonaCount] = useState(7);
  const [useLlm, setUseLlm] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [generatedPersonas, setGeneratedPersonas] = useState<Persona[]>([]);
  const [saving, setSaving] = useState(false);

  const metricLabel = (m: string) => {
    if (!m) return '';
    return m === 'frustration' ? 'Frustration' : m === 'impatience' ? 'Impatience' : m === 'alarm_level' ? 'Alarm Level' : m;
  };

  const computeSteps = (p: Persona) => p.browser_config?.max_steps ?? 0;

  const handleGenerate = async () => {
    if (!demographicSpec.trim()) return;
    setGenerating(true);
    setGeneratedPersonas([]);
    try {
      const result = await apiClient.generatePersonas(demographicSpec, personaCount, useLlm);
      setGeneratedPersonas(result);
    } catch (error) {
      console.error('Failed to generate personas:', error);
    } finally {
      setGenerating(false);
    }
  };

  const handleSaveGenerated = async () => {
    if (generatedPersonas.length === 0) return;
    setSaving(true);
    try {
      const saved = await apiClient.saveGeneratedPersonas(generatedPersonas);
      if (onPersonasGenerated) {
        onPersonasGenerated(saved);
      }
      setGeneratedPersonas([]);
      setShowGenerator(false);
    } catch (error) {
      console.error('Failed to save generated personas:', error);
    } finally {
      setSaving(false);
    }
  };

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
          <button
            type="button"
            onClick={() => setShowGenerator(!showGenerator)}
            className="text-xs font-semibold text-teal bg-teal-muted hover:bg-teal/20 px-3 py-1.5 rounded-full transition-colors"
          >
            {showGenerator ? 'Hide Generator' : 'Generate Personas'}
          </button>
          <span className="text-xs font-semibold text-primary bg-primary-muted px-3 py-1 rounded-full">
            {enabledCount}/{personas.length}
          </span>
          <span className="text-xs text-text-faint">· {totalAgents} agents</span>
        </div>
      </div>

      {/* Population Generator Section */}
      {showGenerator && (
        <div className="bg-surface border border-border/60 rounded-xl p-5 space-y-4 animate-fade-in">
          <div className="flex items-center gap-2 mb-1">
            <div className="w-1 h-4 rounded-full bg-gradient-to-b from-teal to-purple" />
            <h4 className="text-xs font-bold text-text-primary tracking-wide uppercase">Population Generator</h4>
          </div>

          {/* Demographic spec input */}
          <div>
            <label className="block text-xs font-medium text-text-muted mb-1.5">Demographic Description</label>
            <input
              type="text"
              value={demographicSpec}
              onChange={(e) => setDemographicSpec(e.target.value)}
              placeholder="e.g., 70% teenager, salary top 20%, Southeast Asia"
              className="w-full px-3 py-2 text-sm bg-surface-active border border-border/50 rounded-lg text-text-primary placeholder:text-text-faint focus:outline-none focus:ring-1 focus:ring-teal/50"
            />
          </div>

          {/* Controls row */}
          <div className="flex items-center gap-6">
            {/* Persona count slider */}
            <div className="flex-1">
              <label className="block text-xs font-medium text-text-muted mb-1.5">
                Persona Count: <span className="text-teal font-bold">{personaCount}</span>
              </label>
              <input
                type="range"
                min={3}
                max={20}
                value={personaCount}
                onChange={(e) => setPersonaCount(Number(e.target.value))}
                className="w-full h-1.5 bg-surface-active rounded-full appearance-none cursor-pointer accent-teal"
              />
              <div className="flex justify-between text-[10px] text-text-faint mt-0.5">
                <span>3</span>
                <span>20</span>
              </div>
            </div>

            {/* AI toggle */}
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setUseLlm(!useLlm)}
                className={`relative w-10 h-5 rounded-full transition-colors ${useLlm ? 'bg-teal' : 'bg-surface-active border border-border/50'}`}
              >
                <span className={`absolute top-0.5 w-4 h-4 rounded-full bg-white shadow transition-transform ${useLlm ? 'translate-x-5' : 'translate-x-0.5'}`} />
              </button>
              <div>
                <span className="text-xs font-medium text-text-primary">Use AI</span>
                <p className="text-[10px] text-text-faint">(slower, more creative)</p>
              </div>
            </div>

            {/* Generate button */}
            <button
              type="button"
              onClick={handleGenerate}
              disabled={generating || !demographicSpec.trim()}
              className="px-5 py-2 text-sm font-semibold text-white btn-primary-gradient rounded-xl disabled:opacity-40 disabled:cursor-not-allowed"
            >
              {generating ? (
                <span className="inline-flex items-center gap-2">
                  <svg className="w-4 h-4 animate-spin" viewBox="0 0 24 24" fill="none"><circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" /><path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" /></svg>
                  Generating...
                </span>
              ) : 'Generate'}
            </button>
          </div>

          {/* Generated persona preview cards */}
          {generatedPersonas.length > 0 && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-text-muted">
                  {generatedPersonas.length} personas generated — review and save
                </span>
                <button
                  type="button"
                  onClick={handleSaveGenerated}
                  disabled={saving}
                  className="px-4 py-1.5 text-xs font-semibold text-white bg-success hover:bg-success/90 rounded-lg transition-colors disabled:opacity-40"
                >
                  {saving ? 'Saving...' : 'Save to Library'}
                </button>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-2">
                {generatedPersonas.map((p) => {
                  const accent = ARCHETYPE_ACCENT[p.archetype] || ARCHETYPE_ACCENT.custom;
                  return (
                    <div key={p.id} className="bg-surface-active border border-border/40 rounded-lg p-3 text-center">
                      <div className="text-2xl mb-1">{p.icon}</div>
                      <div className="text-xs font-bold text-text-primary">{p.name}</div>
                      <div className="text-[10px] text-text-faint">Age {p.age}</div>
                      <span className={`inline-block mt-1 text-[10px] font-medium px-2 py-0.5 rounded ${accent.badge}`}>
                        {p.archetype.replaceAll('_', ' ')}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}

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
                      <span className="text-[13px]">!</span>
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
