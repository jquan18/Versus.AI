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
    <div className="space-y-6 animate-fade-in">
      <div>
        <div className="flex items-center gap-2 mb-1">
          <div className="w-1 h-5 rounded-full bg-gradient-to-b from-success to-primary" />
          <h3 className="text-sm font-bold text-text-primary tracking-wide">Review & Launch</h3>
        </div>
        <p className="text-xs text-text-muted ml-3">Confirm your test configuration before starting</p>
      </div>

      {/* Summary grid */}
      <div className="card p-6 space-y-5">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-y-5 gap-x-8">
          {/* What */}
          <div className="bg-surface-hover/40 rounded-xl p-4 border border-border/40">
            <div className="flex items-center gap-1.5 text-[11px] font-bold text-primary uppercase tracking-wider mb-2">
              <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
              </svg>
              Task
            </div>
            <p className="text-sm text-text-secondary leading-relaxed">{aiInstruction}</p>
          </div>

          {/* Who */}
          <div className="bg-surface-hover/40 rounded-xl p-4 border border-border/40">
            <div className="flex items-center gap-1.5 text-[11px] font-bold text-purple uppercase tracking-wider mb-2">
              <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z" />
              </svg>
              Personas ({enabledPersonas.length})
            </div>
            <div className="flex flex-wrap gap-2">
              {enabledPersonas.map((p) => (
                <div key={p.id} className="flex items-center gap-1.5 bg-surface-active/80 rounded-lg px-2.5 py-1.5 border border-border/40">
                  <PersonaIcon icon={p.icon} className="w-5 h-5" alt={p.name} />
                  <span className="text-xs font-medium text-text-secondary">{p.name}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Where */}
          <div className="bg-surface-hover/40 rounded-xl p-4 border border-border/40">
            <div className="flex items-center gap-1.5 text-[11px] font-bold text-teal uppercase tracking-wider mb-2">
              <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M13.828 10.172a4 4 0 00-5.656 0l-4 4a4 4 0 105.656 5.656l1.102-1.101m-.758-4.899a4 4 0 005.656 0l4-4a4 4 0 00-5.656-5.656l-1.1 1.1" />
              </svg>
              URLs
            </div>
            <div className="space-y-2">
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-teal shadow-sm shadow-teal/30 shrink-0" />
                <span className="text-xs text-text-muted font-mono truncate">{derivUrl}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-purple shadow-sm shadow-purple/30 shrink-0" />
                <span className="text-xs text-text-muted font-mono truncate">{competitorUrl}</span>
              </div>
            </div>
          </div>

          {/* How */}
          <div className="bg-surface-hover/40 rounded-xl p-4 border border-border/40">
            <div className="flex items-center gap-1.5 text-[11px] font-bold text-warning uppercase tracking-wider mb-2">
              <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.066 2.573c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.573 1.066c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.066-2.573c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
                <path strokeLinecap="round" strokeLinejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
              </svg>
              Environment
            </div>
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-xs font-medium bg-primary-muted text-primary-hover rounded-lg px-2.5 py-1 border border-primary/20">
                📡 {networkProfile}
              </span>
              <span className="text-xs font-medium bg-primary-muted text-primary-hover rounded-lg px-2.5 py-1 border border-primary/20">
                📱 {deviceProfile}
              </span>
              <span className="text-xs font-bold text-text-secondary bg-surface-active rounded-lg px-2.5 py-1">
                {totalAgents} agents
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Action button */}
      <div className="flex justify-center pt-2">
        <div className="relative group">
          {/* Glow effect behind button */}
          {!testRunning && (
            <div className="absolute -inset-1 bg-gradient-to-r from-primary/30 to-purple/30 rounded-2xl blur-lg opacity-0 group-hover:opacity-100 transition-opacity duration-500" />
          )}
          <button
            onClick={testRunning ? onStop : onLaunch}
            disabled={!wsConnected || testStopping}
            className={`relative px-12 py-4 rounded-2xl font-bold text-sm tracking-wide transition-all duration-300 ${
              testStopping
                ? 'bg-warning text-black cursor-wait'
                : testRunning
                  ? 'btn-danger-gradient text-white'
                  : 'btn-primary-gradient text-white'
            } disabled:opacity-30 disabled:cursor-not-allowed`}
          >
            {testStopping && (
              <span className="flex items-center gap-2.5">
                <svg className="h-4 w-4 animate-spin" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                </svg>
                Generating Summary…
              </span>
            )}
            {!testStopping && testRunning && (
              <span className="flex items-center gap-2.5">
                <svg className="h-4 w-4" fill="currentColor" viewBox="0 0 24 24">
                  <rect x="6" y="6" width="12" height="12" rx="2" />
                </svg>
                Stop Test
              </span>
            )}
            {!testStopping && !testRunning && (
              <span className="flex items-center gap-2.5">
                <svg className="h-5 w-5" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M8 5v14l11-7z" />
                </svg>
                Launch Test
              </span>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
