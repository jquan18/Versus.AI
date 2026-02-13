'use client';

import React from 'react';

interface ViewportOverlay {
  type: 'target' | 'unknown' | 'error';
  position: { top: string; left: string; width: string; height: string };
  label: string;
}

interface SimulatedViewportProps {
  screenshot?: string;
  overlays?: ViewportOverlay[];
  resolution?: string;
  isCritical?: boolean;
}

const OVERLAY_COLORS: Record<string, string> = {
  target: 'border-primary bg-primary/10',
  unknown: 'border-warning bg-warning/10',
  error: 'border-danger bg-danger/10',
};

export default function SimulatedViewport({
  screenshot,
  overlays = [],
  resolution = '375x667',
  isCritical = false,
}: SimulatedViewportProps) {
  return (
    <div
      className={`relative aspect-[393/852] bg-black rounded overflow-hidden shadow-inner ${
        isCritical ? 'border border-danger/40' : 'border border-slate-700'
      }`}
    >
      {/* Screenshot */}
      {screenshot ? (
        <img
          src={screenshot}
          alt="Agent viewport"
          className="w-full h-full object-contain object-top opacity-80"
        />
      ) : (
        <div className="absolute inset-0 flex items-center justify-center">
          <div className="w-8 h-8 rounded-full bg-primary/10 animate-pulse" />
        </div>
      )}

      {/* Critical tint */}
      {isCritical && (
        <div className="absolute inset-0 bg-danger/10 z-[5]" />
      )}

      {/* Scanlines overlay */}
      <div className="scanlines absolute inset-0 z-10 opacity-60" />

      {/* CRT overlay */}
      <div className="crt-overlay absolute inset-0 z-20" />

      {/* AI detection overlays */}
      {overlays.map((overlay, i) => (
        <div
          key={i}
          className={`absolute border-2 z-10 ${OVERLAY_COLORS[overlay.type] || OVERLAY_COLORS.target}`}
          style={{
            top: overlay.position.top,
            left: overlay.position.left,
            width: overlay.position.width,
            height: overlay.position.height,
          }}
        >
          <div className="absolute -top-4 left-0 bg-primary text-black text-[8px] px-1 font-bold whitespace-nowrap">
            {overlay.label}
          </div>
        </div>
      ))}

      {/* Resolution label */}
      <span className="absolute bottom-1 right-2 text-[8px] text-primary/50 font-mono z-30">
        {resolution}
      </span>
    </div>
  );
}
