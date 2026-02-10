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
    <div className="space-y-4">
      <div>
        <h3 className="text-sm font-semibold text-text-primary mb-1">AI Task</h3>
        <p className="text-xs text-text-muted mb-4">What should the AI agents do on the websites?</p>
      </div>

      {/* Preset pills */}
      <div className="flex flex-wrap gap-2">
        {presets.map((preset, idx) => (
          <button
            key={idx}
            onClick={() => onPresetSelect(idx)}
            disabled={disabled}
            className={`flex items-center gap-2 px-3.5 py-2 rounded-lg text-sm font-medium border transition-base ${
              selectedPreset === idx
                ? 'bg-primary-muted border-primary/40 text-primary-hover'
                : 'bg-surface-hover border-border text-text-muted hover:text-text-secondary'
            } disabled:opacity-40 disabled:cursor-not-allowed`}
          >
            <PersonaIcon icon={preset.icon} className="w-4 h-4" alt={preset.label} />
            <span>{preset.label}</span>
          </button>
        ))}
      </div>

      {/* Instruction textarea */}
      <div className="relative">
        <textarea
          value={aiInstruction}
          onChange={(e) => onInstructionChange(e.target.value)}
          disabled={disabled}
          rows={3}
          className="w-full px-4 py-3 bg-surface-hover rounded-lg border border-border text-sm text-text-primary placeholder:text-text-faint focus:outline-none focus:border-primary focus:ring-1 focus:ring-primary/30 transition-base resize-none disabled:opacity-40 disabled:cursor-not-allowed"
          placeholder="E.g. Browse the website and evaluate the homepage UX without registering…"
        />
        <div className="absolute bottom-2.5 right-3 text-[11px] text-text-faint">
          {aiInstruction.length} chars
        </div>
      </div>
    </div>
  );
}
