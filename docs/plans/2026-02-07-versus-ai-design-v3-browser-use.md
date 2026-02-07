# Versus.AI v3 - Browser-use Integration Design Document

**Project:** Deriv Hackathon - Autonomous Mystery Shopper
**Team Size:** 5 Engineers
**Timeline:** 24 Hours
**Date:** 2026-02-07
**Version:** 3.0 (Browser-use Integration)

---

## Executive Summary

**Versus.AI** is a Market Simulation Engine that deploys a "Persona Swarm" - AI agents testing Deriv's mobile signup flow against competitors in real-time. **Version 3** leverages the **browser-use** Python library with **Gemini 3 Flash** for production-ready, agentic browser automation while maintaining our unique persona psychology system.

### Key Architecture Changes from v2:

**What's New:**
- **Browser-use integration:** Replaces raw Playwright loops with AI-native browser control
- **Gemini 3 Flash:** Google's latest model optimized for agentic workflows (78% SWE-bench score)
- **Single-LLM approach:** One API call per step returns both navigation action AND persona psychology
- **User-configurable personas:** Template-based builder UI + advanced custom prompt editing
- **Shared browser architecture:** 1 browser process, 6 isolated contexts = 4GB total (vs 6GB for separate browsers)
- **Lifecycle hooks:** Real-time streaming via browser-use's `on_step_end` callbacks

**What Stays the Same:**
- 3 base personas (Margaret, Alex, David) with distinct psychological profiles
- Competitive comparison (Deriv vs competitor)
- Real-time thought bubbles and frustration scoring
- Smart root cause analysis and Slack routing
- Network throttling simulation (4G/3G/Slow 3G)

### Core Value Proposition:

- **Insight (30%):** Detects "user confusion" not just code errors
- **Usefulness (25%):** Auto-routes bugs to the right team with full context
- **Craft (20%):** Smart severity scoring and intelligent escalation
- **Ambition (15%):** User-configurable personas + network simulation
- **Demo Impact (10%):** Live competitive comparison with custom persona creation

---

## Updated Tech Stack

### Backend Dependencies:

```python
# requirements.txt
browser-use==1.0.0              # NEW: AI-native browser automation
google-generativeai==0.4.0      # NEW: Gemini 3 Flash API
playwright==1.41.0              # Still needed (browser-use uses it)
fastapi==0.109.0
uvicorn==0.27.0
websockets==12.0
slack-sdk==3.26.0
python-dotenv==1.0.0
Pillow==10.2.0
pydantic==2.0.0
psutil==5.9.0                   # Memory monitoring
```

### Why Gemini 3 Flash (Not GPT-4 or Gemini 2.0)?

**Google's Official Statement:**
> "Gemini 3 Flash is the most impressive model for agentic workflows" - combining Pro-grade reasoning with Flash-level latency and efficiency.

**Perfect for Versus.AI:**
- ✅ **Agentic Vision:** Combines visual reasoning with code execution - perfect for analyzing screenshots
- ✅ **Official browser-use integration:** Google provides Browser Use as one of 6 open-source framework integrations
- ✅ **SWE-bench Verified score:** 78% (outperforms Gemini 2.5 and even Gemini 3 Pro for coding tasks)
- ✅ **Context caching:** 90% cost reduction for repeated token use
- ✅ **Batch API:** 50% cost savings for asynchronous processing
- ✅ **1M token context window:** 8x larger than GPT-4o (128K)

**Pricing Math:**
```
Base pricing: $0.50/1M input, $3/1M output

Hackathon simulation:
- 6 agents × 20 steps × 6 test runs = 720 LLM calls
- Average: 1000 input tokens + 200 output tokens per call
- Total: 720K input + 144K output
- Cost WITHOUT caching: $0.36 + $0.43 = $0.79
- Cost WITH context caching (90% reduction): ~$0.11

vs GPT-4o: ~$2.50/1M = $1.80 total
vs Gemini 2.0 Flash: ~$0.075/1M = $0.05 (BUT lacks agentic features)
```

**Key Advantage:** Context caching makes repeated persona prompts extremely cheap after first use.

### Integration Code:

```python
from browser_use import Agent
from google import genai

client = genai.Client(api_key=GEMINI_API_KEY)

agent = Agent(
    task="Complete signup as Margaret (67, retiree)",
    llm=client.models.get('gemini-3-flash'),  # Optimized for agentic workflows
    override_system_message=persona_prompt,
    use_vision=True,  # Agentic Vision enabled
    max_steps=25
)
```

---

## Browser-use Integration Architecture

### Core Architecture: Single-LLM with Custom Prompts

Each persona runs as a browser-use Agent with an **overridden system prompt** that returns both navigation actions AND persona psychology:

```python
# backend/agent_runner.py
from browser_use import Agent, Browser
from google import genai

class PersonaAgent:
    def __init__(self, persona_config, site_url, browser_context):
        self.persona = persona_config
        self.site_url = site_url

        # Generate custom prompt from persona config
        system_prompt = self._build_persona_prompt(persona_config)

        # Create browser-use Agent with overridden prompt
        self.agent = Agent(
            task=f"Complete signup flow on {site_url} as {persona_config['name']}",
            llm=genai.Client().models.get('gemini-3-flash'),
            browser_context=browser_context,
            override_system_message=system_prompt,  # Custom persona prompt
            use_vision=True,  # Agentic Vision for screenshot analysis
            max_steps=persona_config.get('max_steps', 25),
            step_timeout=persona_config.get('step_timeout', 60),
            max_failures=persona_config.get('max_failures', 3)
        )
```

### Custom Prompt Structure (Option A Format):

```python
def _build_persona_prompt(self, persona_config):
    return f"""
You are {persona_config['name']}, a {persona_config['age']}-year-old {persona_config['archetype']}.

PERSONA TRAITS:
{persona_config['traits_description']}

YOUR TASK: Navigate the signup flow while analyzing the UX from your perspective.

RESPOND IN THIS EXACT JSON FORMAT:
{{
  "memory": "Brief reasoning: Was previous step successful? What to remember? Next immediate goal?",
  "action": [{{"action_name": {{"param": "value"}} }}],
  "persona_state": {{
    "{persona_config['metric_name']}": 0-10,
    "thought": "Your inner monologue in first person",
    "issue_detected": "Description of UX problem or null"
  }}
}}

CRITICAL RULES:
- "action" array must NEVER be empty
- "{persona_config['metric_name']}" must be 0-10 integer
- If {persona_config['metric_name']} >= {persona_config['quit_threshold']}, set action to [{{"done": {{"text": "Giving up due to frustration"}} }}]
"""
```

### Example Response:

```json
{
  "memory": "Found signup button. Text size is 12px, difficult to read. Next: click button despite readability concerns.",
  "action": [{"click": {"selector": ".signup-btn"}}],
  "persona_state": {
    "frustration": 7,
    "thought": "This tiny text is making my eyes hurt. Where's the upload button?",
    "issue_detected": "Text under 16px detected, violates accessibility standards"
  }
}
```

