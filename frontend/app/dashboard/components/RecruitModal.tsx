'use client';

import React, { useState, useEffect, useRef, useCallback } from 'react';
import type { Persona } from '../../lib/types';
import { apiClient } from '../../lib/api';
import { ARCHETYPE_COLORS } from '../../lib/constants';
import PersonaIcon from './PersonaIcon';

// ── Quick-fill templates ──
const TEMPLATES: { label: string; spec: string }[] = [
  {
    label: 'SE Asia Teens',
    spec: 'Southeast Asian teenagers aged 16-19, mobile-first users on budget Android devices with intermittent 3G connectivity, social media savvy but unfamiliar with financial products',
  },
  {
    label: 'EU Seniors',
    spec: 'European seniors aged 65-80, desktop users with accessibility needs, cautious about sharing personal data online, prefer large text and clear navigation',
  },
  {
    label: 'Global Mix',
    spec: 'Diverse global users spanning ages 20-60, mix of mobile and desktop, varying tech literacy from novice to expert, multiple languages and cultural contexts',
  },
  {
    label: 'High Net Worth',
    spec: 'High net worth individuals aged 35-55, expect premium UX, low tolerance for friction, security-conscious, use latest devices with fast connections',
  },
];

// ── Types ──
interface RecruitModalProps {
  open: boolean;
  onClose: () => void;
  onPersonasSaved: (personas: Persona[]) => void;
}

type Phase = 'intel' | 'preview';

