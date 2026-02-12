'use client';

import React from 'react';

interface PanelCardProps {
  title?: string;
  icon?: string;
  children: React.ReactNode;
  className?: string;
}

export default function PanelCard({ title, icon, children, className = '' }: PanelCardProps) {
  return (
    <div className={`bg-surface-dark/80 backdrop-blur-sm border border-primary/20 rounded-xl p-5 shadow-lg ${className}`}>
      {title && (
        <div className="flex items-center gap-2 mb-6 border-b border-primary/10 pb-4">
          {icon && (
            <span className="material-icons text-primary/70 text-lg">{icon}</span>
          )}
          <h2 className="text-white font-bold tracking-wide uppercase text-sm">
            {title}
          </h2>
        </div>
      )}
      {children}
    </div>
  );
}
