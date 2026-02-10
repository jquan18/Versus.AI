import React from 'react';

interface EmptyStateProps {
  /** Heading text */
  title?: string;
  /** Description below the heading */
  description?: string;
}

/**
 * Centered placeholder shown when no test has been run yet.
 * Geometric icon with a short prompt.
 */
export default function EmptyState({
  title = 'No test results yet',
  description = 'Configure your personas and URLs above, then launch a test to see live agent activity here.',
}: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center py-20 text-center">
      {/* Abstract geometric icon */}
      <div className="relative mb-6">
        <div className="w-16 h-16 rounded-2xl bg-surface-active border border-border flex items-center justify-center">
          <svg
            xmlns="http://www.w3.org/2000/svg"
            className="h-7 w-7 text-text-faint"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={1.5}
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"
            />
          </svg>
        </div>
        {/* Decorative small circle */}
        <div className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-primary/20 border border-primary/30" />
      </div>

      <h3 className="text-sm font-semibold text-text-secondary mb-1">{title}</h3>
      <p className="text-xs text-text-faint max-w-xs">{description}</p>
    </div>
  );
}
