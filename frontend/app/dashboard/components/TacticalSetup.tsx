'use client';

import React from 'react';
import PanelCard from './PanelCard';
import { NETWORK_PROFILES, DEVICE_PROFILES, LOCALE_PROFILES } from '../../lib/constants';
import type { NetworkProfile, DeviceProfile, TestTarget } from '../../lib/types';

interface TacticalSetupProps {
  targets: TestTarget[];
  onTargetsChange: (targets: TestTarget[]) => void;
  controlTargetId: string | null;
  onControlTargetIdChange: (id: string | null) => void;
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

export default function TacticalSetup({
  targets,
  onTargetsChange,
  controlTargetId,
  onControlTargetIdChange,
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
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
  const createTarget = (): TestTarget => ({
    id: (globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random()}`).slice(0, 8),
    url: '',
    name: '',
    type: 'url',
  });

  const updateTarget = (id: string, patch: Partial<TestTarget>) => {
    onTargetsChange(targets.map((t) => (t.id === id ? { ...t, ...patch } : t)));
  };

  const setControl = (id: string | null) => {
    onControlTargetIdChange(id);
    onTargetsChange(targets.map((t) => ({ ...t, is_control: id === t.id })));
  };

  const removeTarget = (id: string) => {
    const next = targets.filter((t) => t.id !== id);
    onTargetsChange(next);
    if (controlTargetId === id) {
      onControlTargetIdChange(null);
    }
  };

  return (
    <PanelCard title="Tactical Setup" icon="tune">
      <div className="space-y-4">
        <div className="space-y-3">
          {targets.map((target, idx) => {
            const label = target.name?.trim() || `Target ${alphabet[idx] || idx + 1}`;
            const hasValue = target.url.trim().length > 0;
            return (
              <div key={target.id} className="border border-slate-800 rounded-lg p-3 space-y-2">
                <div className="flex items-center justify-between">
                  <label className="text-[10px] font-mono uppercase tracking-widest text-text-faint">
                    {label}
                  </label>
                  <div className="flex items-center gap-2">
                    <label className="text-[9px] font-mono uppercase tracking-wider text-text-faint flex items-center gap-1">
                      <input
                        type="radio"
                        name="control-target"
                        checked={controlTargetId === target.id}
                        onChange={() => setControl(target.id)}
                        disabled={disabled}
                      />
                      Control
                    </label>
                    <button
                      type="button"
                      onClick={() => removeTarget(target.id)}
                      disabled={disabled || targets.length <= 1}
                      className="text-[10px] uppercase tracking-wider text-danger hover:text-white border border-danger/20 hover:border-danger px-2 py-0.5 rounded transition-colors disabled:opacity-40"
                    >
                      Remove
                    </button>
                    <span
                      className={`text-[9px] font-mono font-bold uppercase tracking-wider px-1.5 py-0.5 rounded ${hasValue
                        ? 'text-success bg-success/10'
                        : 'text-warning bg-warning/10'
                        }`}
                    >
                      {hasValue ? 'VERIFIED' : 'PENDING'}
                    </span>
                  </div>
                </div>
                <div className="grid grid-cols-1 gap-2">
                  <input
                    type="text"
                    value={target.name || ''}
                    onChange={(e) => updateTarget(target.id, { name: e.target.value })}
                    disabled={disabled}
                    placeholder={`Name (${label})`}
                    className="w-full bg-surface-darker border border-slate-700 rounded p-2 text-sm font-mono text-white placeholder:text-text-faint/50 focus:outline-none focus:border-primary"
                  />
                  <div className="flex gap-2">
                    <select
                      value={target.type || 'url'}
                      onChange={(e) => updateTarget(target.id, { type: e.target.value as 'url' | 'branch' })}
                      disabled={disabled}
                      className="w-32 bg-surface-darker border border-slate-700 rounded p-2 text-sm text-white focus:outline-none focus:border-primary appearance-none"
                    >
                      <option value="url">URL</option>
                      <option value="branch">Branch</option>
                    </select>
                    <input
                      type="url"
                      value={target.url}
                      onChange={(e) => updateTarget(target.id, { url: e.target.value })}
                      disabled={disabled}
                      placeholder="https://example.com"
                      className="flex-1 bg-surface-darker border border-slate-700 rounded p-2 text-sm font-mono text-white placeholder:text-text-faint/50 focus:outline-none focus:border-primary"
                    />
                  </div>
                  {target.type === 'branch' && (
                    <input
                      type="text"
                      value={target.branch || ''}
                      onChange={(e) => updateTarget(target.id, { branch: e.target.value })}
                      disabled={disabled}
                      placeholder="Branch name (e.g., feature/signup-flow)"
                      className="w-full bg-surface-darker border border-slate-700 rounded p-2 text-sm font-mono text-white placeholder:text-text-faint/50 focus:outline-none focus:border-primary"
                    />
                  )}
                </div>
              </div>
            );
          })}
          <button
            type="button"
            onClick={() => onTargetsChange([...targets, createTarget()])}
            disabled={disabled}
            className="w-full text-[11px] uppercase tracking-wider text-primary hover:text-white border border-primary/20 hover:border-primary px-3 py-2 rounded transition-colors disabled:opacity-50"
          >
            Add Target
          </button>
          <button
            type="button"
            onClick={() => setControl(null)}
            disabled={disabled || !controlTargetId}
            className="w-full text-[10px] uppercase tracking-wider text-text-faint hover:text-white border border-slate-700 hover:border-slate-500 px-3 py-2 rounded transition-colors disabled:opacity-40"
          >
            Clear Control
          </button>
        </div>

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