export default function RecruitModal({ open, onClose, onPersonasSaved }: Readonly<RecruitModalProps>) {
  // ── Internal state ──
  const [phase, setPhase] = useState<Phase>('intel');
  const [demographicSpec, setDemographicSpec] = useState('');
  const [agentCount, setAgentCount] = useState(7);
  const [useLlm, setUseLlm] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [generatedPersonas, setGeneratedPersonas] = useState<Persona[]>([]);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // ── Escape key handler ──
  useEffect(() => {
    if (!open) return;
    const handleEsc = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', handleEsc);
    return () => document.removeEventListener('keydown', handleEsc);
  }, [open, onClose]);

  // ── Auto-focus textarea on open ──
  useEffect(() => {
    if (open && phase === 'intel') {
      setTimeout(() => textareaRef.current?.focus(), 100);
    }
  }, [open, phase]);

  // ── Reset state on close ──
  useEffect(() => {
    if (!open) {
      setPhase('intel');
      setGeneratedPersonas([]);
      setSelectedIds(new Set());
      setError(null);
      setIsGenerating(false);
      setIsSaving(false);
    }
  }, [open]);

  // ── Handlers ──
  const handleGenerate = useCallback(async () => {
    if (!demographicSpec.trim()) {
      setError('Please describe your target demographic.');
      return;
    }
    setError(null);
    setIsGenerating(true);
    try {
      const personas = await apiClient.generatePersonas(demographicSpec.trim(), agentCount, useLlm);
      setGeneratedPersonas(personas);
      setSelectedIds(new Set(personas.map((p) => p.id)));
      setPhase('preview');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate personas. Check backend connection.');
    } finally {
      setIsGenerating(false);
    }
  }, [demographicSpec, agentCount, useLlm]);

  const handleToggleSelect = useCallback((id: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }, []);

  const handleSelectAll = useCallback(() => {
    setSelectedIds(new Set(generatedPersonas.map((p) => p.id)));
  }, [generatedPersonas]);

  const handleDeselectAll = useCallback(() => {
    setSelectedIds(new Set());
  }, []);

  const handleCardKeyDown = useCallback((e: React.KeyboardEvent, id: string) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      handleToggleSelect(id);
    }
  }, [handleToggleSelect]);

  const handleDeploy = useCallback(async () => {
    const selected = generatedPersonas.filter((p) => selectedIds.has(p.id));
    if (selected.length === 0) return;

    setError(null);
    setIsSaving(true);
    try {
      const saved = await apiClient.saveGeneratedPersonas(selected);
      onPersonasSaved(saved);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save personas. Try again.');
    } finally {
      setIsSaving(false);
    }
  }, [generatedPersonas, selectedIds, onPersonasSaved, onClose]);

  if (!open) return null;

  const selectedCount = selectedIds.size;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-md p-4 animate-fade-in"
      role="dialog"
      aria-modal="true"
      aria-label="Recruit new AI agents"
      onClick={onClose}
    >
      <div
        className="bg-background rounded-xl shadow-2xl w-full max-w-4xl max-h-[90vh] flex flex-col border border-primary/20 animate-scale-in"
        style={{ boxShadow: '0 0 15px rgba(13, 166, 242, 0.15)' }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* ── Header ── */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-primary/20 bg-surface-darker/50">
          <h2 className="text-sm font-bold text-white flex items-center gap-2.5">
            <div className="w-7 h-7 rounded-lg bg-primary/10 flex items-center justify-center">
              <span className="material-icons text-primary text-sm">person_add</span>
            </div>
            <span>
              {phase === 'intel' ? 'Intel Briefing' : 'Squad Review'}
              <span className="text-text-faint font-normal ml-2">
                — {phase === 'intel' ? 'Define Target Demographic' : `${generatedPersonas.length} Generated`}
              </span>
            </span>
          </h2>
          <button
            onClick={onClose}
            className="text-text-faint hover:text-white transition-all duration-200 p-2 hover:bg-surface-hover rounded-xl cursor-pointer"
            aria-label="Close modal"
          >
            <span className="material-icons text-lg">close</span>
          </button>
        </div>

        {/* ── Body ── */}
        <div className="flex-1 overflow-y-auto px-6 py-5">
          {phase === 'intel' ? (
            <IntelPhase
              textareaRef={textareaRef}
              demographicSpec={demographicSpec}
              onSpecChange={setDemographicSpec}
              agentCount={agentCount}
              onCountChange={setAgentCount}
              useLlm={useLlm}
              onToggleLlm={setUseLlm}
              isGenerating={isGenerating}
              error={error}
              onGenerate={handleGenerate}
            />
          ) : (
            <PreviewPhase
              personas={generatedPersonas}
              selectedIds={selectedIds}
              onToggle={handleToggleSelect}
              onSelectAll={handleSelectAll}
              onDeselectAll={handleDeselectAll}
              onCardKeyDown={handleCardKeyDown}
            />
          )}
        </div>

        {/* ── Footer ── */}
        <div className="px-6 py-3.5 border-t border-primary/20 bg-surface-darker/30 flex justify-between items-center rounded-b-xl">
          {phase === 'intel' ? (
            <>
              <span className="text-[10px] font-mono text-text-faint">
                {agentCount} agent{agentCount === 1 ? '' : 's'} will be generated
              </span>
              <button
                onClick={onClose}
                className="px-5 py-1.5 text-xs font-mono font-bold bg-surface-hover hover:bg-primary/20 rounded-lg transition-all duration-200 text-text-muted border border-primary/20 hover:text-primary cursor-pointer uppercase tracking-wider"
              >
                Cancel
              </button>
            </>
          ) : (
            <>
              <button
                onClick={() => setPhase('intel')}
                className="px-5 py-1.5 text-xs font-mono font-bold bg-surface-hover hover:bg-primary/20 rounded-lg transition-all duration-200 text-text-muted border border-primary/20 hover:text-primary cursor-pointer uppercase tracking-wider"
              >
                Back to Intel
              </button>
              <button
                onClick={handleDeploy}
                disabled={selectedCount === 0 || isSaving}
                className="px-6 py-2 text-xs font-bold uppercase tracking-wider rounded-lg bg-primary text-white shadow-glow-sm hover:scale-[1.02] active:scale-[0.98] transition-transform cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:scale-100 flex items-center gap-2"
              >
                {isSaving ? (
                  <>
                    <span className="material-icons text-sm animate-spin">sync</span>
                    Deploying...
                  </>
                ) : (
                  <>
                    <span className="material-icons text-sm">rocket_launch</span>
                    Deploy {selectedCount} to Roster
                  </>
                )}
              </button>
            </>
          )}
        </div>

        {/* ── Error banner (footer-level, visible in both phases) ── */}
        {error && phase === 'preview' && (
          <div className="px-6 pb-3">
            <div
              className="flex items-center gap-2 p-3 rounded-lg bg-danger/10 border border-danger/30 text-danger text-xs font-mono"
              role="alert"
            >
              <span className="material-icons text-sm">error</span>
              {error}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

// ════════════════════════════════════════════
// Phase 1: Intel Briefing
// ════════════════════════════════════════════

function IntelPhase({
  textareaRef,
  demographicSpec,
  onSpecChange,
  agentCount,
  onCountChange,
  useLlm,
  onToggleLlm,
  isGenerating,
  error,
  onGenerate,
}: {
  textareaRef: React.RefObject<HTMLTextAreaElement | null>;
  demographicSpec: string;
  onSpecChange: (v: string) => void;
  agentCount: number;
  onCountChange: (v: number) => void;
  useLlm: boolean;
  onToggleLlm: (v: boolean) => void;
  isGenerating: boolean;
  error: string | null;
  onGenerate: () => void;
}) {
  return (
    <div className="space-y-5">
      {/* Demographic spec textarea */}
      <div className="space-y-2">
        <label
          htmlFor="demographic-spec"
          className="text-[10px] font-mono uppercase tracking-widest text-text-faint"
        >
          Target Demographic
        </label>
        <textarea
          ref={textareaRef}
          id="demographic-spec"
          value={demographicSpec}
          onChange={(e) => onSpecChange(e.target.value)}
          placeholder="Describe the user demographic you want to simulate..."
          rows={4}
          className="w-full bg-surface-darker border border-slate-700 rounded p-3 text-sm font-mono text-white focus:outline-none focus:border-primary resize-none placeholder:text-text-faint/40"
        />

        {/* Quick-fill templates */}
        <div className="flex flex-wrap gap-1.5">
          <span className="text-[9px] font-mono text-text-faint/50 uppercase tracking-wider mr-1 self-center">
            Templates:
          </span>
          {TEMPLATES.map((t) => (
            <button
              key={t.label}
              onClick={() => onSpecChange(t.spec)}
              className="text-[10px] uppercase tracking-wider text-primary hover:text-white border border-primary/20 hover:border-primary px-2 py-0.5 rounded transition-colors cursor-pointer"
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      <div className="h-px bg-primary/10" />

      {/* Squad size slider */}
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <label
            htmlFor="agent-count"
            className="text-[10px] font-mono uppercase tracking-widest text-text-faint"
          >
            Squad Size
          </label>
          <span className="text-xs font-mono font-bold text-primary bg-primary/10 border border-primary/30 px-2 py-0.5 rounded-full">
            {agentCount}
          </span>
        </div>
        <input
          id="agent-count"
          type="range"
          min={3}
          max={20}
          value={agentCount}
          onChange={(e) => onCountChange(Number(e.target.value))}
          aria-label="Number of agents to generate"
          aria-valuemin={3}
          aria-valuemax={20}
          aria-valuenow={agentCount}
          className="w-full h-1.5 bg-surface-darker rounded-full appearance-none cursor-pointer accent-primary [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:w-4 [&::-webkit-slider-thumb]:h-4 [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-primary [&::-webkit-slider-thumb]:shadow-glow-sm [&::-webkit-slider-thumb]:cursor-pointer"
        />
        <div className="flex justify-between text-[9px] font-mono text-text-faint/40">
          <span>3</span>
          <span>20</span>
        </div>
      </div>

      <div className="h-px bg-primary/10" />

      {/* Generation mode toggle */}
      <div className="space-y-2">
        <label className="text-[10px] font-mono uppercase tracking-widest text-text-faint">
          Generation Mode
        </label>
        <div className="flex gap-2">
          <button
            onClick={() => onToggleLlm(false)}
            className={`flex-1 flex items-center justify-center gap-2 p-3 rounded-lg border text-xs font-mono font-bold uppercase tracking-wider transition-all cursor-pointer ${
              !useLlm
                ? 'border-primary bg-primary/10 text-primary shadow-glow-sm'
                : 'border-slate-700 bg-surface-darker text-text-faint hover:border-slate-600'
            }`}
          >
            <span className="material-icons text-sm">speed</span>
            Template
          </button>
          <button
            onClick={() => onToggleLlm(true)}
            className={`flex-1 flex items-center justify-center gap-2 p-3 rounded-lg border text-xs font-mono font-bold uppercase tracking-wider transition-all cursor-pointer ${
              useLlm
                ? 'border-primary bg-primary/10 text-primary shadow-glow-sm'
                : 'border-slate-700 bg-surface-darker text-text-faint hover:border-slate-600'
            }`}
          >
            <span className="material-icons text-sm">psychology</span>
            LLM Creative
          </button>
        </div>
        <p className="text-[9px] font-mono text-text-faint/50">
          {useLlm
            ? 'Uses AI to generate unique, creative personas with rich backstories (slower, requires LLM credits)'
            : 'Fast template-based generation with randomized attributes (instant, no LLM needed)'}
        </p>
      </div>

      <div className="h-px bg-primary/10" />

      {/* Error banner */}
      {error && (
        <div
          className="flex items-center gap-2 p-3 rounded-lg bg-danger/10 border border-danger/30 text-danger text-xs font-mono"
          role="alert"
        >
          <span className="material-icons text-sm">error</span>
          {error}
        </div>
      )}

      {/* Generate CTA */}
      <button
        onClick={onGenerate}
        disabled={isGenerating || !demographicSpec.trim()}
        className="w-full overflow-hidden rounded-lg bg-primary p-3 text-center font-bold text-white shadow-glow-lg hover:scale-[1.02] active:scale-[0.98] transition-transform cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:scale-100"
      >
        <div className="flex items-center justify-center gap-2">
          {isGenerating ? (
            <>
              <span className="material-icons text-sm animate-spin">sync</span>
              <span className="uppercase tracking-widest">Generating Intel...</span>
            </>
          ) : (
            <>
              <span className="material-icons text-sm">auto_awesome</span>
              <span className="uppercase tracking-widest">Generate Intel</span>
            </>
          )}
        </div>
      </button>
    </div>
  );
}

// ════════════════════════════════════════════
// Phase 2: Squad Review
// ════════════════════════════════════════════

function PreviewPhase({
  personas,
  selectedIds,
  onToggle,
  onSelectAll,
  onDeselectAll,
  onCardKeyDown,
}: {
  personas: Persona[];
  selectedIds: Set<string>;
  onToggle: (id: string) => void;
  onSelectAll: () => void;
  onDeselectAll: () => void;
  onCardKeyDown: (e: React.KeyboardEvent, id: string) => void;
}) {
  const selectedCount = selectedIds.size;
  const totalCount = personas.length;

  return (
    <div className="space-y-4">
      {/* Stats header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <span className="text-[10px] font-mono text-text-faint uppercase tracking-widest">
            {totalCount} Generated
          </span>
          <span className="text-[10px] font-mono font-bold text-primary bg-primary/10 border border-primary/30 px-2 py-0.5 rounded-full uppercase tracking-wider">
            {selectedCount} Selected
          </span>
        </div>
        <div className="flex gap-2">
          <button
            onClick={onSelectAll}
            className="text-[10px] uppercase tracking-wider text-primary hover:text-white border border-primary/20 hover:border-primary px-2 py-0.5 rounded transition-colors cursor-pointer"
          >
            Select All
          </button>
          <button
            onClick={onDeselectAll}
            className="text-[10px] uppercase tracking-wider text-text-faint hover:text-white border border-slate-700 hover:border-slate-600 px-2 py-0.5 rounded transition-colors cursor-pointer"
          >
            Deselect All
          </button>
        </div>
      </div>

      <div className="h-px bg-primary/10" />

      {/* Persona cards grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        {personas.map((persona) => {
          const isSelected = selectedIds.has(persona.id);
          const archStyle = ARCHETYPE_COLORS[persona.archetype] || ARCHETYPE_COLORS.custom;

          return (
            <div
              key={persona.id}
              role="checkbox"
              aria-checked={isSelected}
              tabIndex={0}
              onClick={() => onToggle(persona.id)}
              onKeyDown={(e) => onCardKeyDown(e, persona.id)}
              className={`rounded-xl p-3 transition-all cursor-pointer ${
                isSelected
                  ? 'border-2 border-primary shadow-glow-sm bg-surface-dark'
                  : 'border border-slate-700/50 bg-surface-dark/50 opacity-60 hover:opacity-100 hover:border-slate-600'
              }`}
            >
              <div className="flex items-start gap-2.5">
                {/* Avatar */}
                <div className={`shrink-0 ${!isSelected ? 'grayscale' : ''}`}>
                  <PersonaIcon icon={persona.icon} className="w-9 h-9" alt={persona.name} />
                </div>

                {/* Info */}
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-1.5 mb-0.5">
                    <span className="text-sm font-bold text-white truncate">{persona.name}</span>
                    <span className="text-[10px] font-mono text-text-faint shrink-0">
                      {persona.age}y
                    </span>
                  </div>

                  <span
                    className={`${archStyle.bg} ${archStyle.text} text-[9px] px-1.5 py-0.5 rounded font-mono uppercase tracking-wider inline-block mb-1.5`}
                  >
                    {persona.archetype.replace('_', ' ')}
                  </span>

                  <p className="text-[10px] text-text-muted line-clamp-2 leading-relaxed">
                    {persona.traits}
                  </p>

                  {/* Stats row */}
                  <div className="flex items-center gap-3 mt-1.5 pt-1.5 border-t border-primary/10">
                    <span className="text-[9px] font-mono text-text-faint">
                      QT: <span className="text-white">{persona.quit_threshold}/10</span>
                    </span>
                    <span className="text-[9px] font-mono text-text-faint">
                      Steps: <span className="text-white">{persona.browser_config.max_steps}</span>
                    </span>
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
