'use client';

import React, { useState, useEffect, useRef } from 'react';
import { useChat } from '@ai-sdk/react';
import { DefaultChatTransport } from 'ai';
import type { Persona, TestTarget, NetworkProfile, DeviceProfile } from '../../lib/types';
import PanelCard from './PanelCard';

interface MissionChatProps {
  // Current state (read)
  runMode: 'live' | 'ci';
  targets: TestTarget[];
  networkProfile: NetworkProfile;
  deviceProfile: DeviceProfile;
  aiInstruction: string;
  locale: string;
  personas: Persona[];
  enabledPersonas: Persona[];
  canStart: boolean;
  disabled?: boolean;
  // Mutation callbacks
  onTargetsChange: (targets: TestTarget[]) => void;
  onNetworkProfileChange: (profile: NetworkProfile) => void;
  onDeviceProfileChange: (profile: DeviceProfile) => void;
  onAiInstructionChange: (instruction: string) => void;
  onLocaleChange: (locale: string) => void;
  onTogglePersona: (id: string, enabled: boolean) => void;
  onStartTest: () => void;
}

export default function MissionChat({
  runMode,
  targets,
  networkProfile,
  deviceProfile,
  aiInstruction,
  locale,
  personas,
  enabledPersonas,
  canStart,
  disabled = false,
  onTargetsChange,
  onNetworkProfileChange,
  onDeviceProfileChange,
  onAiInstructionChange,
  onLocaleChange,
  onTogglePersona,
  onStartTest,
}: MissionChatProps) {
  const [input, setInput] = useState('');
  const processedToolCallsRef = useRef<Set<string>>(new Set());
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const isCiMode = runMode === 'ci';

  const { messages, sendMessage, error, status } = useChat({
    transport: new DefaultChatTransport({
      api: '/api/chat',
    }),
    onError: (error) => {
      console.error('[MissionChat] useChat error:', error);
    },
    onFinish: (message) => {
      console.log('[MissionChat] Message finished:', message);
    },
  });

  type ChatMessage = (typeof messages)[number];

  const welcomeMessage = React.useMemo<ChatMessage>(() => {
    return {
      id: 'welcome',
      role: 'assistant',
      parts: [
        {
          type: 'text',
          text: `Mission Control online. Ready to configure your tactical operation.

Current status:
• ${targets.length} target${targets.length !== 1 ? 's' : ''} configured
• ${enabledPersonas.length} agent${enabledPersonas.length !== 1 ? 's' : ''} armed
• Network: ${networkProfile} | Device: ${deviceProfile}

How can I assist with mission setup?

Examples:
→ "Test deriv.com vs exness on mobile 4G"
→ "Enable Margaret and Alex"
→ "Switch to desktop and use 3G"`,
        },
      ],
    } as ChatMessage;
  }, [targets.length, enabledPersonas.length, networkProfile, deviceProfile]);

  const displayedMessages = React.useMemo<ChatMessage[]>(() => {
    return [welcomeMessage, ...messages];
  }, [welcomeMessage, messages]);

  // Auto-scroll to bottom when new messages arrive
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [displayedMessages]);
  
  // Debug: Log messages and state changes
  const isLoading = status === 'submitted' || status === 'streaming';

  useEffect(() => {
    console.log('[MissionChat] State update:', {
      messagesCount: messages.length,
      isLoading,
      status,
      hasError: !!error,
      error: error?.message,
    });
  }, [messages, isLoading, status, error]);

  // Client-side tool sync - process tool calls and update state
  useEffect(() => {
    for (const msg of messages) {
      if (msg.role !== 'assistant') continue;

      for (const part of msg.parts) {
        // Type guard for tool parts
        if (!('toolCallId' in part) || !('state' in part)) continue;
        if (part.state !== 'output-available') continue;

        const toolCallId = (part as any).toolCallId;
        if (processedToolCallsRef.current.has(toolCallId)) continue;
        processedToolCallsRef.current.add(toolCallId);

        // Handle update_tactical_setup
        if (part.type === 'tool-update_tactical_setup') {
          const args = (part as any).input;
          
          if (args.targets) {
            // Map to TestTarget format with generated IDs
            const newTargets: TestTarget[] = args.targets.map((t: { name: string; url: string }) => {
              // Normalize URL (add https:// if missing)
              let url = t.url.trim();
              if (!url.startsWith('http://') && !url.startsWith('https://')) {
                url = 'https://' + url;
              }
              return {
                id: crypto.randomUUID(),
                name: t.name,
                url: url,
                type: 'url' as const,
              };
            });
            onTargetsChange(newTargets);
          }

          if (args.networkProfile) {
            onNetworkProfileChange(args.networkProfile as NetworkProfile);
          }

          if (args.deviceProfile) {
            onDeviceProfileChange(args.deviceProfile as DeviceProfile);
          }

          if (args.aiInstruction) {
            onAiInstructionChange(args.aiInstruction);
          }

          if (args.locale) {
            onLocaleChange(args.locale);
          }
        }

        // Handle update_roster
        if (part.type === 'tool-update_roster') {
          const args = (part as any).input;
          const { enable = [], disable = [] } = args;

          // Match persona names (case-insensitive)
          for (const name of enable) {
            const persona = personas.find(p => 
              p.name.toLowerCase() === name.toLowerCase()
            );
            if (persona && !persona.enabled) {
              onTogglePersona(persona.id, true);
            }
          }

          for (const name of disable) {
            const persona = personas.find(p => 
              p.name.toLowerCase() === name.toLowerCase()
            );
            if (persona && persona.enabled) {
              onTogglePersona(persona.id, false);
            }
          }
        }
      }
    }
  }, [messages, personas, onTargetsChange, onNetworkProfileChange, onDeviceProfileChange, onAiInstructionChange, onLocaleChange, onTogglePersona]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    
    console.log('[MissionChat] handleSubmit called', {
      inputLength: input.trim().length,
      disabled,
      isCiMode,
      runMode,
    });
    
    if (!input.trim()) {
      console.log('[MissionChat] Input is empty, returning');
      return;
    }
    if (disabled) {
      console.log('[MissionChat] Component is disabled, returning');
      return;
    }
    if (isCiMode) {
      console.log('[MissionChat] CI mode is active, returning');
      return;
    }

    console.log('[MissionChat] Sending message:', input);
    
    // Send message with current config state in body
    try {
      sendMessage(
        { text: input },
        {
          body: {
            configState: {
              targets,
              networkProfile,
              deviceProfile,
              aiInstruction,
              locale,
              personas: personas.map(p => ({
                id: p.id,
                name: p.name,
                enabled: p.enabled,
                archetype: p.archetype,
              })),
            },
          },
        }
      );
      console.log('[MissionChat] sendMessage called successfully');
    } catch (error) {
      console.error('[MissionChat] Error calling sendMessage:', error);
    }
    setInput('');
  };

  return (
    <PanelCard title="Mission Control" icon="support_agent">
      <div className="flex flex-col h-[600px]">
        {isCiMode && (
          <div className="mb-3 rounded-lg border border-primary/10 bg-surface-darker/60 px-3 py-2 text-[10px] font-mono uppercase tracking-widest text-text-faint">
            CI mode active. Mission configuration is read-only.
          </div>
        )}
        {/* Error display */}
        {error && (
          <div className="mb-3 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm text-red-400">
            <strong>Error:</strong> {error.message || 'Failed to send message'}
          </div>
        )}
        
        {/* Loading indicator */}
        {isLoading && (
          <div className="mb-3 rounded-lg border border-primary/10 bg-surface-darker/60 px-3 py-2 text-xs text-text-faint">
            Processing...
          </div>
        )}
        
        {/* Chat messages area */}
        <div className="flex-1 overflow-y-auto space-y-3 mb-4 pr-2">
          {displayedMessages.map((message) => (
            <div
              key={message.id}
              className={`flex ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
                <div
                  className={`max-w-[85%] rounded-lg px-4 py-2 ${
                    message.role === 'user'
                      ? 'bg-primary/20 border border-primary/30'
                      : 'bg-surface-darker border border-primary/10'
                  }`}
                >
                {!message.parts || message.parts.length === 0 ? (
                  <div className="text-sm text-text-faint/50 italic">
                    Loading...
                  </div>
                ) : (
                  message.parts.map((part, i) => {
                    switch (part.type) {
                      case 'text':
                        return (
                          <div key={i} className="text-sm text-white leading-relaxed">
                            {part.text || '(empty response)'}
                          </div>
                        );
                      // Tool parts are invisible to user but trigger state updates
                      default:
                        return null;
                    }
                  })
                )}
              </div>
            </div>
          ))}
          <div ref={messagesEndRef} />
        </div>

        {/* Input form */}
        <form onSubmit={handleSubmit} className="space-y-3">
          <div className="flex gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Enter mission parameters..."
              disabled={disabled || isCiMode}
              className="flex-1 bg-surface-darker border border-primary/20 rounded-lg px-4 py-2 text-sm text-white placeholder-text-faint/40 focus:outline-none focus:border-primary/50 focus:ring-1 focus:ring-primary/30 disabled:opacity-50 disabled:cursor-not-allowed font-mono"
            />
            <button
              type="submit"
              disabled={!input.trim() || disabled || isCiMode}
              className="px-4 py-2 bg-primary/20 border border-primary/30 rounded-lg text-white hover:bg-primary/30 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
            >
              <span className="material-icons text-lg">send</span>
            </button>
          </div>

          <div className="h-px bg-primary/10" />

          {/* Authorization text */}
          <p className="text-[10px] font-mono text-primary/40 text-center">
            {'// AUTHORIZATION REQUIRED //'}
          </p>

          {/* INITIATE SIEGE button */}
          <button
            type="button"
            onClick={onStartTest}
            disabled={!canStart || disabled}
            className="group relative w-full overflow-hidden rounded-lg bg-primary p-4 text-center font-bold text-white shadow-glow-lg hover:scale-[1.02] active:scale-[0.98] transition-transform cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:scale-100 animate-pulse-glow"
          >
            {/* Scanline texture inside button */}
            <div className="scanlines absolute inset-0 opacity-[0.08] pointer-events-none" />
            <div className="relative flex items-center justify-center gap-2">
              <span className="material-icons">stars</span>
              <span className="tracking-widest uppercase">Initiate Siege</span>
            </div>
          </button>

          {/* Disclaimer */}
          <p className="text-[9px] font-mono text-text-faint/50 text-center">
            By initiating, you authorize autonomous agents to navigate and test the specified targets.
            All actions are logged and auditable.
          </p>
        </form>
      </div>
    </PanelCard>
  );
}