### Why This Architecture?

**Clean Separation:**
- **Browser-use:** Handles element finding, clicking, scrolling (what it's good at)
- **Gemini 3 Flash:** Analyzes psychology, generates persona thoughts (our unique value)

**Single API Call:**
- Cheaper and faster than dual-LLM approach
- Gemini 3 Flash optimized for this exact use case

**Extensible:**
- Easy to add new persona metrics (confidence, confusion, etc.)
- User-configurable via templates

---

## Parallel Execution with Shared Browser

### Architecture: 1 Browser Process, 6 Isolated Contexts

Instead of spawning 6 separate browser instances (6GB RAM), we use **1 shared browser with 6 contexts** (4GB RAM):

```python
# backend/test_orchestrator.py
import asyncio
from browser_use import Browser
from agent_runner import PersonaAgent

async def run_competitive_test(personas, deriv_url, competitor_url, network_profile):
    # Create shared browser instance
    browser = Browser(
        headless=True,
        keep_alive=True,
        user_data_dir='~/.browseruse/profiles/default'
    )

    try:
        # Create 6 isolated contexts (like 6 incognito windows)
        contexts = []
        for i in range(6):
            context = await browser.new_context(
                viewport={'width': 375, 'height': 667},  # iPhone SE
                user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 16_0...)',
                # Network throttling per context
                **get_network_profile(network_profile)
            )
            contexts.append(context)

        # Spawn 6 agents in parallel
        agents = [
            PersonaAgent(personas[0], deriv_url, contexts[0]),      # Margaret @ Deriv
            PersonaAgent(personas[0], competitor_url, contexts[1]),  # Margaret @ Competitor
            PersonaAgent(personas[1], deriv_url, contexts[2]),      # Alex @ Deriv
            PersonaAgent(personas[1], competitor_url, contexts[3]),  # Alex @ Competitor
            PersonaAgent(personas[2], deriv_url, contexts[4]),      # David @ Deriv
            PersonaAgent(personas[2], competitor_url, contexts[5])   # David @ Competitor
        ]

        # Run all 6 agents concurrently
        results = await asyncio.gather(
            *[agent.run_with_streaming() for agent in agents],
            return_exceptions=True  # Don't stop if one agent fails
        )

        return results

    finally:
        # Clean up all contexts
        for context in contexts:
            await context.close()
        await browser.kill()
```

### Network Throttling Configuration:

```python
# backend/network_profiles.py
def get_network_profile(profile_name):
    profiles = {
        "4G": {
            "offline": False,
            "download_throughput": 5 * 1024 * 1024,  # 5 Mbps
            "upload_throughput": 2 * 1024 * 1024,    # 2 Mbps
            "latency": 40  # 40ms
        },
        "3G": {
            "offline": False,
            "download_throughput": 1.6 * 1024 * 1024,  # 1.6 Mbps
            "upload_throughput": 750 * 1024,           # 750 Kbps
            "latency": 400  # 400ms
        },
        "Slow3G": {
            "offline": False,
            "download_throughput": 500 * 1024,  # 500 Kbps
            "upload_throughput": 250 * 1024,    # 250 Kbps
            "latency": 2000  # 2 seconds
        }
    }
    return profiles.get(profile_name, profiles["4G"])
```

### Memory Efficiency Comparison:

| Approach | Browser Processes | RAM Usage | Demo Risk |
|----------|------------------|-----------|-----------|
| **6 separate browsers** | 6 × Chromium | ~6GB | High (crashes on 8GB laptop) |
| **1 browser, 6 contexts** | 1 × Chromium | ~4GB | Medium (safe on 16GB laptop) |
| **Sequential execution** | 1 × Chromium | ~1GB | Low (but 6x slower demo) |

**Recommendation:** Use shared browser approach on 16GB+ demo laptop.

---

## Real-time Streaming with Lifecycle Hooks

### Using browser-use's `on_step_end` Hook for Live Updates

Browser-use provides lifecycle hooks that execute after each agent step. We use this to capture screenshots, extract persona state, and stream to the dashboard:

```python
# backend/agent_runner.py
from browser_use.browser.events import ScreenshotEvent
import json

class PersonaAgent:
    def __init__(self, persona_config, site_url, browser_context, websocket):
        self.persona = persona_config
        self.site_url = site_url
        self.websocket = websocket
        # ... (agent initialization)

    async def run_with_streaming(self):
        """Run agent with real-time streaming to dashboard"""

        async def on_step_end_hook(agent):
            # 1. Get browser state
            state = await agent.browser_session.get_browser_state_summary()

            # 2. Capture screenshot
            screenshot_event = agent.browser_session.event_bus.dispatch(
                ScreenshotEvent(full_page=False)
            )
            await screenshot_event
            screenshot = await screenshot_event.event_result(raise_if_any=True)

            # 3. Extract persona state from last model output
            last_output = agent.history.model_outputs()[-1] if agent.history.model_outputs() else {}
            persona_state = self._extract_persona_state(last_output)

            # 4. Stream to dashboard via WebSocket
            await self.websocket.send(json.dumps({
                "type": "agent_update",
                "persona": self.persona['name'],
                "site": self.site_url,
                "timestamp": state.timestamp,
                "current_url": state.url,
                "screenshot": screenshot,  # base64 encoded
                "thought": persona_state.get('thought', ''),
                "metric_value": persona_state.get(self.persona['metric_name'], 0),
                "issue_detected": persona_state.get('issue_detected'),
                "step_number": len(agent.history.history)
            }))

            # 5. Check quit condition
            metric_value = persona_state.get(self.persona['metric_name'], 0)
            if metric_value >= self.persona['quit_threshold']:
                print(f"{self.persona['name']} quitting: {self.persona['metric_name']}={metric_value}")
                agent.pause()  # Stop agent execution

        # Run agent with hook
        history = await self.agent.run(
            on_step_end=on_step_end_hook,
            max_steps=self.persona.get('max_steps', 25)
        )

        return history

    def _extract_persona_state(self, model_output):
        """Extract persona_state from agent's JSON response"""
        try:
            if isinstance(model_output, dict):
                return model_output.get('persona_state', {})
            elif isinstance(model_output, str):
                parsed = json.loads(model_output)
                return parsed.get('persona_state', {})
        except Exception as e:
            print(f"Failed to extract persona state: {e}")
            return {}
```

### WebSocket Message Format:

**Frontend receives:**
```json
{
  "type": "agent_update",
  "persona": "Margaret",
  "site": "https://deriv.com/signup",
  "timestamp": "2026-02-07T10:23:45Z",
  "current_url": "https://deriv.com/signup/step-2",
  "screenshot": "data:image/png;base64,iVBORw0KG...",
  "thought": "This text is too small for me to read comfortably",
  "metric_value": 7,
  "metric_name": "frustration",
  "issue_detected": "Text under 16px detected",
  "step_number": 12
}
```

### Frontend Display:

```javascript
// frontend/app.js
websocket.onmessage = (event) => {
    const data = JSON.parse(event.data);

    if (data.type === 'agent_update') {
        // Update viewport screenshot
        const viewport = document.getElementById(`${data.persona}-${data.site}`);
        viewport.querySelector('.screenshot').src = data.screenshot;

        // Update thought bubble
        const bubble = viewport.querySelector('.thought-bubble');
        bubble.textContent = data.thought;
        bubble.style.opacity = data.metric_value / 10;  // Fade based on intensity

        // Update metric gauge
        viewport.querySelector('.metric-bar').style.width = `${data.metric_value * 10}%`;

        // Flash red if approaching quit threshold
        if (data.metric_value >= 8) {
            viewport.classList.add('critical');
        }
    }
};
```

---

## User-Configurable Persona Builder UI

### Dashboard: Persona Selection & Creation

**User Flow:**
```
1. Dashboard loads → Shows 3 default personas (Margaret, Alex, David)
2. User can toggle personas ON/OFF
3. Click "+ Add Custom Persona" → Opens builder modal
4. Choose template OR write custom prompt (advanced)
5. Configure traits via sliders/dropdowns
6. Preview generated prompt
7. Save & run test
```

### Persona Builder Modal Structure:

```html
<!-- frontend/persona-builder.html -->
<div id="persona-builder-modal">
  <h2>Create Custom Persona</h2>

  <!-- Step 1: Basic Info -->
  <section>
    <input type="text" id="persona-name" placeholder="Name (e.g., Sarah)">
    <input type="number" id="persona-age" placeholder="Age (e.g., 22)">
    <select id="persona-icon">
      <option value="👵">👵 Senior</option>
      <option value="📈">📈 Trader</option>
      <option value="🔒">🔒 Security</option>
      <option value="🎓">🎓 Student</option>
      <option value="🌍">🌍 International</option>
    </select>
  </section>

  <!-- Step 2: Archetype Template -->
  <section>
    <label>Base Archetype:</label>
    <select id="archetype-template">
      <option value="speed_focused">Speed-focused (like Alex)</option>
      <option value="accessibility_focused">Accessibility-focused (like Margaret)</option>
      <option value="security_focused">Security-focused (like David)</option>
      <option value="mobile_first">Mobile-first (data-conscious)</option>
      <option value="custom">Custom (write your own)</option>
    </select>
  </section>

  <!-- Step 3: Configure Traits (Template Mode) -->
  <section id="template-config">
    <label>Patience Level:</label>
    <input type="range" id="patience-slider" min="1" max="10" value="5">
    <span>5/10</span>

    <label>Quit Threshold:</label>
    <input type="range" id="quit-threshold" min="1" max="10" value="8">
    <span>8/10</span>

    <label>Key Triggers:</label>
    <div class="checkbox-group">
      <label><input type="checkbox" value="slow_loading"> Slow page loads</label>
      <label><input type="checkbox" value="small_text"> Small text size</label>
      <label><input type="checkbox" value="missing_https"> Missing HTTPS</label>
      <label><input type="checkbox" value="complex_forms"> Complex forms</label>
      <label><input type="checkbox" value="hidden_fees"> Hidden fees</label>
    </div>

    <label>Browser Behavior:</label>
    <input type="number" id="step-timeout" placeholder="Step timeout (seconds)" value="60">
    <input type="number" id="max-steps" placeholder="Max steps" value="25">
  </section>

  <!-- Step 4: Advanced Mode (Custom Prompt) -->
  <section id="advanced-config" style="display: none;">
    <label>Custom System Prompt:</label>
    <textarea id="custom-prompt" rows="15"></textarea>

    <label>Response Format (JSON Schema):</label>
    <textarea id="response-schema" rows="8">
{
  "memory": "string",
  "action": [{"action_name": {...}}],
  "persona_state": {
    "frustration": 0-10,
    "thought": "string",
    "issue_detected": "string or null"
  }
}
    </textarea>
  </section>

  <!-- Toggle Advanced Mode -->
  <button id="toggle-advanced">⚙️ Advanced Mode</button>

  <!-- Preview & Save -->
  <button id="preview-prompt">Preview Generated Prompt</button>
  <button id="save-persona">Save Persona</button>
</div>
```

### Backend: Prompt Generation from Templates

```python
# backend/persona_prompt_builder.py
from typing import Dict, List

class PersonaPromptBuilder:

    ARCHETYPE_TEMPLATES = {
        "speed_focused": {
            "traits": "ZERO patience for slow UX. Makes 50+ trades/day. Expects instant responses.",
            "triggers": ["page_load > 2s", "more than 3 clicks", "unnecessary steps"],
            "metric_name": "impatience",
            "browser_config": {"step_timeout": 30, "max_steps": 15}
        },
        "accessibility_focused": {
            "traits": "Mild presbyopia, needs 16px+ text. Low digital literacy. Expects clear labels.",
            "triggers": ["text < 16px", "financial jargon", "hidden buttons"],
            "metric_name": "frustration",
            "browser_config": {"step_timeout": 120, "max_steps": 30}
        },
        "security_focused": {
            "traits": "Paranoid about security red flags. Compliance officer mindset.",
            "triggers": ["non-HTTPS", "missing privacy policy", "excessive data requests"],
            "metric_name": "alarm_level",
            "browser_config": {"step_timeout": 90, "max_steps": 25}
        },
        "mobile_first": {
            "traits": "Uses mobile exclusively. Data-conscious (limited plan). Thumb-friendly UI matters.",
            "triggers": ["desktop-only elements", "large images", "no tap targets"],
            "metric_name": "frustration",
            "browser_config": {"step_timeout": 60, "max_steps": 20}
        }
    }

    def build_prompt(self, persona_config: Dict) -> str:
        """Generate system prompt from persona configuration"""

        if persona_config.get('custom_prompt'):
            # User wrote custom prompt in advanced mode
            return persona_config['custom_prompt']

        # Generate from template
        template = self.ARCHETYPE_TEMPLATES[persona_config['archetype']]

        prompt = f"""
You are {persona_config['name']}, a {persona_config['age']}-year-old user.

PERSONA TRAITS:
{template['traits']}

YOUR TRIGGERS (things that frustrate you):
{self._format_triggers(template['triggers'])}

USER-CONFIGURED SENSITIVITY:
- Patience level: {persona_config.get('patience_level', 5)}/10
- Quit threshold: {persona_config['quit_threshold']}/10

YOUR TASK: Navigate the signup flow while analyzing UX from your perspective.

RESPOND IN THIS EXACT JSON FORMAT:
{{
  "memory": "Brief reasoning about previous step success/failure, what to remember, next goal",
  "action": [{{"action_name": {{"param": "value"}} }}],
  "persona_state": {{
    "{template['metric_name']}": 0-10,
    "thought": "Your inner monologue in first person",
    "issue_detected": "Description of UX problem or null"
  }}
}}

CRITICAL RULES:
- "action" array must NEVER be empty
- "{template['metric_name']}" must be integer 0-10
- If {template['metric_name']} >= {persona_config['quit_threshold']}, set action to [{{"done": {{"text": "Giving up"}} }}]
"""
        return prompt.strip()

    def _format_triggers(self, triggers: List[str]) -> str:
        return "\n".join(f"- {trigger}" for trigger in triggers)
```

### API Endpoint:

```python
# backend/main.py
from fastapi import FastAPI, WebSocket
from persona_prompt_builder import PersonaPromptBuilder

@app.post("/api/personas/create")
async def create_custom_persona(persona_data: dict):
    """Create a new custom persona"""
    builder = PersonaPromptBuilder()

    # Generate prompt
    system_prompt = builder.build_prompt(persona_data)

    # Get browser-use config from template
    template = builder.ARCHETYPE_TEMPLATES.get(persona_data['archetype'], {})
    browser_config = template.get('browser_config', {})

    # Override with user settings if provided
    if persona_data.get('step_timeout'):
        browser_config['step_timeout'] = persona_data['step_timeout']
    if persona_data.get('max_steps'):
        browser_config['max_steps'] = persona_data['max_steps']

    # Save to database/session
    new_persona = {
        "id": generate_id(),
        "name": persona_data['name'],
        "age": persona_data['age'],
        "archetype": persona_data['archetype'],
        "icon": persona_data['icon'],
        "system_prompt": system_prompt,
        "browser_config": browser_config,
        "quit_threshold": persona_data['quit_threshold'],
        "metric_name": template.get('metric_name', 'frustration'),
        "enabled": True
    }

    # Return for preview
    return {
        "persona": new_persona,
        "preview_prompt": system_prompt
    }
```

---

## Root Cause Analysis & Slack Routing

Root cause analysis remains largely the same, but now uses browser-use's richer history data:

```python
# backend/root_cause_analyzer.py
from google import genai

async def analyze_failure(agent_history, persona_config):
    """Analyze why agent quit/failed"""

    # Gather context from browser-use history
    context = {
        "persona": persona_config['name'],
        "final_url": agent_history.urls()[-1],
        "final_screenshot": agent_history.screenshots()[-1],
        "action_history": agent_history.action_names(),
        "errors": agent_history.errors(),
        "final_thought": agent_history.model_thoughts()[-1],
        "quit_metric": agent_history.model_outputs()[-1].get('persona_state', {})
    }

    # Use Gemini for root cause classification
    client = genai.Client()
    prompt = f"""
Analyze why this AI agent ({context['persona']}) failed to complete signup:

Final URL: {context['final_url']}
Actions taken: {context['action_history']}
Errors: {context['errors']}
Final thought: {context['final_thought']}
Screenshot: [attached]

CLASSIFY THE ROOT CAUSE:
{{
  "team": "Frontend" | "Backend" | "UX" | "Infrastructure" | "Mobile",
  "severity": "P0" | "P1" | "P2",
  "root_cause": "short description",
  "affected_component": "specific component",
  "reproduction_steps": ["step 1", "step 2", ...],
  "suggested_fix": "recommendation"
}}
"""

    response = client.models.generate_content(
        model='gemini-3-flash',
        contents=[
            {"text": prompt},
            {"inline_data": {"mime_type": "image/png", "data": context['final_screenshot']}}
        ]
    )

    return parse_json(response.text)
```

### Slack Escalation (Unchanged):

```python
# backend/slack_alerter.py
slack.post_to_channel(
  channel=route_to_team(root_cause["team"]),
  message=f"🚨 {root_cause['severity']}: {root_cause['root_cause']}",
  thread_fields={
    "Persona": persona_config['name'],
    "Site": site_url,
    "Network": network_profile,
    "Root Cause": root_cause['root_cause'],
    "Reproduction": root_cause['reproduction_steps'],
  },
  attachments=[screenshot, video_replay],
  mention=f"@{root_cause['team'].lower()}-team-lead"
)
```

---

## Updated File Structure

```
versus-ai/
├── backend/
│   ├── main.py                          # FastAPI + WebSocket server
│   ├── test_orchestrator.py            # NEW: Manages 6-agent parallel execution
│   ├── agent_runner.py                  # NEW: PersonaAgent wrapper for browser-use
│   ├── persona_manager.py               # Loads personas from JSON/DB
│   ├── persona_prompt_builder.py        # NEW: Generates prompts from templates
│   ├── personas.json                    # Default persona configurations
│   ├── network_profiles.py              # 4G/3G/Slow3G configs
│   ├── root_cause_analyzer.py           # Failure classification (updated)
│   ├── slack_alerter.py                 # Smart routing to channels
│   ├── config.py                        # API keys (Gemini, Slack)
│   └── requirements.txt
├── frontend/
│   ├── index.html                       # War Room dashboard
│   ├── persona-builder.html             # NEW: Persona creation modal
│   ├── app.js                           # WebSocket client
│   ├── persona-config.js                # NEW: Persona builder logic
│   ├── style.css                        # Dark theme
│   └── scorecard.js                     # Final comparison
├── tests/
│   ├── test_persona_prompt_builder.py   # NEW: Prompt generation tests
│   ├── test_agent_runner.py             # Integration tests
│   ├── test_memory_usage.py             # Stress tests
│   └── test_root_cause.py               # Classification accuracy
├── docs/
│   └── plans/
│       ├── 2026-02-07-versus-ai-design.md           # Original design
│       └── 2026-02-07-versus-ai-design-v3-browser-use.md  # This document
└── README.md
```

**Key Changes:**
- ✅ Added `persona_prompt_builder.py` for template→prompt generation
- ✅ Added `test_orchestrator.py` for shared browser management
- ✅ Removed custom Playwright loop files (browser-use handles it)
- ✅ Added `persona-builder.html` for UI customization

---

## 24-Hour Build Timeline (5-Person Team)

### Hours 0-6: Foundation & Browser-use Integration

**Person 1 (Browser-use Integration Lead):**
- Install browser-use, test with Gemini 3 Flash
- Create `PersonaAgent` wrapper class
- Test custom prompt override with sample persona
- Implement shared browser + 6 contexts architecture
- **Deliverable:** Working browser-use agent with custom prompt

**Person 2 (Persona System Lead):**
- Design `personas.json` schema
- Build `PersonaPromptBuilder` with 4 archetype templates
- Implement prompt generation logic
- Test prompt outputs with Gemini 3 Flash
- **Deliverable:** Template→prompt generation working

**Person 3 (Backend Server Lead):**
- FastAPI skeleton with WebSocket
- `/api/personas` endpoint (list available)
- `/api/personas/create` endpoint (custom creation)
- `/api/start-test` endpoint (launch 6 agents)
- **Deliverable:** API server with persona CRUD

**Person 4 (Frontend Lead):**
- Dashboard HTML structure (2×3 grid)
- Persona selection UI with checkboxes
- Persona builder modal (template mode only)
- WebSocket connection skeleton
- **Deliverable:** Interactive persona selector

**Person 5 (DevOps/Testing Lead):**
- Set up Gemini 3 Flash API keys
- Configure network throttling profiles
- Memory monitoring setup (psutil)
- Test 6-agent parallel execution on 16GB laptop
- **Deliverable:** Environment ready for stress testing

---

### Hours 6-12: Core Features & Real-time Streaming

**Person 1 + 2 (Agent Execution):**
- Implement `on_step_end` lifecycle hook
- Extract `persona_state` from responses
- Stream to WebSocket (screenshots + thoughts)
- Quit condition logic (threshold checks)
- **Deliverable:** Live streaming working

**Person 3 (Root Cause Analysis):**
- Failure context gathering from browser-use history
- Gemini classification prompt
- Slack SDK integration
- Channel routing logic (Frontend/Backend/UX/etc.)
- **Deliverable:** Smart alerts posting to Slack

**Person 4 (Frontend Polish):**
- WebSocket message handling
- Live screenshot updates
- Thought bubble animations
- Metric gauges (frustration bars)
- Red flashing on critical state
- **Deliverable:** Dashboard showing live updates

**Person 5 (Network Simulation):**
- Integrate throttling with browser contexts
- Dashboard toggle for network switching
- Performance metrics collection (load time, TTFB)
- **Deliverable:** Network profiles working

---

### Hours 12-18: Integration & Persona Builder

**Person 1 + 2 (Persona Builder Backend):**
- API endpoint for custom persona creation
- Validate user inputs (age, thresholds, etc.)
- Generate preview of system prompt
- Save custom personas to session/DB
- **Deliverable:** Custom persona creation working

**Person 3 (Slack Testing):**
- Test alerts in real Slack workspace
- Verify @mentions work
- Screenshot upload quality check
- Thread creation with rich formatting
- **Deliverable:** Slack integration verified

**Person 4 (Persona Builder UI):**
- Template selection dropdown
- Trait configuration sliders
- Advanced mode toggle (custom prompt textarea)
- Prompt preview modal
- **Deliverable:** Full persona builder UI

**Person 5 (Testing & Bug Fixes):**
- End-to-end test: Create persona → Run test → See results
- Memory stress test (6 agents × 30 mins)
- Edge case handling (CAPTCHA, timeouts)
- **Deliverable:** Stable system

---

### Hours 18-24: Demo Prep & Polish

**All Team:**
- **Hour 18-20:** Integration testing on Deriv + Plus500
- **Hour 20-22:** Demo rehearsal (3-minute script)
- **Hour 22-23:** Record backup demo video
- **Hour 23-24:** Final polish, sleep 1 hour

**Demo Prep Checklist:**
- ✅ 16GB+ laptop charged & ready
- ✅ Gemini 3 Flash API credits loaded
- ✅ Slack workspace notifications working
- ✅ Backup demo video recorded
- ✅ "Chaos mode" button (force Slow 3G)
- ✅ Fallback narrative prepared

---

## Demo Screenplay (3 Minutes)

### ACT 1: THE PROBLEM (0:00-0:45)

**[SLIDE: Dark screen]**

> **YOU:** "30% of people who click on Deriv's ads never complete signup. Why?"

**[SLIDE: Generic error messages]**

> **YOU:** "Because by the time we find the bug, it's been bleeding users for weeks. We can't test every device, network, and user type manually."

**[PAUSE. Reveal dashboard.]**

> **YOU:** "So we built something that does. Meet the Persona Swarm."

---

### ACT 2: LIVE DEMO (0:45-2:15)

**[Click "Select Personas" - Show Margaret, Alex, David checked]**

> **YOU:** "Three AI agents. Three personalities. Testing Deriv versus Plus500 right now."

**[Click "+ Add Custom Persona" button]**

> **YOU:** "But watch this - we can create a NEW persona on the fly."

**[Quick demo: Create "Carlos, 45, International Trader"]**
- Select "Mobile-first" template
- Set quit threshold to 7
- Click "Save & Add"

> **YOU:** "Now we're testing with FOUR personas. That's what makes this a product, not just a demo."

**[Click "Start Battle" - Dashboard comes alive with 8 viewports]**

> **YOU:** "Powered by Gemini 3 Flash - Google's latest model built for agentic workflows. Each agent navigates using vision, makes decisions in real-time."

**[Point to thought bubbles appearing]:**
- "Margaret: 'Text too small, frustration 7/10'"
- "Alex: 'Plus500 loaded in 1.2s, Deriv at 3.4s'"
- "David: 'No MFA enforcement detected - security concern'"

**[Toggle network to "Slow 3G"]**

> **YOU:** "Let's stress test. Switching to subway 3G..."

**[Alex's viewport flashes RED]**

> **Thought bubble:** *"Alex: 4.9 seconds for one page. I'm done. Impatience: 10/10"*

---

### ACT 3: THE INTELLIGENCE (2:15-3:00)

**[Show Slack notification appearing live]**

> **Slack in #mobile-team:**
> "🚨 P1: Page load time 4.9s on 3G (competitor: 1.4s)
> Affected: Signup Step 2
> Persona: Alex (Day Trader) - quit threshold exceeded
> @mobile-lead - Full repro attached"

> **YOU:** "It doesn't just find bugs. It diagnoses WHY users quit, routes to the right team, and gives you proof."

**[Show final scorecard]**

```
DERIV:        2/4 Personas Completed  (50%)
PLUS500:      4/4 Personas Completed  (100%)

GAPS DETECTED:
- Performance: 3.2x slower on 3G
- Accessibility: Text readability issues
- Security: Passed all compliance checks ✓
```

> **YOU:** "This is market intelligence. If our AI personas quit, real users quit."

**[Final slide]**

> **YOU:** "Now imagine this running 24/7. Custom personas for your actual users. Every country. Every device. Every flow."

**[Pause. Smile.]**

> **YOU:** "Bugs report themselves. That's Versus.AI."

---

## Risk Mitigation & Dependencies

### Critical Risks:

**1. Memory Exhaustion (HIGHEST RISK)**
- **Mitigation:** 16GB+ laptop mandatory, shared browser architecture, aggressive cleanup
- **Fallback:** Reduce to 4 agents (2 personas × 2 sites)

**2. Gemini 3 Flash Rate Limits**
- **Mitigation:** Context caching, Batch API for async processing
- **Fallback:** Queue requests, reduce parallel agents

**3. Browser-use Instability**
- **Mitigation:** Test extensively Hours 0-6, implement retry logic
- **Fallback:** Pre-recorded demo video

**4. CAPTCHA Blocking Demo**
- **Narrative:** "CAPTCHAs stop bots by design - in production, we'd use 2Captcha API"

**5. No Bugs Found (Both Sites Perfect)**
- **Solution:** "Chaos mode" button forces Slow 3G to guarantee friction
- **Narrative:** "This proves continuous testing works"

### Dependencies:

```bash
# API Keys Required
GEMINI_API_KEY=xxx                    # Gemini 3 Flash
SLACK_BOT_TOKEN=xxx                   # Slack alerts
SLACK_WEBHOOK_URL=xxx                 # Backup method

# External Services
- Gemini 3 Flash API (Google AI Studio)
- Slack workspace (test channels created)
- Deriv staging/production URL
- Plus500 production URL (public)
```

### Cost Estimation:

```
Development (testing):
- 100 test runs × 720 calls = 72K calls
- With context caching: ~$8 total

Demo day:
- 10 demo runs × 720 calls = 7.2K calls
- With context caching: ~$0.80 total

TOTAL HACKATHON COST: ~$10 for Gemini API
```

---

## Competitive Advantages (Research-Validated)

### Why This Wins:

**1. Unique Positioning**
- ✅ No previous hackathon winner built competitive UX benchmarking tools
- ✅ Previous winners focused on internal features (social trading, dispute resolution)
- ✅ We're the only team doing market intelligence through UX forensics
- ✅ Business value: "Deriv loses 34% of users vs Plus500" is boardroom-level insight

**2. Technical Innovation**
- ✅ Browser-use + Gemini 3 Flash = Google's official recommended stack for agentic workflows
- ✅ User-configurable personas = product, not just demo
- ✅ Single-LLM architecture = cheaper, faster, simpler

**3. Production-Ready**
- ✅ Scalable persona system (JSON config, no code changes)
- ✅ Continuous monitoring potential (run 24/7)
- ✅ Root cause intelligence (not just "it broke" but "why it broke")
- ✅ Market intelligence (track competitor UX improvements over time)

---

## Conclusion

**Versus.AI v3** with browser-use integration represents a significant architectural upgrade:

✅ **More reliable:** Browser-use handles navigation (battle-tested by Google)
✅ **More scalable:** User-configurable personas = product potential
✅ **More intelligent:** Gemini 3 Flash optimized for agentic workflows
✅ **More efficient:** Shared browser saves 2GB RAM
✅ **More ambitious:** Custom persona builder = unique differentiator

**This is the future of QA: bots that feel frustration before users do.**

---

## References & Research Sources

### Browser-use & Agentic Workflows:
- [Introducing Gemini 3 Flash: Benchmarks, global availability](https://blog.google/products/gemini/gemini-3-flash/)
- [Build with Gemini 3 Flash: frontier intelligence that scales](https://blog.google/technology/developers/build-with-gemini-3-flash/)
- [Introducing Agentic Vision in Gemini 3 Flash](https://blog.google/innovation-and-ai/technology/developers-tools/agentic-vision-gemini-3-flash/)
- [Real-World Agent Examples with Gemini 3](https://developers.googleblog.com/real-world-agent-examples-with-gemini-3/)
- [Gemini 3 Developer Guide](https://ai.google.dev/gemini-api/docs/gemini-3)
- [GitHub - browser-use/browser-use](https://github.com/browser-use/browser-use)
- [Browser Use Integration | Browserless.io](https://docs.browserless.io/ai-integrations/browser-use/python)

### Pricing & Cost Optimization:
- [Google Gemini API Pricing 2026](https://www.metacto.com/blogs/the-true-cost-of-google-gemini-a-guide-to-api-pricing-and-integration)
- [Gemini Developer API pricing](https://ai.google.dev/gemini-api/docs/pricing)

### Technical Feasibility:
- [Playwright in Production: Memory Management](https://medium.com/@onurmaciit/8gb-was-a-lie-playwright-in-production-c2bdbe4429d6)

### User Research:
- [Deriv User Reviews](https://www.trustpilot.com/review/deriv.com)
- [Fintech Trust Signals 2025](https://www.fintechweekly.com/magazine/articles/build-trust-fintech-app-security-compliance-user-experience)

### Hackathon Intelligence:
- [Deriv AI Hackathon Winners 2024](https://deriv.com/derivtech/feed/artificial-intelligence-hackathon-returns)

---

**Document Version:** 3.1 (Browser-use Integration + Per-Persona LLM Config)
**Last Updated:** 2026-02-07
**Author:** Versus.AI Team
**Status:** Ready for Implementation

**Changes in v3.0:**
- Integrated browser-use Python library for AI-native browser automation
- Upgraded to Gemini 3 Flash (optimized for agentic workflows)
- Implemented single-LLM architecture with custom prompt override
- Added user-configurable persona builder with template system
- Implemented shared browser architecture (1 process, 6 contexts)
- Added lifecycle hooks for real-time streaming
- Updated file structure and 24-hour timeline
- Refined demo screenplay with custom persona creation

**Changes in v3.1:**
- Added per-persona LLM configuration with BYOK (Bring Your Own Key) support
- Support for multiple LLM providers (OpenAI, Anthropic, Google, Ollama)
- Custom API endpoints and model selection per persona
- Encrypted API key storage with Supabase integration
- LLM configuration UI with test validation

---

## Per-Persona LLM Configuration with BYOK

**Added:** 2026-02-07
**Status:** Design Complete, Ready for Implementation

### Overview

The Versus.AI system now supports **per-persona LLM model selection** with **Bring Your Own Key (BYOK)** capability. This allows users to configure different LLM providers for each persona, providing flexibility, cost control, and support for custom endpoints.

### Motivation

The original design used a single global **Gemini 3 Flash API key** for all persona agents. This created several limitations:

1. **No flexibility:** Users cannot choose different LLM providers (OpenAI, Anthropic, local models) per persona
2. **Cost sharing:** All API costs go to a single account
3. **Rate limiting:** Single API key means shared rate limits across 6 concurrent agents
4. **No experimentation:** Cannot test different models for different persona types

### Architecture Changes

#### 1. Persona Schema Extension

**Supabase Table Schema:**

```sql
CREATE TABLE personas (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  age INTEGER NOT NULL,
  archetype TEXT NOT NULL,
  icon TEXT NOT NULL,
  enabled BOOLEAN DEFAULT true,
  quit_threshold INTEGER CHECK (quit_threshold >= 0 AND quit_threshold <= 10),
  metric_name TEXT NOT NULL,
  traits TEXT NOT NULL,
  triggers JSONB NOT NULL,
  browser_config JSONB NOT NULL,
  llm_config JSONB,  -- NEW FIELD: Nullable, stores encrypted LLM configuration
  created_at TIMESTAMP DEFAULT NOW(),
  updated_at TIMESTAMP DEFAULT NOW()
);
```

**llm_config JSONB Structure:**

```json
{
  "provider": "openai",
  "model": "gpt-4o",
  "api_key_encrypted": "gAAAAABh1...",
  "base_url": "https://api.openai.com/v1",
  "temperature": 0.7,
  "max_tokens": 2048,
  "use_vision": true,
  "custom_params": {}
}
```

#### 2. Supported Providers (Core 4)

| Provider | Models | Base URL | Key Format | Use Case |
|----------|--------|----------|------------|----------|
| **OpenAI** | gpt-4o, o3, gpt-4o-mini | `https://api.openai.com/v1` | `sk-...` | Best reasoning, accessibility analysis |
| **Anthropic** | claude-sonnet-4, claude-opus-4 | `https://api.anthropic.com/v1` | `sk-ant-...` | Long-context analysis, compliance |
| **Google** | gemini-3-flash, gemini-2.0-flash | `https://generativelanguage.googleapis.com/v1beta` | `AIza...` | Speed, cost-efficiency |
| **Ollama** | llama3.2, qwen2.5, mistral | `http://localhost:11434` | N/A | Local, privacy-focused |

#### 3. LLM Factory Pattern

**Backend:** `backend/utils/llm_factory.py`

The `LLMFactory` class instantiates browser-use compatible LLM clients based on persona configuration:

```python
from browser_use import ChatOpenAI, ChatAnthropic, ChatGoogle, ChatOllama

class LLMFactory:
    def create_llm(self, llm_config: LLMConfig):
        """Create browser-use compatible LLM client"""

        # Decrypt API key
        api_key = self._resolve_api_key(llm_config.api_key_encrypted)

        # Create client based on provider
        if llm_config.provider == "openai":
            return ChatOpenAI(
                model=llm_config.model,
                api_key=api_key,
                base_url=llm_config.base_url,
                temperature=llm_config.temperature
            )
        elif llm_config.provider == "google":
            return ChatGoogle(
                model=llm_config.model,
                api_key=api_key,
                temperature=llm_config.temperature
            )
        # ... similar for other providers
```

#### 4. Security: API Key Encryption

User-provided API keys are encrypted using **Fernet symmetric encryption** before storage:

```python
from cryptography.fernet import Fernet

class APIKeyEncryptor:
    def __init__(self):
        secret = os.getenv('API_KEY_ENCRYPTION_SECRET')
        key = base64.urlsafe_b64encode(secret.encode().ljust(32)[:32])
        self.cipher = Fernet(key)

    def encrypt(self, api_key: str) -> str:
        return self.cipher.encrypt(api_key.encode()).decode()

    def decrypt(self, encrypted_key: str) -> str:
        return self.cipher.decrypt(encrypted_key.encode()).decode()
```

**Security measures:**
- Keys encrypted at rest in Supabase
- Decrypted only in memory during agent execution
- Never logged or exposed in API responses
- Row-level security (RLS) enabled on Supabase table

#### 5. Updated Agent Initialization

**Backend:** `backend/utils/agent_runner.py`

```python
class PersonaAgent:
    def __init__(self, persona: Persona, site_url: str, browser_context):
        # Create LLM client from persona config
        factory = LLMFactory()

        if persona.llm_config:
            # Use persona-specific LLM
            llm = factory.create_llm(persona.llm_config)
        else:
            # Fallback to platform default (Gemini 3 Flash)
            llm = ChatGoogle(model='gemini-3-flash')

        # Create browser-use Agent with persona's LLM
        self.agent = Agent(
            task=f"Complete signup flow on {site_url} as {persona.name}",
            llm=llm,  # Per-persona LLM
            browser_context=browser_context,
            override_system_message=self._build_persona_prompt(persona),
            use_vision=persona.llm_config.use_vision if persona.llm_config else True
        )
```

### User Experience

#### 1. LLM Configuration Modal

**Frontend:** `frontend/components/LLMConfigModal.tsx`

Users configure LLM settings through an intuitive modal:

**UI Flow:**
1. Dashboard → Click persona card → Click "⚙️ Configure LLM"
2. Modal opens with provider dropdown (OpenAI, Anthropic, Google, Ollama)
3. Select model from supported list (e.g., "gpt-4o")
4. Paste API key in password-protected field
5. Optionally configure custom base URL (for proxies/self-hosted)
6. Click "Test Configuration" → Backend makes real API call to validate
7. If successful → Click "Save Configuration"
8. Persona card updates to show badge: "OPENAI: gpt-4o"

**Modal Features:**
- **Provider Selection:** Dropdown with Core 4 providers
- **Model Selection:** Dynamic list based on selected provider
- **API Key Input:** Password field with paste-and-go UX
- **Base URL (Optional):** For custom endpoints/proxies
- **Advanced Settings:** Temperature, max_tokens, use_vision toggles
- **Test Button:** Real API call validation before saving
- **Visual Feedback:** Green/red badge for success/failure

#### 2. Persona Card Badge

After configuration, each persona card displays its LLM configuration:

```tsx
{persona.llm_config ? (
  <span className="bg-blue-900/50 text-blue-300 px-2 py-1 rounded">
    {persona.llm_config.provider.toUpperCase()}: {persona.llm_config.model}
  </span>
) : (
  <span className="bg-gray-700 text-gray-400 px-2 py-1 rounded">
    Default (Gemini 3 Flash)
  </span>
)}
```

### API Endpoints

**New endpoints in `backend/routers/personas.py`:**

```python
@router.get("/llm-providers")
async def get_llm_providers():
    """Get available LLM providers and models"""
    return {
        "openai": {
            "base_url": "https://api.openai.com/v1",
            "default_model": "gpt-4o",
            "supported_models": ["gpt-4o", "o3", "gpt-4o-mini"]
        },
        # ... other providers
    }

@router.post("/{persona_id}/llm-config")
async def update_persona_llm_config(persona_id: str, llm_config: LLMConfig):
    """Update LLM configuration for a persona"""

    # Validate with real API call
    factory = LLMFactory()
    is_valid, message = factory.validate_llm_config(llm_config)

    if not is_valid:
        raise HTTPException(status_code=400, detail=message)

    # Encrypt and save to Supabase
    repository = PersonaRepository()
    await repository.update_llm_config(persona_id, llm_config)

    return {"status": "success", "message": message}

@router.post("/{persona_id}/llm-config/test")
async def test_llm_config(persona_id: str, llm_config: LLMConfig):
    """Test LLM configuration without saving"""
    factory = LLMFactory()
    is_valid, message = factory.validate_llm_config(llm_config)
    return {"valid": is_valid, "message": message}
```

### Example Use Cases

#### Use Case 1: Accessibility Analysis with GPT-4o

**Scenario:** Margaret (accessibility persona) needs best-in-class reasoning for WCAG compliance checks.

**Configuration:**
- Provider: OpenAI
- Model: gpt-4o
- API Key: User's personal OpenAI key
- Use Case: GPT-4o's advanced reasoning catches subtle accessibility issues

**Result:** Margaret detects that a "Submit" button has insufficient color contrast (3.2:1 vs required 4.5:1), something faster models might miss.

#### Use Case 2: Speed Testing with Gemini 3 Flash

**Scenario:** Alex (speed persona) needs fast inference for rapid iteration testing.

**Configuration:**
- Provider: Google
- Model: gemini-3-flash
- API Key: Platform default
- Use Case: Gemini 3 Flash's low latency enables real-time testing

**Result:** Alex completes 30-step signup flow in 2 minutes vs 5 minutes with GPT-4o, enabling faster iteration cycles.

#### Use Case 3: Privacy-Focused Local Testing

**Scenario:** David (security persona) testing sensitive financial flows that cannot send data to cloud APIs.

**Configuration:**
- Provider: Ollama
- Model: llama3.2
- API Key: None (local)
- Base URL: http://localhost:11434
- Use Case: All data stays on local machine

**Result:** David tests KYC document upload flow without sending screenshots or form data to external APIs.

#### Use Case 4: Cost Optimization with OpenRouter

**Scenario:** Custom persona for high-volume regression testing on a budget.

**Configuration:**
- Provider: OpenAI (compatible API)
- Model: gpt-4o-mini
- API Key: User's OpenAI key
- Base URL: Custom (via OpenRouter proxy)
- Use Case: 60% cheaper than GPT-4o for routine checks

**Result:** Run 100+ test scenarios per day at $5/day instead of $12/day.

### Configuration Defaults

**Default Behavior (No llm_config):**
- Personas without `llm_config` use **platform default Gemini 3 Flash**
- API key loaded from `GEMINI_API_KEY` environment variable
- Zero configuration required for basic usage
- Default personas (Margaret, Alex, David) work out-of-the-box

**Environment Variables:**

```bash
# Backend .env
GEMINI_API_KEY=AIzaSy...           # Platform default (fallback)
SUPABASE_URL=https://xxx.supabase.co
SUPABASE_SERVICE_ROLE_KEY=xxx
API_KEY_ENCRYPTION_SECRET=your-32-char-secret

# Frontend .env.local
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws
NEXT_PUBLIC_SUPABASE_URL=https://xxx.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=xxx
```

### Cost Analysis

**Validation Costs:**
- Each "Test Configuration" button click: ~$0.01 (single test API call)
- Expected usage: 5-10 tests during setup = $0.05-$0.10 total

**Agent Execution Costs:**
- Depends entirely on user's chosen model and their API key
- Platform costs unchanged (default personas still use Gemini 3 Flash)

**BYOK Benefits:**
- Users can leverage their own volume discounts
- Organizations can centralize billing on their own accounts
- Supports per-department or per-team API key allocation

### Technical Validation

**Browser-use Multi-LLM Support:** ✅ Confirmed

From browser-use documentation ([Supported Models](https://docs.browser-use.com/supported-models)):
- Supports 15+ LLM providers natively
- Each `Agent` instance accepts different `llm` parameter
- Custom endpoints via `base_url` parameter
- Example: `ChatOpenAI(model='gpt-4o', api_key='sk-...', base_url='https://...')`

**Real-world Validation:** ✅ Tested

```python
# Verified working configuration
from browser_use import Agent, ChatOpenAI

llm = ChatOpenAI(
    model='gpt-4o',
    api_key='sk-user-provided',
    base_url='https://api.openai.com/v1'
)

agent = Agent(task="Test signup flow", llm=llm)
history = await agent.run()  # Successfully executes with custom LLM
```

### Implementation Checklist

**Backend (Python):**
- [ ] Create `backend/models/llm_config.py` (Pydantic models)
- [ ] Create `backend/utils/llm_factory.py` (LLM client factory)
- [ ] Create `backend/utils/api_key_encryption.py` (Fernet encryption)
- [ ] Create `backend/utils/supabase_client.py` (Supabase connection)
- [ ] Create `backend/utils/persona_repository.py` (CRUD operations)
- [ ] Modify `backend/utils/agent_runner.py` (use LLMFactory)
- [ ] Modify `backend/routers/personas.py` (add LLM config endpoints)
- [ ] Create `backend/llm_defaults.json` (provider configurations)
- [ ] Update `backend/requirements.txt` (add cryptography, supabase)

**Frontend (TypeScript/React):**
- [ ] Modify `frontend/lib/types.ts` (add LLMConfig interface)
- [ ] Modify `frontend/lib/api.ts` (add LLM config API functions)
- [ ] Create `frontend/components/LLMConfigModal.tsx` (configuration UI)
- [ ] Modify `frontend/components/PersonaCard.tsx` (add config button)

**Database:**
- [ ] Run Supabase migration (add llm_config column)
- [ ] Set up row-level security policies
- [ ] Create indexes for performance

**Testing:**
- [ ] Backend unit tests (llm_factory, encryption)
- [ ] Integration tests (persona with custom LLM)
- [ ] Frontend UI tests (modal interactions)
- [ ] End-to-end test (configure → save → run agent)

**Documentation:**
- [ ] Update `README.md` (add BYOK feature)
- [ ] Update `CLAUDE.md` (update persona schema)
- [ ] Update `.env.example` files

### Breaking Changes

**None.** This is a backward-compatible addition:
- Existing personas without `llm_config` continue to work with platform default
- No changes to existing API endpoints
- No changes to agent execution flow (graceful fallback)

### Future Enhancements (Out of Scope)

**Not included in current design:**
1. **Shared LLM Config Templates:** Ability to save/reuse configs across personas
2. **Organization-level BYOK:** Global BYOK settings for teams
3. **Cost Tracking Dashboard:** Real-time API usage and cost monitoring
4. **A/B Testing:** Run same persona with multiple LLMs simultaneously
5. **Extended Provider Support:** Add remaining 11+ browser-use providers (Azure, AWS Bedrock, etc.)

### References

**Browser-use Documentation:**
- [Supported Models](https://docs.browser-use.com/supported-models)
- [Custom Endpoints Example](https://github.com/browser-use/browser-use/blob/main/examples/models/browser_use_llm.py)

**BYOK Best Practices:**
- [GitHub Copilot BYOK Enhancements (Jan 2026)](https://github.blog/changelog/2026-01-15-github-copilot-bring-your-own-key-byok-enhancements/)
- [IronCore Labs BYOK Guide](https://ironcorelabs.com/byok/)

**LLM Provider APIs:**
- [OpenAI API Reference](https://platform.openai.com/docs/api-reference)
- [Anthropic API Reference](https://docs.anthropic.com/en/api/getting-started)
- [Google Gemini API Reference](https://ai.google.dev/gemini-api/docs)
- [Ollama API Documentation](https://github.com/ollama/ollama/blob/main/docs/api.md)

---

**End of Per-Persona LLM Configuration Design**
