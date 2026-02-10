import React from 'react';
import type { Persona, AgentUpdate } from '../../lib/types';
import AgentCard from './AgentCard';

/** Strip trailing slashes so keys match regardless of Pydantic HttpUrl normalization */
function normalizeUrl(url: string): string {
  return url.replace(/\/+$/, '');
}

interface AgentGridProps {
  personas: Persona[];
  agentUpdates: Record<string, AgentUpdate>;
  derivUrl: string;
  competitorUrl: string;
  onViewLogs: (agentKey: string) => void;
}

/**
 * 2-column paired grid: each enabled persona gets a Deriv card + Competitor card side by side.
 * Keys match the WebSocket format: `${persona.name}-${normalizedUrl}`
 */
export default function AgentGrid({
  personas,
  agentUpdates,
  derivUrl,
  competitorUrl,
  onViewLogs,
}: AgentGridProps) {
  const enabledPersonas = personas.filter((p) => p.enabled);

  if (enabledPersonas.length === 0) return null;

  return (
    <div className="space-y-4">
      {enabledPersonas.map((persona) => {
        const derivKey = `${persona.name}-${normalizeUrl(derivUrl)}`;
        const compKey = `${persona.name}-${normalizeUrl(competitorUrl)}`;

        return (
          <div key={persona.id} className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <AgentCard
              persona={persona}
              siteLabel="Deriv"
              siteColor="teal"
              update={agentUpdates[derivKey]}
              onViewLogs={() => onViewLogs(derivKey)}
            />
            <AgentCard
              persona={persona}
              siteLabel="Competitor"
              siteColor="purple"
              update={agentUpdates[compKey]}
              onViewLogs={() => onViewLogs(compKey)}
            />
          </div>
        );
      })}
    </div>
  );
}
