'use client';

import React from 'react';
import PanelCard from './PanelCard';
import { NETWORK_PROFILES, DEVICE_PROFILES, LOCALE_PROFILES } from '../../lib/constants';
import type { NetworkProfile, DeviceProfile } from '../../lib/types';

interface TacticalSetupProps {
  derivUrl: string;
  competitorUrl: string;
  onDerivUrlChange: (url: string) => void;
  onCompetitorUrlChange: (url: string) => void;
  networkProfile: NetworkProfile;
  onNetworkProfileChange: (profile: NetworkProfile) => void;
  deviceProfile: DeviceProfile;
  onDeviceProfileChange: (profile: DeviceProfile) => void;
  aiInstruction: string;
  onAiInstructionChange: (instruction: string) => void;
  locale?: string;
  onLocaleChange?: (locale: string) => void;
  disabled?: boolean;
}

function UrlInput({
  label,
  value,
  onChange,
  icon,
  disabled,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  icon: string;
  disabled?: boolean;
}) {
  const hasValue = value.trim().length > 0;
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <label className="text-[10px] font-mono uppercase tracking-widest text-text-faint">
          {label}
        </label>
        <span
          className={`text-[9px] font-mono font-bold uppercase tracking-wider px-1.5 py-0.5 rounded ${hasValue
            ? 'text-success bg-success/10'
            : 'text-warning bg-warning/10'
            }`}
        >
          {hasValue ? 'VERIFIED' : 'PENDING'}
        </span>
      </div>
      <div className="relative">
        <span className="material-icons absolute left-3 top-1/2 -translate-y-1/2 text-primary/50 text-sm">
          {icon}
        </span>
        <input
          type="url"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          disabled={disabled}
          placeholder="https://example.com"
          className="w-full bg-surface-darker border border-slate-700 rounded p-3 pl-10 text-sm font-mono text-white placeholder:text-text-faint/50 focus:outline-none focus:border-primary focus:shadow-glow-sm transition-all disabled:opacity-50"
        />
      </div>
    </div>
  );
}

