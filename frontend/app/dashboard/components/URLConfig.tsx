import React from 'react';
import { NETWORK_PROFILES, DEVICE_PROFILES } from '@/app/lib/constants';
import type { NetworkProfile, DeviceProfile } from '@/app/lib/types';

interface URLConfigProps {
  derivUrl: string;
  setDerivUrl: (url: string) => void;
  competitorUrl: string;
  setCompetitorUrl: (url: string) => void;
  networkProfile: NetworkProfile;
  setNetworkProfile: (profile: NetworkProfile) => void;
  deviceProfile: DeviceProfile;
  setDeviceProfile: (profile: DeviceProfile) => void;
  disabled: boolean;
}

export default function URLConfig({
  derivUrl, setDerivUrl,
  competitorUrl, setCompetitorUrl,
  networkProfile, setNetworkProfile,
  deviceProfile, setDeviceProfile,
  disabled,
}: Readonly<URLConfigProps>) {
  return (
    <div className="space-y-8 animate-fade-in">
      {/* URLs */}
      <div>
        <div className="flex items-center gap-2 mb-4">
          <div className="w-1 h-5 rounded-full bg-gradient-to-b from-teal to-purple" />
          <h3 className="text-sm font-bold text-text-primary tracking-wide">Target URLs</h3>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Deriv URL */}
          <div className="space-y-2">
            <label htmlFor="deriv-url" className="flex items-center gap-2 text-xs font-semibold text-text-muted uppercase tracking-wider">
              <span className="w-2 h-2 rounded-full bg-teal shadow-sm shadow-teal/40" />
              Your Product
            </label>
            <div className="relative group">
              <div className="absolute inset-y-0 left-0 w-1 rounded-l-xl bg-gradient-to-b from-teal to-teal/40 transition-all duration-300 group-focus-within:shadow-[0_0_8px_rgba(6,182,212,0.3)]" />
              <input
                id="deriv-url"
                type="text"
                value={derivUrl}
                onChange={(e) => setDerivUrl(e.target.value)}
                disabled={disabled}
                className="w-full pl-5 pr-4 py-3 bg-surface-hover/80 rounded-xl border border-border text-sm text-text-primary placeholder:text-text-faint focus:outline-none focus:border-teal/50 focus:ring-2 focus:ring-teal/15 focus:bg-surface-hover transition-all duration-300 disabled:opacity-40 disabled:cursor-not-allowed"
                placeholder="https://deriv.com/signup"
              />
            </div>
          </div>

          {/* Competitor URL */}
          <div className="space-y-2">
            <label htmlFor="competitor-url" className="flex items-center gap-2 text-xs font-semibold text-text-muted uppercase tracking-wider">
              <span className="w-2 h-2 rounded-full bg-purple shadow-sm shadow-purple/40" />
              Competitor
            </label>
            <div className="relative group">
              <div className="absolute inset-y-0 left-0 w-1 rounded-l-xl bg-gradient-to-b from-purple to-purple/40 transition-all duration-300 group-focus-within:shadow-[0_0_8px_rgba(168,85,247,0.3)]" />
              <input
                id="competitor-url"
                type="text"
                value={competitorUrl}
                onChange={(e) => setCompetitorUrl(e.target.value)}
                disabled={disabled}
                className="w-full pl-5 pr-4 py-3 bg-surface-hover/80 rounded-xl border border-border text-sm text-text-primary placeholder:text-text-faint focus:outline-none focus:border-purple/50 focus:ring-2 focus:ring-purple/15 focus:bg-surface-hover transition-all duration-300 disabled:opacity-40 disabled:cursor-not-allowed"
                placeholder="https://competitor.com/signup"
              />
            </div>
          </div>
        </div>
      </div>

      {/* Environment */}
      <div>
        <div className="flex items-center gap-2 mb-4">
          <div className="w-1 h-5 rounded-full bg-gradient-to-b from-primary to-primary/40" />
          <h3 className="text-sm font-bold text-text-primary tracking-wide">Environment</h3>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* Network */}
          <fieldset className="space-y-3">
            <legend className="text-xs font-semibold text-text-muted uppercase tracking-wider">Network</legend>
            <div className="flex flex-wrap gap-2">
              {NETWORK_PROFILES.map((p) => (
                <button
                  key={p.value}
                  onClick={() => setNetworkProfile(p.value)}
                  disabled={disabled}
                  className={`px-4 py-2.5 rounded-xl text-sm font-medium border-2 transition-all duration-300 ${
                    networkProfile === p.value
                      ? 'bg-primary-muted border-primary/40 text-primary-hover shadow-md shadow-primary/10 scale-[1.02]'
                      : 'bg-surface-hover/60 border-border/60 text-text-muted hover:text-text-secondary hover:border-border hover:bg-surface-hover'
                  } disabled:opacity-40 disabled:cursor-not-allowed`}
                >
                  <span className="block leading-tight">{p.label}</span>
                  <span className={`block text-[11px] mt-0.5 ${
                    networkProfile === p.value ? 'text-primary/60' : 'text-text-faint'
                  }`}>{p.description}</span>
                </button>
              ))}
            </div>
          </fieldset>

          {/* Device */}
          <fieldset className="space-y-3">
            <legend className="text-xs font-semibold text-text-muted uppercase tracking-wider">Device</legend>
            <div className="flex flex-wrap gap-2">
              {DEVICE_PROFILES.map((p) => (
                <button
                  key={p.value}
                  onClick={() => setDeviceProfile(p.value)}
                  disabled={disabled}
                  className={`px-4 py-2.5 rounded-xl text-sm font-medium border-2 transition-all duration-300 ${
                    deviceProfile === p.value
                      ? 'bg-primary-muted border-primary/40 text-primary-hover shadow-md shadow-primary/10 scale-[1.02]'
                      : 'bg-surface-hover/60 border-border/60 text-text-muted hover:text-text-secondary hover:border-border hover:bg-surface-hover'
                  } disabled:opacity-40 disabled:cursor-not-allowed`}
                >
                  <span className="block leading-tight">{p.label}</span>
                  <span className={`block text-[11px] mt-0.5 ${
                    deviceProfile === p.value ? 'text-primary/60' : 'text-text-faint'
                  }`}>{p.description}</span>
                </button>
              ))}
            </div>
          </fieldset>
        </div>
      </div>
    </div>
  );
}
