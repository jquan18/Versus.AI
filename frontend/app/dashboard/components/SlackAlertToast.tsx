'use client';

import React, { useEffect, useState } from 'react';

interface SlackToast {
  id: number;
  channel: string;
  severity: string;
  team: string;
  timestamp: number;
}

interface SlackAlertToastProps {
  toasts: SlackToast[];
  onDismiss: (id: number) => void;
}

const SEVERITY_COLORS: Record<string, string> = {
  P0: 'border-red-500 bg-red-500/10 text-red-400',
  P1: 'border-orange-500 bg-orange-500/10 text-orange-400',
  P2: 'border-yellow-500 bg-yellow-500/10 text-yellow-400',
  LIVE: 'border-cyan-500 bg-cyan-500/10 text-cyan-400',
  SUMMARY: 'border-green-500 bg-green-500/10 text-green-400',
};

const SEVERITY_ICONS: Record<string, string> = {
  P0: 'error',
  P1: 'warning',
  P2: 'info',
  LIVE: 'bolt',
  SUMMARY: 'assessment',
};

export type { SlackToast };

export default function SlackAlertToast({ toasts, onDismiss }: SlackAlertToastProps) {
  return (
    <div className="fixed top-4 right-4 z-50 flex flex-col gap-2 pointer-events-none">
      {toasts.map((toast) => (
        <ToastItem key={toast.id} toast={toast} onDismiss={onDismiss} />
      ))}
    </div>
  );
}

function ToastItem({ toast, onDismiss }: { toast: SlackToast; onDismiss: (id: number) => void }) {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    // Animate in
    requestAnimationFrame(() => setVisible(true));

    // Auto-dismiss after 4s
    const timer = setTimeout(() => {
      setVisible(false);
      setTimeout(() => onDismiss(toast.id), 300);
    }, 4000);

    return () => clearTimeout(timer);
  }, [toast.id, onDismiss]);

  const colorClass = SEVERITY_COLORS[toast.severity] || SEVERITY_COLORS.LIVE;
  const icon = SEVERITY_ICONS[toast.severity] || 'notifications';

  return (
    <div
      className={`pointer-events-auto flex items-center gap-3 px-4 py-3 rounded-lg border backdrop-blur-md shadow-2xl transition-all duration-300 ${colorClass} ${
        visible ? 'opacity-100 translate-x-0' : 'opacity-0 translate-x-8'
      }`}
    >
      <span className="material-icons text-lg">{icon}</span>
      <div className="flex flex-col">
        <span className="text-xs font-mono font-bold uppercase tracking-wider">
          Slack Alert Sent
        </span>
        <span className="text-[10px] font-mono opacity-75">
          {toast.channel} ({toast.team})
        </span>
      </div>
    </div>
  );
}