export default function TacticalSetup({
  derivUrl,
  competitorUrl,
  onDerivUrlChange,
  onCompetitorUrlChange,
  networkProfile,
  onNetworkProfileChange,
  deviceProfile,
  onDeviceProfileChange,
  aiInstruction,
  onAiInstructionChange,
  locale = 'en-US',
  onLocaleChange,
  disabled = false,
}: TacticalSetupProps) {
  return (
    <PanelCard title="Tactical Setup" icon="tune">
      <div className="space-y-4">
        <UrlInput
          label="Target Alpha (Deriv)"
          value={derivUrl}
          onChange={onDerivUrlChange}
          icon="link"
          disabled={disabled}
        />
        <UrlInput
          label="Target Bravo (Competitor)"
          value={competitorUrl}
          onChange={onCompetitorUrlChange}
          icon="link_off"
          disabled={disabled}
        />

        <div className="h-px bg-primary/10" />

        {/* Network Profile */}
        <div className="space-y-2">
          <label className="text-[10px] font-mono uppercase tracking-widest text-text-faint">
            Network Profile
          </label>
          <div className="relative">
            <select
              value={networkProfile}
              onChange={(e) => onNetworkProfileChange(e.target.value as NetworkProfile)}
              disabled={disabled}
              className="w-full bg-surface-darker border border-slate-700 rounded p-3 text-sm text-white focus:outline-none focus:border-primary appearance-none cursor-pointer disabled:opacity-50"
            >
              {NETWORK_PROFILES.map((p) => (
                <option key={p.value} value={p.value}>
                  {p.label} — {p.description}
                </option>
              ))}
            </select>
            <span className="material-icons absolute right-3 top-1/2 -translate-y-1/2 text-text-faint text-sm pointer-events-none">
              expand_more
            </span>
          </div>
        </div>

        {/* Device Emulation */}
        <div className="space-y-2">
          <label className="text-[10px] font-mono uppercase tracking-widest text-text-faint">
            Device Emulation
          </label>
          <div className="relative">
            <select
              value={deviceProfile}
              onChange={(e) => onDeviceProfileChange(e.target.value as DeviceProfile)}
              disabled={disabled}
              className="w-full bg-surface-darker border border-slate-700 rounded p-3 text-sm text-white focus:outline-none focus:border-primary appearance-none cursor-pointer disabled:opacity-50"
            >
              {DEVICE_PROFILES.map((d) => (
                <option key={d.value} value={d.value}>
                  {d.label} — {d.description}
                </option>
              ))}
            </select>
            <span className="material-icons absolute right-3 top-1/2 -translate-y-1/2 text-text-faint text-sm pointer-events-none">
              expand_more
            </span>
          </div>
        </div>

        {/* Locale / Language */}
        <div className="space-y-2">
          <label className="text-[10px] font-mono uppercase tracking-widest text-text-faint">
            Locale / Language
          </label>
          <div className="relative">
            <select
              value={locale}
              onChange={(e) => onLocaleChange?.(e.target.value)}
              disabled={disabled}
              className="w-full bg-surface-darker border border-slate-700 rounded p-3 text-sm text-white focus:outline-none focus:border-primary appearance-none cursor-pointer disabled:opacity-50"
            >
              {LOCALE_PROFILES.map((l) => (
                <option key={l.value} value={l.value}>
                  {l.label} — {l.description}
                </option>
              ))}
            </select>
            <span className="material-icons absolute right-3 top-1/2 -translate-y-1/2 text-text-faint text-sm pointer-events-none">
              expand_more
            </span>
          </div>
        </div>

        <div className="h-px bg-primary/10" />

        {/* AI Task Instruction */}
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <label className="text-[10px] font-mono uppercase tracking-widest text-text-faint">
              AI Task Instruction
            </label>
            <div className="flex gap-2">
              {[
                { label: 'Signup Flow', text: 'Go to /signup. Create account with valid credentials. Verify success.' },
                { label: 'Checkout Stress', text: 'Add random item to cart. Proceed to checkout. Trigger 3 validation errors then fix.' },
                { label: 'Exploratory', text: 'Browse homepage for 2 minutes. Click 5 random links. Report dead ends.' },
              ].map((template) => (
                <button
                  key={template.label}
                  type="button"
                  onClick={() => !disabled && onAiInstructionChange(template.text)}
                  disabled={disabled}
                  className="text-[10px] uppercase tracking-wider text-primary hover:text-white border border-primary/20 hover:border-primary px-2 py-0.5 rounded transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {template.label}
                </button>
              ))}
            </div>
          </div>
          <textarea
            value={aiInstruction}
            onChange={(e) => onAiInstructionChange(e.target.value)}
            disabled={disabled}
            placeholder="e.g., Navigate to the sign-up page and complete registration..."
            className="w-full bg-surface-darker border border-slate-700 rounded p-3 text-sm font-mono text-white placeholder:text-text-faint/50 focus:outline-none focus:border-primary resize-none h-20 disabled:opacity-50"
          />
        </div>

        {/* Footer stats */}
        <div className="flex justify-between pt-2 border-t border-primary/10">
          <div className="text-center">
            <div className="text-[9px] font-mono uppercase tracking-widest text-text-faint">Est. Bandwidth</div>
            <div className="text-xs font-mono text-text-secondary">4 Mbps</div>
          </div>
          <div className="text-center">
            <div className="text-[9px] font-mono uppercase tracking-widest text-text-faint">Proxy Region</div>
            <div className="text-xs font-mono text-text-secondary">US-East</div>
          </div>
          <div className="text-center">
            <div className="text-[9px] font-mono uppercase tracking-widest text-text-faint">Tunnel</div>
            <div className="text-xs font-mono text-success">Secure</div>
          </div>
        </div>
      </div>
    </PanelCard>
  );
}
