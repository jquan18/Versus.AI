'use client';

import React, { useEffect, useState } from 'react';

interface AlertToastData {
  id: number;
  channel: string;
  severity: string;
  team: string;
  timestamp: number;
}

interface AlertToastProps {
  toasts: AlertToastData[];
  onDismiss: (id: number) => void;
}

const SEVERITY_COLORS: Record<string, string> = {
  P0: 'border-red-500 bg-red-500/10 text-red-400',
  P1: 'border-orange-500 bg-orange-500/10 text-orange-400',
  P2: 'border-yellow-500 bg-yellow-500/10 text-yellow-400',
  LIVE: 'border-cyan-500 bg-cyan-500/10 text-cyan-400',
  SUMMARY: 'border-green-500 bg-green-500/10 text-green-400',
  STARTED: 'border-blue-500 bg-blue-500/10 text-blue-400',
  ERROR: 'border-red-700 bg-red-700/10 text-red-500',
  CI: 'border-purple-500 bg-purple-500/10 text-purple-400',
};

const SEVERITY_ICONS: Record<string, string> = {
  P0: 'error',
  P1: 'warning',
  P2: 'info',
  LIVE: 'bolt',
  SUMMARY: 'assessment',
  STARTED: 'rocket_launch',
  ERROR: 'error_outline',
  CI: 'build',
};

export type { AlertToastData };

export default function AlertToast({ toasts, onDismiss }: AlertToastProps) {
  return (
    <div className="fixed top-4 right-4 z-50 flex flex-col gap-2 pointer-events-none">
      {toasts.map((toast) => (
        <ToastItem key={toast.id} toast={toast} onDismiss={onDismiss} />
      ))}
    </div>
  );
}

function ToastItem({ toast, onDismiss }: { toast: AlertToastData; onDismiss: (id: number) => void }) {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    // Animate in
    requestAnimationFrame(() => setVisible(true));

    // Auto-dismiss after 3s
    const timer = setTimeout(() => {
      setVisible(false);
      setTimeout(() => onDismiss(toast.id), 300);
    }, 3000);

    return () => clearTimeout(timer);
  }, [toast.id, onDismiss]);

  const colorClass = SEVERITY_COLORS[toast.severity] || SEVERITY_COLORS.LIVE;
  const icon = SEVERITY_ICONS[toast.severity] || 'notifications';

  return (
    <div
      onClick={() => {
        setVisible(false);
        setTimeout(() => onDismiss(toast.id), 300);
      }}
      className={`pointer-events-auto cursor-pointer flex items-center gap-3 px-4 py-3 rounded-lg border backdrop-blur-md shadow-2xl transition-all duration-300 ${colorClass} ${
        visible ? 'opacity-100 translate-x-0' : 'opacity-0 translate-x-8'
      }`}
    >
      <span className="material-icons text-lg">{icon}</span>
      <div className="flex flex-col">
        <span className="text-xs font-mono font-bold uppercase tracking-wider">
          Alert Sent
        </span>
        <span className="text-[10px] font-mono opacity-75">
          {toast.channel} ({toast.team})
        </span>
      </div>
    </div>
  );
}
