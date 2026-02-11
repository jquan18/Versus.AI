import React from 'react';
import type { Persona, AgentUpdate } from '../../lib/types';
import AgentCard from './AgentCard';

/** Strip trailing slashes so keys match regardless of Pydantic HttpUrl normalization */
function normalizeUrl(url: string): string {
  return url.replace(/\/+$/, '');
}

/** Extract domain name from URL */
function getDomain(url: string): string {
  try {
    return new URL(url).hostname.replace('www.', '');
  } catch {
    return url;
  }
}

interface AgentGridProps {
  personas: Persona[];
  agentUpdates: Record<string, AgentUpdate>;
  derivUrl: string;
  competitorUrl: string;
  onViewLogs: (agentKey: string) => void;
  prevEmotionalStates?: Record<string, string>;
}

/**
 * Two-row layout matching the requested design:
 * Row 1: YOUR PRODUCT (Cyan/Teal theme) — all personas testing Deriv
 * Row 2: COMPETITOR (Purple theme) — all personas testing Competitor
 *
 * Each row shows N cards side-by-side (N = enabled personas count).
 * Height is calculated to fit within one viewport.
 */
export default function AgentGrid({
  personas,
  agentUpdates,
  derivUrl,
  competitorUrl,
  onViewLogs,
  prevEmotionalStates = {},
}: Readonly<AgentGridProps>) {
  const enabledPersonas = personas.filter((p) => p.enabled);
  const count = enabledPersonas.length;

  if (count === 0) return null;

  // Dynamic grid columns based on persona count
  const gridColsMap: Record<number, string> = {
    1: 'grid-cols-1',
    2: 'grid-cols-2',
    3: 'grid-cols-3',
    4: 'grid-cols-4',
  };
  const gridCols = gridColsMap[count] ?? 'grid-cols-3 lg:grid-cols-5';

  const derivDomain = getDomain(derivUrl);
  const compDomain = getDomain(competitorUrl);

  const renderRow = (
    siteLabel: string,
    siteColor: 'teal' | 'purple',
    url: string,
    domain: string,
  ) => {
    const isTeal = siteColor === 'teal';
    const dotBg = isTeal ? 'bg-teal' : 'bg-purple';
    const textColor = isTeal ? 'text-teal' : 'text-purple';
    const borderColor = isTeal ? 'border-teal/20' : 'border-purple/20';
    const bgColor = isTeal ? 'bg-teal/5' : 'bg-purple/5';

    return (
      <div className="flex flex-col gap-2 min-h-0 flex-1">
        {/* Section header */}
        <div className={`flex items-center gap-3 px-3 py-1.5 rounded-lg border ${borderColor} ${bgColor} shrink-0`}>
          <span className={`w-2.5 h-2.5 rounded-full ${dotBg} shadow-sm`} />
          <span className={`text-xs font-bold ${textColor} uppercase tracking-wider`}>
            {siteLabel}
          </span>
          <span className="text-[10px] text-text-faint font-mono truncate">{domain}</span>
        </div>

        {/* Cards grid */}
        <div className={`grid ${gridCols} gap-3 flex-1 min-h-0`}>
          {enabledPersonas.map((persona) => {
            const key = `${persona.name}-${normalizeUrl(url)}`;
            return (
              <AgentCard
                key={key}
                persona={persona}
                siteLabel={siteLabel}
                siteColor={siteColor}
                update={agentUpdates[key]}
                onViewLogs={() => onViewLogs(key)}
                prevEmotionalState={prevEmotionalStates[key]}
              />
            );
          })}
        </div>
      </div>
    );
  };

  return (
    <div className="flex flex-col gap-3 h-full min-h-0">
      {renderRow('Your Product', 'teal', derivUrl, derivDomain)}
      {renderRow('Competitor', 'purple', competitorUrl, compDomain)}
    </div>
  );
}
