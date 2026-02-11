import React from 'react';
import type { NetworkProfile, DeviceProfile } from '@/app/lib/types';
import PersonaIcon from './PersonaIcon';

interface Props {
  derivUrl: string;
  setDerivUrl: (v: string) => void;
  competitorUrl: string;
  setCompetitorUrl: (v: string) => void;
  networkProfile: NetworkProfile;
  setNetworkProfile: (p: NetworkProfile) => void;
  deviceProfile: DeviceProfile;
  setDeviceProfile: (d: DeviceProfile) => void;
  selectedPreset: number;
  onPresetSelect: (i: number) => void;
  aiInstruction: string;
  onInstructionChange: (s: string) => void;
  onNext: () => void;
}

const TASKS = [
  { key: 'signup', label: 'Signup', icon: '/icons/sign-up.png' },
  { key: 'browse', label: 'Browse', icon: '/icons/search-product.png' },
  { key: 'login', label: 'Login', icon: '/icons/login.png' },
  { key: 'pricing', label: 'Pricing', icon: '/icons/best-price.png' },
];

export default function TestConfiguration({
  derivUrl, setDerivUrl, competitorUrl, setCompetitorUrl,
  networkProfile, setNetworkProfile, deviceProfile, setDeviceProfile,
  selectedPreset, onPresetSelect, aiInstruction, onInstructionChange, onNext,
}: Props) {
  return (
    <div className="w-full animate-fade-in">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left column (main) */}
        <div className="col-span-12 lg:col-span-8 space-y-5">
          {/* Targets */}
          <section className="card p-5">
            <div className="flex items-center gap-2 mb-4">
              <div className="w-1 h-5 rounded-full bg-gradient-to-b from-teal to-purple" />
              <h3 className="text-sm font-semibold text-text-primary">Target URLs</h3>
            </div>
            
            <div className="relative">
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="space-y-1.5">
                  <label htmlFor="product-url" className="flex items-center gap-2 text-xs font-medium text-text-muted uppercase tracking-wider">
                    <span className="w-2 h-2 rounded-full bg-teal shadow-sm shadow-teal/40" />
                    Your Product
                  </label>
                  <div className="relative group">
                    <div className="absolute inset-y-0 left-0 w-1 rounded-l-lg bg-gradient-to-b from-teal to-teal/40" />
                    <input
                      id="product-url"
                      value={derivUrl}
                      onChange={(e) => setDerivUrl(e.target.value)}
                      className="w-full pl-4 pr-3 py-2.5 bg-surface-hover/80 rounded-lg border border-border text-sm text-text-primary placeholder:text-text-faint focus:outline-none focus:border-teal/40 focus:ring-1 focus:ring-teal/10 transition-all"
                      placeholder="https://deriv.com/signup"
                    />
                  </div>
                </div>

                {/* VS badge */}
                <div className="hidden lg:flex absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 items-center justify-center w-12 h-12 rounded-full bg-gradient-to-br from-primary via-purple to-teal text-white font-bold shadow-lg z-10">
                  VS
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="competitor-url" className="flex items-center gap-2 text-xs font-medium text-text-muted uppercase tracking-wider">
                    <span className="w-2 h-2 rounded-full bg-purple shadow-sm shadow-purple/40" />
                    Competitor
                  </label>
                  <div className="relative group">
                    <div className="absolute inset-y-0 left-0 w-1 rounded-l-lg bg-gradient-to-b from-purple to-purple/40" />
                    <input
                      id="competitor-url"
                      value={competitorUrl}
                      onChange={(e) => setCompetitorUrl(e.target.value)}
                      className="w-full pl-4 pr-3 py-2.5 bg-surface-hover/80 rounded-lg border border-border text-sm text-text-primary placeholder:text-text-faint focus:outline-none focus:border-purple/40 focus:ring-1 focus:ring-purple/10 transition-all"
                      placeholder="https://competitor.com/signup"
                    />
                  </div>
                </div>
              </div>
            </div>
          </section>

          {/* Environment */}
          <section className="card p-5">
            <div className="flex items-center gap-2 mb-4">
              <div className="w-1 h-5 rounded-full bg-gradient-to-b from-primary to-indigo" />
              <h3 className="text-sm font-semibold text-text-primary">Environment</h3>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
              <fieldset className="space-y-2">
                <legend className="text-xs font-medium text-text-muted uppercase tracking-wider">Network</legend>
                <div className="flex flex-wrap gap-2">
                  {(['4G','3G','Slow3G'] as const).map((n) => (
                    <button
                      key={n}
                      onClick={() => setNetworkProfile(n as NetworkProfile)}
                      className={`px-3 py-2 rounded-lg text-sm font-medium border transition-all ${
                        networkProfile===n 
                          ? 'bg-primary-muted border-primary/40 text-primary-hover shadow-sm' 
                          : 'bg-surface-hover/60 border-border/60 text-text-muted hover:text-text-secondary hover:border-border'
                      }`}>
                      {n}
                    </button>
                  ))}
                </div>
              </fieldset>

              <fieldset className="space-y-2">
                <legend className="text-xs font-medium text-text-muted uppercase tracking-wider">Device</legend>
                <div className="flex flex-wrap gap-2">
                  {(['Mobile','Desktop'] as const).map((d) => (
                    <button
                      key={d}
                      onClick={() => setDeviceProfile(d as DeviceProfile)}
                      className={`px-3 py-2 rounded-lg text-sm font-medium border transition-all ${
                        deviceProfile===d 
                          ? 'bg-primary-muted border-primary/40 text-primary-hover shadow-sm' 
                          : 'bg-surface-hover/60 border-border/60 text-text-muted hover:text-text-secondary hover:border-border'
                      }`}>
                      {d}
                    </button>
                  ))}
                </div>
              </fieldset>
            </div>
          </section>

          {/* AI Task */}
          <section className="card p-5">
            <div className="flex items-center gap-2 mb-4">
              <div className="w-1 h-5 rounded-full bg-gradient-to-b from-primary to-purple" />
              <h3 className="text-sm font-semibold text-text-primary">AI Task</h3>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 mb-4">
              {TASKS.map((t, i) => (
                <button
                  key={t.key}
                  onClick={() => onPresetSelect(i)}
                  className={`flex flex-col items-center gap-2 p-3 rounded-lg text-sm border transition-all ${
                    selectedPreset===i 
                      ? 'bg-primary-muted border-primary/40 text-primary-hover shadow-sm scale-[1.02]' 
                      : 'bg-surface-hover/60 border-border/60 text-text-muted hover:text-text-secondary hover:bg-surface-hover'
                  }`}>
                  <PersonaIcon icon={t.icon} className="w-6 h-6" alt={t.label} />
                  <div className="text-xs font-medium leading-tight">{t.label}</div>
                </button>
              ))}
            </div>

            <div className="relative group">
              <div className="absolute -inset-0.5 rounded-xl bg-gradient-to-r from-primary/10 via-purple/10 to-teal/10 opacity-0 group-focus-within:opacity-100 blur-sm transition-opacity" />
              <textarea
                rows={2}
                value={aiInstruction}
                onChange={(e) => onInstructionChange(e.target.value)}
                placeholder="E.g. Browse the homepage and evaluate clarity of calls-to-action…"
                className="relative w-full px-3 py-2.5 bg-surface-hover/80 rounded-lg border border-border text-sm text-text-primary placeholder:text-text-faint focus:outline-none focus:border-primary/40 focus:ring-1 focus:ring-primary/10 transition-all resize-none"
              />
              <div className="absolute bottom-2 right-3 text-[11px] text-text-faint font-mono">
                {aiInstruction.length} chars
              </div>
            </div>
          </section>
        </div>

        {/* Right sticky sidebar */}
        <aside className="col-span-12 lg:col-span-4">
          <div className="lg:sticky lg:top-24 space-y-4">
            <div className="card p-5">
              <div className="flex items-center gap-2 mb-4">
                <div className="w-6 h-6 rounded-lg bg-gradient-to-br from-primary to-purple flex items-center justify-center text-white text-xs font-bold">✓</div>
                <h3 className="text-sm font-semibold text-text-primary">Summary</h3>
              </div>
              
              <div className="space-y-3 mb-5">
                <div className="pb-2 border-b border-border/40">
                  <div className="text-[11px] text-text-faint uppercase tracking-wider mb-1">Targets</div>
                  <div className="text-sm text-text-secondary">
                    {derivUrl && competitorUrl ? '2 URLs configured' : derivUrl || competitorUrl ? '1 URL configured' : 'Not configured'}
                  </div>
                </div>
                
                <div className="pb-2 border-b border-border/40">
                  <div className="text-[11px] text-text-faint uppercase tracking-wider mb-1">Environment</div>
                  <div className="flex items-center gap-2 text-sm">
                    <span className="px-2 py-0.5 rounded bg-surface-active text-text-secondary text-xs font-medium">{networkProfile}</span>
                    <span className="text-text-faint">·</span>
                    <span className="px-2 py-0.5 rounded bg-surface-active text-text-secondary text-xs font-medium">{deviceProfile}</span>
                  </div>
                </div>
                
                <div className="pb-2 border-b border-border/40">
                  <div className="text-[11px] text-text-faint uppercase tracking-wider mb-1">AI Task</div>
                  <div className="text-sm text-text-secondary">
                    {aiInstruction ? (
                      <span className="line-clamp-2">{aiInstruction}</span>
                    ) : (
                      <span className="text-text-faint">Not configured</span>
                    )}
                  </div>
                </div>
                
                <div className="pt-1">
                  <div className="text-[11px] text-text-faint mb-2">Ready to proceed?</div>
                  <div className="flex items-center gap-2">
                    {derivUrl && competitorUrl && aiInstruction ? (
                      <div className="flex items-center gap-1.5 text-xs text-success">
                        <span className="w-1.5 h-1.5 rounded-full bg-success" />
                        All set
                      </div>
                    ) : (
                      <div className="flex items-center gap-1.5 text-xs text-warning">
                        <span className="w-1.5 h-1.5 rounded-full bg-warning" />
                        Missing fields
                      </div>
                    )}
                  </div>
                </div>
              </div>

              <button
                onClick={onNext}
                disabled={!derivUrl || !competitorUrl || !aiInstruction.trim()}
                className="w-full py-2.5 rounded-xl btn-primary-gradient text-white font-semibold disabled:opacity-40 disabled:cursor-not-allowed transition-all"
              >
                Continue to Personas →
              </button>
              
              <div className="mt-3 text-[11px] text-text-faint text-center">
                Next: Select AI personas to test with
              </div>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
