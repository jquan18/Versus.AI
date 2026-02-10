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
}: URLConfigProps) {
  return (
    <div className="space-y-6">
      {/* URLs */}
      <div>
        <h3 className="text-sm font-semibold text-text-primary mb-4">Target URLs</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Deriv URL */}
          <div className="space-y-1.5">
            <label className="text-xs font-medium text-text-muted">Your Product URL</label>
            <div className="relative">
              <div className="absolute inset-y-0 left-0 w-[3px] rounded-l-lg bg-teal" />
              <input
                type="text"
                value={derivUrl}
                onChange={(e) => setDerivUrl(e.target.value)}
                disabled={disabled}
                className="w-full pl-4 pr-4 py-2.5 bg-surface-hover rounded-lg border border-border text-sm text-text-primary placeholder:text-text-faint focus:outline-none focus:border-primary focus:ring-1 focus:ring-primary/30 transition-base disabled:opacity-40 disabled:cursor-not-allowed"
                placeholder="https://deriv.com/signup"
              />
            </div>
          </div>

          {/* Competitor URL */}
          <div className="space-y-1.5">
            <label className="text-xs font-medium text-text-muted">Competitor URL</label>
            <div className="relative">
              <div className="absolute inset-y-0 left-0 w-[3px] rounded-l-lg bg-purple" />
              <input
                type="text"
                value={competitorUrl}
                onChange={(e) => setCompetitorUrl(e.target.value)}
                disabled={disabled}
                className="w-full pl-4 pr-4 py-2.5 bg-surface-hover rounded-lg border border-border text-sm text-text-primary placeholder:text-text-faint focus:outline-none focus:border-primary focus:ring-1 focus:ring-primary/30 transition-base disabled:opacity-40 disabled:cursor-not-allowed"
                placeholder="https://competitor.com/signup"
              />
            </div>
          </div>
        </div>
      </div>

      {/* Environment */}
      <div>
        <h3 className="text-sm font-semibold text-text-primary mb-4">Environment</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* Network */}
          <div className="space-y-2">
            <label className="text-xs font-medium text-text-muted">Network</label>
            <div className="flex flex-wrap gap-2">
              {NETWORK_PROFILES.map((p) => (
                <button
                  key={p.value}
                  onClick={() => setNetworkProfile(p.value)}
                  disabled={disabled}
                  className={`px-3.5 py-2 rounded-lg text-sm font-medium border transition-base ${
                    networkProfile === p.value
                      ? 'bg-primary-muted border-primary/40 text-primary-hover'
                      : 'bg-surface-hover border-border text-text-muted hover:text-text-secondary hover:border-border'
                  } disabled:opacity-40 disabled:cursor-not-allowed`}
                >
                  <span className="block leading-tight">{p.label}</span>
                  <span className="block text-[11px] text-text-faint mt-0.5">{p.description}</span>
                </button>
              ))}
            </div>
          </div>

          {/* Device */}
          <div className="space-y-2">
            <label className="text-xs font-medium text-text-muted">Device</label>
            <div className="flex flex-wrap gap-2">
              {DEVICE_PROFILES.map((p) => (
                <button
                  key={p.value}
                  onClick={() => setDeviceProfile(p.value)}
                  disabled={disabled}
                  className={`px-3.5 py-2 rounded-lg text-sm font-medium border transition-base ${
                    deviceProfile === p.value
                      ? 'bg-primary-muted border-primary/40 text-primary-hover'
                      : 'bg-surface-hover border-border text-text-muted hover:text-text-secondary hover:border-border'
                  } disabled:opacity-40 disabled:cursor-not-allowed`}
                >
                  <span className="block leading-tight">{p.label}</span>
                  <span className="block text-[11px] text-text-faint mt-0.5">{p.description}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
