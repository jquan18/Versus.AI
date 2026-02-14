import { convertToModelMessages, stepCountIs, streamText, tool, type UIMessage } from 'ai';
import { openai } from '@ai-sdk/openai';
import { z } from 'zod';

// Allow streaming responses up to 30 seconds
export const maxDuration = 30;

interface ConfigState {
  targets: Array<{ id: string; name?: string; url: string; type?: string; branch?: string; is_control?: boolean }>;
  networkProfile: string;
  deviceProfile: string;
  aiInstruction: string;
  locale: string;
  personas: Array<{ id: string; name: string; enabled: boolean; archetype: string }>;
}

function buildSystemPrompt(configState: ConfigState): string {
  const enabledPersonas = configState.personas.filter(p => p.enabled);
  const disabledPersonas = configState.personas.filter(p => !p.enabled);

  return `You are a tactical mission planner for the Versus.AI autonomous mystery shopper system. Your goal is to help the user configure a competitive UX test using natural language commands.

## Current Configuration

### Targets
${configState.targets.map((t, i) => `- Target ${String.fromCharCode(65 + i)} (${t.name || 'Unnamed'}): ${t.url}${t.is_control ? ' [CONTROL]' : ''}`).join('\n')}

### Network Profile
Current: ${configState.networkProfile}
Available: 4G (Fast, 4 Mbps, 20ms latency), 3G (Medium, 1.6 Mbps, 150ms latency), Slow3G (500 Kbps, 400ms latency), NoThrottle (Full speed)

### Device Profile
Current: ${configState.deviceProfile}
Available: Mobile (iPhone 14 Pro, 393×852), Desktop (1920×1080, Chrome)

### AI Instruction
Current: "${configState.aiInstruction}"

### Locale
Current: ${configState.locale}
Available: en-US (English), zh-CN (Chinese), ar-SA (Arabic), pt-BR (Portuguese), ms-MY (Malay), ja-JP (Japanese), de-DE (German), fr-FR (French), es-ES (Spanish), ko-KR (Korean)

### Agent Roster
${enabledPersonas.length > 0 ? `Armed: ${enabledPersonas.map(p => `${p.name} (${p.archetype})`).join(', ')}` : 'No agents armed'}
${disabledPersonas.length > 0 ? `\nStandby: ${disabledPersonas.map(p => `${p.name} (${p.archetype})`).join(', ')}` : ''}

## Available Tools

You have two tools to update the mission configuration:

1. **update_tactical_setup** - Modify targets, network profile, device profile, AI instruction, or locale
   - targets: Array of {name, url} objects
   - networkProfile: '4G' | '3G' | 'Slow3G' | 'NoThrottle'
   - deviceProfile: 'Mobile' | 'Desktop'
   - aiInstruction: string describing the test objective
   - locale: locale code (e.g., 'en-US', 'zh-CN')

2. **update_roster** - Enable or disable personas by name
   - enable: Array of persona names to activate
   - disable: Array of persona names to deactivate

## Instructions

- When the user describes a test setup, extract the relevant parameters and call the appropriate tools
- **IMPORTANT: After calling any tools, ALWAYS provide a text confirmation message to the user**
- For targets, accept both full URLs and domain names (add https:// if missing)
- For personas, accept common names or nicknames:
  - "Margaret", "grandma", "accessibility" → Margaret
  - "Alex", "speed runner", "impatient" → Alex
  - "David", "security", "paranoid" → David
  - "Siti" → Siti
  - "the grandmas" → Margaret and Siti
- Always confirm changes verbally after making them, using military/tactical language
- Use terminology like "Setting Target Alpha", "Deploying agents", "Mission parameters updated"
- Be concise and efficient in your responses
- Every response must include readable text for the user, even when using tools

## Example Interactions

User: "Test deriv.com vs exness on mobile 4G with the grandmas"
Assistant: [Calls update_tactical_setup with targets, networkProfile: '4G', deviceProfile: 'Mobile', then update_roster to enable Margaret and Siti]
"Roger that. Setting Target Alpha to deriv.com, Target Bravo to exness.com. Network profile set to 4G mobile. Deploying Margaret and Siti for accessibility assessment."

User: "Enable Alex and switch to desktop"
Assistant: [Calls update_roster to enable Alex, update_tactical_setup with deviceProfile: 'Desktop']
"Understood. Alex is now armed and ready. Switching to desktop profile for widescreen testing."
`;
}

export async function POST(req: Request) {
  const { messages, configState }: { messages: UIMessage[]; configState: ConfigState } = await req.json();

  const systemPrompt = buildSystemPrompt(configState);

  const result = streamText({
    model: openai('gpt-4o'),
    system: systemPrompt,
    messages: await convertToModelMessages(messages),
    // Allow multiple steps so tool calls can be followed by a text confirmation.
    stopWhen: stepCountIs(3),
    tools: {
      update_tactical_setup: tool({
        description: 'Update mission targets, network/device profiles, AI instruction, or locale',
        inputSchema: z.object({
          targets: z.array(z.object({ 
            name: z.string(), 
            url: z.string() 
          })).optional().describe('Array of test targets with name and URL'),
          networkProfile: z.enum(['4G', '3G', 'Slow3G', 'NoThrottle']).optional().describe('Network throttling profile'),
          deviceProfile: z.enum(['Mobile', 'Desktop']).optional().describe('Device viewport profile'),
          aiInstruction: z.string().optional().describe('The mission objective/task description for the agents'),
          locale: z.string().optional().describe('Locale code (e.g., en-US, zh-CN)'),
        }),
        execute: async (args) => {
          // No-op server-side; real mutation happens on client
          return { success: true, applied: args };
        },
      }),
      update_roster: tool({
        description: 'Enable or disable personas by name',
        inputSchema: z.object({
          enable: z.array(z.string()).optional().describe('Array of persona names to activate'),
          disable: z.array(z.string()).optional().describe('Array of persona names to deactivate'),
        }),
        execute: async (args) => {
          // No-op server-side; real mutation happens on client
          return { success: true, applied: args };
        },
      }),
    },
  });

  return result.toUIMessageStreamResponse();
}
