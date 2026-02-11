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

  const getDomainName = (url: string) => {
    try {
      const hostname = new URL(url).hostname;
      const parts = hostname.replace('www.', '').split('.');
      return {
        main: parts[0],
        extension: parts.slice(1).join('.'),
        full: hostname.replace('www.', ''),
      };
    } catch {
      return { main: url, extension: '', full: url };
    }
  };

  const derivDomain = getDomainName(derivUrl);
  const competitorDomain = getDomainName(competitorUrl);

  // Button style computed to avoid nested ternary in JSX
  let buttonStyle = 'bg-gradient-to-r from-primary via-purple to-primary text-white hover:scale-101 hover:shadow-lg';
  if (testStopping) {
    buttonStyle = 'bg-warning text-black cursor-wait';
  } else if (testRunning) {
    buttonStyle = 'bg-gradient-to-r from-danger to-danger/80 text-white hover:shadow-lg';
  }

  return (
    <div className="space-y-4 animate-fade-in">
      <div>
        <div className="flex items-center gap-2 mb-1">
          <div className="w-1 h-5 rounded-full bg-gradient-to-b from-success to-primary" />
          <h3 className="text-sm font-semibold text-text-primary tracking-wide">Review & Launch</h3>
        </div>
        <p className="text-xs text-text-muted ml-3">Final confirmation before battle begins</p>
      </div>

      {/* Mission Objective - Compact */}
      <div className="relative overflow-hidden">
        <div className="absolute inset-0 bg-gradient-to-br from-primary/5 via-purple/5 to-transparent" />
        <div className="relative card p-4 border border-primary/20 backdrop-blur-sm">
          <div className="flex items-start gap-3">
            <div className="shrink-0 w-10 h-10 rounded-lg bg-gradient-to-br from-primary to-purple flex items-center justify-center shadow-sm shadow-primary/10">
              <svg className="w-5 h-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </div>
            <div className="flex-1">
              <h4 className="text-[10px] font-semibold text-primary uppercase tracking-wider mb-2 flex items-center gap-2">
                <span>Mission Objective</span>
                <div className="h-px flex-1 bg-gradient-to-r from-primary/20 to-transparent" />
              </h4>
              <blockquote className="text-sm font-medium text-text-primary leading-tight border-l-2 border-primary/40 pl-3">
                {aiInstruction}
              </blockquote>
            </div>
          </div>
        </div>
      </div>

      {/* Arena and Squad Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* The Arena - Compact */}
        <div className="relative overflow-hidden group">
          <div className="absolute inset-0 bg-gradient-to-br from-teal/5 via-transparent to-transparent" />
          <div className="relative card p-3 border border-teal/30 hover:border-teal/50 transition-colors space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-teal to-teal/70 flex items-center justify-center shadow-sm shadow-teal/10">
                  <svg className="w-4 h-4 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z" />
                  </svg>
                </div>
                <h4 className="text-sm font-semibold text-text-primary uppercase tracking-wider">The Arena</h4>
              </div>
            </div>

            {/* VS Display */}
            <div className="relative py-4">
              <div className="absolute inset-0 flex items-center justify-center">
                <div className="w-16 h-16 bg-gradient-to-br from-warning/20 to-danger/20 rounded-full blur-2xl" />
              </div>
              <div className="relative flex items-center justify-between gap-2">
                <div className="flex-1 flex flex-col items-center gap-2 group/deriv">
                  <div className="relative">
                    <div className="absolute inset-0 bg-teal/20 rounded-2xl blur-xl transition-all" />
                    <div className="relative bg-gradient-to-br from-teal/20 to-teal/5 border border-teal/50 rounded-2xl p-3 min-w-[110px] backdrop-blur-sm hover:scale-102 transition-transform">
                      <div className="text-center">
                        <div className="text-sm font-black text-teal uppercase tracking-tight">{derivDomain.main}</div>
                        <div className="text-[11px] text-teal/60 font-semibold mt-1">.{derivDomain.extension}</div>
                      </div>
                    </div>
                  </div>
                  <div className="text-[11px] font-semibold text-teal/80 uppercase tracking-wider">Our Champion</div>
                </div>

                <div className="flex flex-col items-center gap-1 px-3">
                  <div className="relative">
                    <div className="absolute inset-0 bg-warning/30 blur-xl rounded-full" />
                    <div className="relative text-xl font-black text-transparent bg-clip-text bg-gradient-to-br from-warning via-danger to-warning">
                      VS
                    </div>
                  </div>
                  <div className="text-xl drop-shadow-sm">⚡</div>
                </div>

                <div className="flex-1 flex flex-col items-center gap-2 group/competitor">
                  <div className="relative">
                    <div className="absolute inset-0 bg-purple/20 rounded-2xl blur-xl transition-all" />
                    <div className="relative bg-gradient-to-br from-purple/20 to-purple/5 border border-purple/50 rounded-2xl p-3 min-w-[110px] backdrop-blur-sm hover:scale-102 transition-transform">
                      <div className="text-center">
                        <div className="text-sm font-black text-purple uppercase tracking-tight">{competitorDomain.main}</div>
                        <div className="text-[11px] text-purple/60 font-semibold mt-1">.{competitorDomain.extension}</div>
                      </div>
                    </div>
                  </div>
                  <div className="text-[11px] font-semibold text-purple/80 uppercase tracking-wider">The Challenger</div>
                </div>
              </div>
            </div>

            {/* Conditions */}
            <div className="space-y-2 pt-1 border-t border-border/40">
              <div className="text-[11px] font-bold text-text-muted uppercase tracking-wider flex items-center gap-2">
                <svg className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.066 2.573c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.573 1.066c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.066-2.573c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
                </svg>
                Battle Conditions
              </div>
              <div className="space-y-2">
                <div className="flex items-center gap-2 bg-gradient-to-r from-surface-hover/60 to-transparent rounded-md p-2 border border-border/30">
                  <div className="flex items-center gap-1">
                    <div className="w-1 h-3 bg-primary rounded-full animate-pulse" style={{ animationDelay: '0ms' }}></div>
                    <div className="w-1 h-3 bg-primary rounded-full animate-pulse" style={{ animationDelay: '120ms' }}></div>
                    <div className="w-1 h-3 bg-primary rounded-full animate-pulse" style={{ animationDelay: '240ms' }}></div>
                  </div>
                  <span className="text-sm font-medium text-text-secondary">{networkProfile} Network</span>
                </div>
                <div className="flex items-center gap-2 bg-gradient-to-r from-surface-hover/60 to-transparent rounded-md p-2 border border-border/30">
                  <span className="text-lg">📱</span>
                  <span className="text-sm font-medium text-text-secondary">{deviceProfile}</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* The Squad - Compact */}
        <div className="relative overflow-hidden group">
          <div className="absolute inset-0 bg-gradient-to-br from-purple/5 via-transparent to-transparent" />
          <div className="relative card p-3 border border-purple/30 hover:border-purple/50 transition-colors space-y-4 h-full flex flex-col">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-purple to-purple/70 flex items-center justify-center shadow-sm shadow-purple/10">
                  <svg className="w-4 h-4 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z" />
                  </svg>
                </div>
                <h4 className="text-sm font-semibold text-text-primary uppercase tracking-wider">The Squad</h4>
              </div>
              <div className="px-2 py-0.5 bg-success/10 border border-success/30 rounded-full">
                <span className="text-xs font-semibold text-success">{enabledPersonas.length} Active</span>
              </div>
            </div>

            <div className="flex-1 flex items-center justify-center py-4">
              <div className={`flex ${enabledPersonas.length > 3 ? 'gap-3' : 'gap-5'} flex-wrap justify-center`}>
                {enabledPersonas.map((persona, index) => (
                  <div
                    key={persona.id}
                    className="flex flex-col items-center gap-2 group/persona animate-fade-in"
                    style={{ animationDelay: `${index * 80}ms` }}
                  >
                    <div className="relative">
                      <div className="absolute inset-0 bg-gradient-to-br from-primary/20 to-purple/20 rounded-2xl blur-md opacity-0 group-hover/persona:opacity-80 transition-opacity" />
                      <div className="relative w-12 h-12 rounded-2xl bg-gradient-to-br from-surface-hover to-surface-active border border-primary/40 group-hover/persona:border-primary transition-colors flex items-center justify-center overflow-hidden shadow-sm transform group-hover/persona:scale-105 transition-transform">
                        <PersonaIcon icon={persona.icon} className="w-8 h-8" alt={persona.name} />
                      </div>
                      <div className="absolute -bottom-1 -right-1 w-6 h-6 bg-gradient-to-br from-success to-success/80 rounded-full border-2 border-surface flex items-center justify-center shadow-sm shadow-success/25 animate-pulse">
                        <svg className="w-3 h-3 text-white" fill="currentColor" viewBox="0 0 20 20">
                          <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                        </svg>
                      </div>
                    </div>
                    <div className="text-center">
                      <div className="text-sm font-semibold text-text-primary">{persona.name}</div>
                      <div className="text-[10px] text-success font-medium tracking-wide">[READY]</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="pt-3 border-t border-border/40">
              <div className="relative group/button">
                {!testRunning && !testStopping && (
                  <div className="absolute -inset-1 bg-gradient-to-r from-primary via-purple to-primary rounded-xl blur-sm opacity-20 group-hover/button:opacity-40 transition-opacity animate-pulse" style={{ animationDuration: '3s' }} />
                )}
                <button
                  onClick={testRunning ? onStop : onLaunch}
                  disabled={!wsConnected || testStopping}
                  className={`relative w-full px-6 py-3 rounded-lg font-bold text-sm uppercase tracking-wide transition-all duration-200 shadow-md ${buttonStyle} disabled:opacity-30 disabled:cursor-not-allowed disabled:hover:scale-100`}
                >
                  {testStopping && (
                    <span className="flex items-center justify-center gap-2">
                      <svg className="h-4 w-4 animate-spin" fill="none" viewBox="0 0 24 24">
                        <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                        <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                      </svg>
                      Generating…
                    </span>
                  )}
                  {!testStopping && testRunning && (
                    <span className="flex items-center justify-center gap-2">
                      <svg className="h-4 w-4" fill="currentColor" viewBox="0 0 24 24">
                        <rect x="6" y="6" width="12" height="12" rx="2" />
                      </svg>
                      Stop
                    </span>
                  )}
                  {!testStopping && !testRunning && (
                    <span className="flex items-center justify-center gap-2">
                      <span className="text-lg">🚀</span>
                      <span>Launch Test</span>
                    </span>
                  )}
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
