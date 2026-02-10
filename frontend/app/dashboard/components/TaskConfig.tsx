import React from 'react';
import PersonaIcon from './PersonaIcon';

export interface AIPreset {
  label: string;
  value: string;
  icon: string;
}

interface TaskConfigProps {
  presets: AIPreset[];
  selectedPreset: number;
  aiInstruction: string;
  onPresetSelect: (index: number) => void;
  onInstructionChange: (value: string) => void;
  disabled: boolean;
}

export default function TaskConfig({
  presets,
  selectedPreset,
  aiInstruction,
  onPresetSelect,
  onInstructionChange,
  disabled,
}: TaskConfigProps) {
  return (
    <div className="space-y-5 animate-fade-in">
      <div>
        <div className="flex items-center gap-2 mb-1">
          <div className="w-1 h-5 rounded-full bg-gradient-to-b from-primary to-purple" />
          <h3 className="text-sm font-bold text-text-primary tracking-wide">AI Task</h3>
        </div>
        <p className="text-xs text-text-muted ml-3 mb-4">What should the AI agents do on the websites?</p>
      </div>

      {/* Preset pills */}
      <div className="flex flex-wrap gap-2.5">
        {presets.map((preset, idx) => (
          <button
            key={idx}
            onClick={() => onPresetSelect(idx)}
            disabled={disabled}
            className={`flex items-center gap-2.5 px-4 py-2.5 rounded-xl text-sm font-medium border-2 transition-all duration-300 ${
              selectedPreset === idx
                ? 'bg-primary-muted border-primary/40 text-primary-hover shadow-md shadow-primary/10 scale-[1.02]'
                : 'bg-surface-hover/60 border-border/60 text-text-muted hover:text-text-secondary hover:bg-surface-hover hover:border-border'
            } disabled:opacity-40 disabled:cursor-not-allowed`}
          >
            <PersonaIcon icon={preset.icon} className="w-5 h-5" alt={preset.label} />
            <span>{preset.label}</span>
          </button>
        ))}
      </div>

      {/* Instruction textarea */}
      <div className="relative group">
        <div className="absolute -inset-0.5 rounded-xl bg-gradient-to-r from-primary/20 via-purple/20 to-teal/20 opacity-0 group-focus-within:opacity-100 blur-sm transition-opacity duration-500" />
        <div className="relative">
          <textarea
            value={aiInstruction}
            onChange={(e) => onInstructionChange(e.target.value)}
            disabled={disabled}
            rows={3}
            className="w-full px-4 py-3.5 bg-surface-hover/80 rounded-xl border border-border text-sm text-text-primary placeholder:text-text-faint focus:outline-none focus:border-primary/50 focus:ring-2 focus:ring-primary/15 transition-all duration-300 resize-none disabled:opacity-40 disabled:cursor-not-allowed"
            placeholder="E.g. Browse the website and evaluate the homepage UX without registering…"
          />
          <div className="absolute bottom-3 right-3.5 text-[11px] text-text-faint font-mono">
            {aiInstruction.length} chars
          </div>
        </div>
      </div>
    </div>
  );
}
