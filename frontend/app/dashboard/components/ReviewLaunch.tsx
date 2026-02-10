import React from 'react';
import type { Persona } from '@/app/lib/types';
import PersonaIcon from './PersonaIcon';

interface ReviewLaunchProps {
  derivUrl: string;
  competitorUrl: string;
  networkProfile: string;
  deviceProfile: string;
  aiInstruction: string;
  personas: Persona[];
  wsConnected: boolean;
  testRunning: boolean;
  testStopping: boolean;
  onLaunch: () => void;
  onStop: () => void;
}

export default function ReviewLaunch({
  derivUrl,
  competitorUrl,
  networkProfile,
  deviceProfile,
  aiInstruction,
  personas,
  wsConnected,
  testRunning,
  testStopping,
  onLaunch,
  onStop,
}: Readonly<ReviewLaunchProps>) {
  const enabledPersonas = personas.filter((p) => p.enabled);
  const totalAgents = enabledPersonas.length * 2;

  let buttonVariantClass = 'bg-primary hover:bg-primary-hover text-white';
  if (testStopping) buttonVariantClass = 'bg-warning text-black cursor-wait';
  else if (testRunning) buttonVariantClass = 'bg-danger hover:bg-danger/90 text-white';

  return (
    <div className="space-y-6">
      <div>
        <h3 className="text-sm font-semibold text-text-primary mb-1">Review & Launch</h3>
        <p className="text-xs text-text-muted">Confirm your test configuration before starting</p>
      </div>

      {/* Summary grid */}
      <div className="card p-5">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-y-4 gap-x-8">
          {/* What */}
          <div>
            <div className="text-[11px] font-medium text-text-faint uppercase tracking-wider mb-1">
              Task
            </div>
            <p className="text-sm text-text-secondary leading-relaxed">{aiInstruction}</p>
          </div>

          {/* Who */}
          <div>
            <div className="text-[11px] font-medium text-text-faint uppercase tracking-wider mb-1">
              Personas
            </div>
            <div className="flex flex-wrap gap-2">
              {enabledPersonas.map((p) => (
                <div key={p.id} className="flex items-center gap-1.5 bg-surface-active rounded-md px-2 py-1">
                  <PersonaIcon icon={p.icon} className="w-4 h-4" alt={p.name} />
                  <span className="text-xs text-text-secondary">{p.name}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Where */}
          <div>
            <div className="text-[11px] font-medium text-text-faint uppercase tracking-wider mb-1">
              URLs
            </div>
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-teal shrink-0" />
                <span className="text-xs text-text-muted font-mono truncate">{derivUrl}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-purple shrink-0" />
                <span className="text-xs text-text-muted font-mono truncate">{competitorUrl}</span>
              </div>
            </div>
          </div>

          {/* How */}
          <div>
            <div className="text-[11px] font-medium text-text-faint uppercase tracking-wider mb-1">
              Environment
            </div>
            <div className="flex items-center gap-2">
              <span className="text-xs bg-surface-active text-text-muted rounded-md px-2 py-0.5">
                {networkProfile}
              </span>
              <span className="text-xs bg-surface-active text-text-muted rounded-md px-2 py-0.5">
                {deviceProfile}
              </span>
              <span className="text-xs text-text-faint">
                · {totalAgents} agents
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Action button */}
      <div className="flex justify-center">
        <button
          onClick={testRunning ? onStop : onLaunch}
          disabled={!wsConnected || testStopping}
          className={`px-10 py-3.5 rounded-xl font-semibold text-sm tracking-wide transition-base ${
            buttonVariantClass
          } disabled:opacity-30 disabled:cursor-not-allowed`}
        >
          {testStopping && (
            <span className="flex items-center gap-2">
              <svg className="h-4 w-4 animate-spin" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
              </svg>
              Generating Summary…
            </span>
          )}
          {!testStopping && testRunning && (
            <span className="flex items-center gap-2">
              <svg className="h-4 w-4" fill="currentColor" viewBox="0 0 24 24">
                <rect x="6" y="6" width="12" height="12" rx="1" />
              </svg>
              Stop Test
            </span>
          )}
          {!testStopping && !testRunning && (
            <span className="flex items-center gap-2">
              <svg className="h-4 w-4" fill="currentColor" viewBox="0 0 24 24">
                <path d="M8 5v14l11-7z" />
              </svg>
              Launch Test
            </span>
          )}
        </button>
      </div>
    </div>
  );
}
