# Versus.AI

**Autonomous AI-Powered UX Testing Platform** -- Deploy persona swarms that experience your app like real users, detect UX issues in real-time, and auto-generate code fixes with one-click GitHub PRs.

[![Next.js](https://img.shields.io/badge/Next.js-16.1-black?logo=next.js)](https://nextjs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.109-009688?logo=fastapi)](https://fastapi.tiangolo.com/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.0-blue?logo=typescript)](https://www.typescriptlang.org/)
[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## What is Versus.AI?

Versus.AI simulates **real users with distinct personalities** testing your web application. Instead of generic automated tests, you get insights like:

> _"Margaret (67, retiree) quit at step 3 because text was too small (12px)"_
> _"Alex (32, day trader) abandoned signup after 4.9s load time on 3G"_
> _"David (45, compliance officer) flagged missing HTTPS on form submit"_

**Key Innovation:** AI agents don't just click buttons -- they **experience frustration**, detect UX issues in real-time, and explain **why** users quit in human terms. When issues are found, the system **automatically investigates your source code**, generates precise fixes with diffs, and can create GitHub PRs -- all without human intervention.

---

## System Architecture Overview

Versus.AI operates as a closed-loop autonomous testing ecosystem with four interconnected layers:

```
                        Developer pushes code
                               |
                               v
 +------------------------------------------------------------------+
 |                     1. CI/CD PIPELINE                             |
 |  GitHub Webhook --> Clone --> Build --> Serve --> Run AI Agents    |
 +------------------------------------------------------------------+
            |                                         |
            v                                         v
 +--------------------+                  +--------------------------+
 | 2. DASHBOARD       |  <-- WebSocket   | 3. AI AGENT SWARM        |
 |  Live viewports    |     real-time    |  Margaret (Accessibility) |
 |  Thought streams   |     streaming    |  Alex (Speed)             |
 |  Metric bars       |                  |  David (Security)         |
 |  CI build status   |                  |  Custom personas...       |
 +--------------------+                  +--------------------------+
            |                                         |
            v                                         v
 +------------------------------------------------------------------+
 |                 4. INVESTIGATION & FIX ENGINE                      |
 |  Root Cause Analysis --> Code Investigation --> Fix Generation     |
 |  --> Code Diffs --> One-Click Accept --> GitHub PR/Issue           |
 +------------------------------------------------------------------+
            |                                         |
            v                                         v
 +--------------------+                  +--------------------------+
 | 5. MCP SERVER      |                 | 6. NOTIFICATIONS          |
 |  27 tools for IDE  |                 |  Telegram (team-routed)   |
 |  Claude Code       |                 |  GitHub PR comments       |
 |  Cursor / VS Code  |                 |  GitHub Check Runs        |
 +--------------------+                 +--------------------------+
```

---

## How It Works: Complete End-to-End Flow

### Phase 1: Test Initiation

Tests can be triggered three ways:

| Trigger | How | Entry Point |
|---------|-----|-------------|
| **Dashboard** | User clicks "Start Battle" in the war room | `POST /api/tests/start` |
| **CI/CD** | GitHub push/PR/release fires a webhook | `POST /api/webhooks/github` |
| **MCP** | AI agent (Claude Code, Cursor) calls `start_test` | MCP stdio transport |

Regardless of trigger, the system follows the same pipeline.

### Phase 2: Agent Deployment (The Persona Swarm)

When a test starts, the **TestOrchestrator** spawns parallel AI agents -- one per persona per target URL. For a typical 3-persona, 2-target test, that's **6 agents** running simultaneously:

```
                     TestOrchestrator
                           |
            +--------------+--------------+
            |              |              |
       Margaret x2      Alex x2       David x2
       (Deriv +        (Deriv +       (Deriv +
        Competitor)     Competitor)    Competitor)
```

Each agent gets:
- A **real Chrome subprocess** (not Chromium -- bypasses Cloudflare fingerprinting)
- **Network throttling** (4G at 4Mbps, 3G at 1.6Mbps, or Slow3G at 500Kbps)
- **Device emulation** (Mobile 375x667, Desktop 1920x1080, Tablet, etc.)
- A **persona-specific LLM prompt** that defines personality, triggers, and quit threshold
- **CAPTCHA solving** capability (multi-provider cascade: FlareSolverr -> CapSolver -> 2Captcha -> AI Vision)

The agent uses **browser-use** (AI-native Playwright wrapper) to navigate your app like a real user would. The LLM decides what to click, what to type, and critically -- **when to get frustrated and quit**.

### Phase 3: Real-Time Streaming

As agents navigate, every action is broadcast via WebSocket:

```
Agent Action --> WebSocket Broadcast --> Dashboard Updates
                                    --> Telegram Live Alerts
```

Each update contains:

| Field | Description |
|-------|-------------|
| `screenshot` | Base64-encoded viewport capture |
| `thought` | Agent's inner monologue (_"This CAPTCHA is impossible to read..."_) |
| `metric_value` | Frustration/Impatience/Alarm level (0-10 scale) |
| `issue_detected` | UX problem found (if any) |
| `emotional_state` | Current emotional progression (calm -> annoyed -> frustrated -> breaking) |
| `step_number` | Current step in the flow |
| `current_url` | What page the agent is on |

The **Dashboard** renders this as a live war room:
- **Agent Grid** -- side-by-side viewport cards showing screenshots, thought bubbles, and metric bars
- **Mission Chat** -- chronological feed of all agent thoughts across all personas
- **Metric Bars** -- animated frustration/impatience/alarm gauges that fill up in real-time

When a metric exceeds the persona's **quit threshold** (e.g., Margaret quits at 8/10 frustration), the agent stops and records a quit reason.

### Phase 4: Root Cause Analysis

Once all agents complete (or quit), the **RootCauseAnalyzer** processes every detected issue:

```
Raw Issues from Agents
         |
         v
  AI Root Cause Analysis (LLM-powered)
         |
         +-- Team Classification: Frontend / Backend / UX / Infrastructure / Mobile
         +-- Severity Scoring: P0 (critical) / P1 (high) / P2 (medium)
         +-- Affected Component: specific element/page identified
         +-- Reproduction Steps: exact steps to recreate
         +-- Suggested Fix: concrete recommendation
         +-- Historical Context: semantic search for recurring patterns
         +-- Occurrence Count: how many times this issue has been seen
```

Issues are deduplicated using **semantic similarity search** -- if the same button-contrast issue was detected last week, it's flagged as recurring with historical context.

### Phase 5: Investigation Pipeline (LangGraph)

This is where Versus.AI goes beyond detection into **autonomous code investigation**. When fixes are requested (automatically in CI or manually from dashboard), the system:

```
Root Cause
    |
    v
Category Mapping (css_styling, accessibility, navigation, performance, etc.)
    |
    v
Clone Repository (if CI project)
    |
    v
Parallel Tracer Execution (up to 10 concurrent tracers)
    |
    +-- CSS Tracer: scans stylesheets for font-size, color-contrast, layout issues
    +-- Accessibility Tracer: runs WCAG 2.1 AA audit
    +-- Navigation Tracer: checks routing, redirects, 404s
    +-- Performance Tracer: identifies slow loads, timeouts
    +-- Form Tracer: validates form handling, submission errors
    +-- Security Tracer: checks XSS, injection, CSRF
    +-- Mobile Tracer: tests responsive design
    +-- Server Error Tracer: inspects API/backend issues
    |
    v
Tracer Reports (file paths, line numbers, evidence)
    |
    v
AI Fix Generation
```

Each tracer produces a **structured report** with:
- Exact file paths and line numbers
- Code snippets showing the problem
- Confidence score
- Recommended fix category

### Phase 6: Fix Generation & Code Diffs

The **FixGenerator** takes tracer reports and produces concrete code patches:

```
Tracer Report: "Font size 12px in SignupForm.tsx:47"
                        |
                        v
              AI Fix Generation (LLM)
                        |
                        v
                  FixProposal {
                    proposal_id: "FIX-ABC12345",
                    issue_text: "Text under 16px detected",
                    severity: "P1",
                    affected_component: "signup-form > email-input",
                    code_fixes: [
                      {
                        file_path: "components/SignupForm.tsx",
                        language: "typescript",
                        code_before: "<input className='text-sm' />",
                        code_after:  "<input className='text-base' />",
                        explanation: "Increased font size from 14px to 16px for WCAG 2.1 AA compliance"
                      }
                    ],
                    verification_steps: [
                      "Open signup page",
                      "Inspect email input font size",
                      "Verify 16px or larger"
                    ]
                  }
```

The dashboard renders these as **interactive code diffs** using Monaco Editor with syntax highlighting, showing exactly what changed and why.

### Phase 7: One-Click Resolution

From the dashboard's **Fix Review** panel, the user can:

| Action | What Happens |
|--------|--------------|
| **Accept Fix** | Fix is marked as accepted; if CI project, changes are auto-merged |
| **Refuse Fix** | Fix is dismissed with optional reason |
| **Create GitHub Issue** | Auto-generates a detailed bug report with reproduction steps, screenshots, and severity |
| **Create GitHub PR** | Auto-generates a pull request with the code changes, linked to the issue |

**GitHub Issue auto-generated:**
```markdown
## Bug Report: Text under 16px detected

**Severity:** P1
**Component:** signup-form > email-input
**Detected by:** Margaret (Accessibility Persona)

### Reproduction Steps
1. Navigate to /signup
2. Inspect email input
3. Observe font-size: 14px

### Root Cause
Font size is too small for users with visual impairments.

### Suggested Fix
Update `text-sm` class to `text-base` (16px).
```

**GitHub PR auto-generated:**
```markdown
## Fix: Increase font size for accessibility

Fixes #123

### Changes
- Updated email input font size from 14px to 16px
- Meets WCAG 2.1 AA guidelines
```

### Phase 8: Feedback Loop (CI Re-test)

When the fix PR is merged, the CI pipeline triggers again automatically:

```
Fix PR Merged --> GitHub Push Event --> Webhook --> CI Pipeline
    --> Re-test with same personas --> Verify issue resolved
    --> Post updated results to PR --> Close linked issue
```

This creates a **fully autonomous feedback loop**: detect -> investigate -> fix -> verify.

---

## CI/CD Pipeline: Deep Dive

### Webhook Processing

When GitHub fires a webhook, the backend processes it through a multi-stage pipeline:

```
GitHub Event (push/pull_request/release)
         |
         v
  Signature Verification (HMAC-SHA256)
         |
         v
  Event Filtering
    - Push: check if branch matches trigger_branches
    - PR: check if action is opened/synchronize/reopened
    - Release: check if trigger_on_release is enabled
         |
         v
  Create ci_run record (status: "queued")
         |
         v
  Launch CIPipeline in background (asyncio task)
```

### Build Pipeline Stages

```
Stage 1: CLONING
  |-- Check for preview deployment (Vercel/Netlify preview URLs)
  |-- If no preview: git clone --depth 1 <repo> <temp-dir>
  |-- Checkout specific commit SHA
  |
Stage 2: FRAMEWORK DETECTION
  |-- Scan for next.config.* --> Next.js
  |-- Scan for vite.config.* --> Vite
  |-- Detect package manager (npm/yarn/pnpm/bun)
  |
Stage 3: BUILDING
  |-- Install dependencies (npm install / yarn / pnpm install)
  |-- Build project (npm run build)
  |-- Timeout: 5 minutes (configurable)
  |
Stage 4: SERVING
  |-- Allocate dynamic port (PortManager)
  |-- Start dev server (next start / vite preview)
  |-- Health check polling until 200 OK
  |
Stage 5: TESTING
  |-- Run persona agents against localhost:<port>
  |-- Stream results via WebSocket (if user is watching)
  |-- Aggregate results across all agents
  |
Stage 6: REPORTING
  |-- Root cause analysis
  |-- Fix generation (optional)
  |-- Post PR comment with results table
  |-- Create GitHub Check Run (pass/fail)
  |-- Send Telegram alerts (team-routed)
  |-- Auto-create GitHub Issues for P0/P1 bugs
  |
Stage 7: CLEANUP
  |-- Kill dev server process
  |-- Delete temp directory
  |-- Release port
```

### GitHub PR Comment Format

When triggered by a pull request, results are posted directly as a PR comment:

```
## Versus.AI Test Results

### Completion Rates
| Target | Rate | Issues |
|--------|------|--------|
| Your App | 67% (2/3) | 3 issues |
| Competitor | 100% (3/3) | 0 issues |

### Critical Issues (P0)
- **Signup button not visible on mobile** -- Margaret quit at step 4
  (Frustration: 9/10)

### High Priority (P1)
- **4.9s load time on 3G** -- Alex quit at step 2
  (Impatience: 10/10)

### Per-Persona Results
| Persona | Your App | Competitor |
|---------|----------|------------|
| Margaret (Accessibility) | QUIT (step 4) | Completed |
| Alex (Speed) | QUIT (step 2) | Completed |
| David (Security) | Completed | Completed |
```

---

## MCP Server: IDE & AI Agent Integration

The MCP (Model Context Protocol) server exposes **27 tools** that allow any compatible AI agent or IDE to interact with Versus.AI programmatically.

### What is MCP?

MCP is a protocol that lets AI coding assistants (Claude Code, Cursor, VS Code + Copilot) call external tools. Versus.AI's MCP server means you can run tests, investigate issues, and generate fixes **without leaving your IDE**.

### Configuration

Add to your Claude Code or Cursor MCP config:

```json
{
  "mcpServers": {
    "versus-ai": {
      "command": "python",
      "args": ["backend/mcp/stdio_runner.py"],
      "cwd": "/path/to/versus-ai"
    }
  }
}
```

### Available Tools (27 total)

**Test Tools (8)** -- Run and monitor tests from your IDE

| Tool | Description |
|------|-------------|
| `start_test` | Launch a competitive test with selected personas and targets |
| `stop_test` | Stop a running test |
| `get_test_status` | Check test progress (running/completed/failed) |
| `get_test_results` | Get complete results with root causes and agent data |
| `get_test_evaluation` | Get quality metrics (5-dimension radar chart data) |
| `get_agent_history` | Get full thought history for a specific agent |
| `create_test_schedule` | Schedule recurring test runs (cron-style) |
| `list_test_schedules` | List all active schedules |

**CI Tools (5)** -- Manage CI/CD from your IDE

| Tool | Description |
|------|-------------|
| `connect_repo` | Connect a GitHub repository and install webhook |
| `configure_project` | Set test config (personas, targets, triggers) |
| `trigger_ci_test` | Manually trigger a CI run for any branch/SHA |
| `get_ci_runs` | List CI run history for a project |
| `get_ci_results` | Get detailed results for a specific CI run |

**Fix Tools (4)** -- Generate and apply fixes

| Tool | Description |
|------|-------------|
| `generate_fixes` | Generate AI code fixes for detected issues |
| `list_fixes` | List all fix proposals for a test run |
| `create_github_issue` | Create a GitHub issue from a fix proposal |
| `create_github_pr` | Create a GitHub PR with the fix code changes |

**Issue Tools (5)** -- Historical issue management

| Tool | Description |
|------|-------------|
| `list_issues` | List issues with filters (team, severity, resolved) |
| `get_issue_trends` | Get statistics and trend data |
| `get_recurring_issues` | Find issues that keep coming back |
| `search_similar_issues` | Semantic similarity search |
| `resolve_issue` | Mark an issue as resolved |

**Persona Tools (2)** -- Manage test personas

| Tool | Description |
|------|-------------|
| `list_personas` | List all available personas |
| `get_persona` | Get detailed persona configuration |

**System Tools (2)** -- Health and diagnostics

| Tool | Description |
|------|-------------|
| `health_check` | Check system health and component status |
| `get_captcha_providers` | Get CAPTCHA solver provider status |

### Example: Full Workflow via MCP

From Claude Code or Cursor, a developer can:

```
1. "Run a versus test on my signup page"
   --> AI calls start_test with URL and personas

2. "What issues did it find?"
   --> AI calls get_test_results, shows root causes

3. "Generate fixes for the P0 issues"
   --> AI calls generate_fixes with severity filter

4. "Create a PR with those fixes"
   --> AI calls create_github_pr, returns PR URL

5. "Is this a recurring issue?"
   --> AI calls search_similar_issues, shows history
```

---

## Dashboard: Real-Time War Room

### Pages

| Route | Purpose |
|-------|---------|
| `/` | Landing page (marketing site) |
| `/dashboard` | Main war room -- live tests, CI monitoring, fix review |
| `/projects` | GitHub repository management -- connect repos, configure triggers |
| `/projects/[id]` | Project detail -- CI run history, manual triggers, branch selection |
| `/history` | Test run history -- all runs with debrief links |
| `/review/[testId]` | Post-test detailed analysis with timelines and fix proposals |
| `/login` | Authentication (Supabase Auth + GitHub OAuth) |

### Dashboard Modes

The dashboard operates in two modes:

**Live Mode** -- for manual tests:
```
+---------------------------------------------------+
|  TACTICAL SETUP                                    |
|  Target URLs: [___________] [___________]          |
|  Network: [4G v]  Device: [Mobile v]               |
|  Personas: [Margaret] [Alex] [David]               |
|                              [START BATTLE]         |
+---------------------------------------------------+
|  LIVE BRAIN VIEW (2xN Grid)                        |
|  +-------------------+  +-------------------+      |
|  | Margaret @ Deriv   |  | Margaret @ Comp   |     |
|  | [Screenshot]       |  | [Screenshot]      |     |
|  | "Text too small.." |  | "Clear, readable" |     |
|  | Frustration: 7/10  |  | Frustration: 2/10 |     |
|  +-------------------+  +-------------------+      |
|  +-------------------+  +-------------------+      |
|  | Alex @ Deriv       |  | Alex @ Comp       |     |
|  | [Screenshot]       |  | [Screenshot]      |     |
|  | "Still loading..." |  | "Instant!"        |     |
|  | Impatience: 9/10   |  | Impatience: 1/10  |     |
|  +-------------------+  +-------------------+      |
+---------------------------------------------------+
|  MISSION CHAT (Thought Stream)                     |
|  [Margaret] "I can barely read this text..."       |
|  [Alex] "4.2 seconds and still loading..."         |
|  [David] "No HTTPS on form submission!"            |
+---------------------------------------------------+
```

**CI Mode** -- for automated tests:
```
+---------------------------------------------------+
|  CI PIPELINE PROGRESS                              |
|  [Cloning] --> [Building] --> [Testing] --> [Done] |
|  Build Log: npm install... npm run build...        |
+---------------------------------------------------+
|  FIX REVIEW                                        |
|  Issue: "Text under 16px detected"                 |
|  Severity: P1 | Component: signup-form             |
|  +-----------------------------------------------+|
|  | TRACER REPORT                                  ||
|  | css_tracer: font-size: 12px at line 47         ||
|  | File: components/SignupForm.tsx                 ||
|  +-----------------------------------------------+|
|  | CODE DIFF (Monaco Editor)                      ||
|  | - <input className='text-sm' />                ||
|  | + <input className='text-base' />              ||
|  +-----------------------------------------------+|
|  [Accept Fix]  [Refuse]  [Create PR]  [Create Issue]|
+---------------------------------------------------+
```

### Post-Battle Debrief

After a test completes, the debrief shows:

- **Completion rates** per target (your app vs competitor)
- **Root causes** sorted by severity with team classifications
- **Agent results** table (completed/quit, steps taken, final metric)
- **Evaluation radar chart** (5 dimensions: accessibility, performance, security, usability, stability)
- **Fix proposals** with code diffs and verification steps

---

## AI Agent System: Deep Dive

### Persona Architecture

Each persona is defined by:

```python
Persona {
  name: "Margaret"
  age: 67
  archetype: "accessibility_focused"
  traits: "Mild presbyopia, needs 16px+ text, low digital literacy"
  triggers: ["Small fonts (<16px)", "Technical jargon", "Hidden buttons"]
  quit_threshold: 8  # quits when frustration >= 8/10
  metric_name: "frustration"
  browser_config: {
    viewport: {width: 375, height: 667},
    device_scale_factor: 2,
    user_agent: "iPhone 12"
  }
}
```

### Default Personas

| Persona | Age | Focus | Metric | Quit At | Triggers |
|---------|-----|-------|--------|---------|----------|
| Margaret | 67, retired teacher | Accessibility | Frustration | 8/10 | Small fonts, jargon, hidden buttons |
| Alex | 32, day trader | Speed | Impatience | 7/10 | Load >2s, unnecessary steps, slow animations |
| David | 45, compliance officer | Security | Alarm Level | 9/10 | No HTTPS, missing privacy policy, no MFA |

Users can create **custom personas** via the dashboard's recruit modal with any combination of traits, triggers, and thresholds.

### Agent Execution Model

Each agent runs as an autonomous browser-use session:

```
1. Chrome subprocess launches (real Chrome, not Chromium)
2. Network throttling applied via CDP
3. Device emulation configured
4. Cookie injection for Google pre-login (CAPTCHA bypass)
5. Agent navigates to target URL

LOOP:
  6. LLM observes current page (screenshot + DOM)
  7. LLM decides next action based on persona traits
  8. Action executed (click, type, scroll, etc.)
  9. Metric evaluated: "How frustrated/impatient/alarmed am I?"
  10. If issue detected: record it with screenshot
  11. If metric >= quit_threshold: QUIT with reason
  12. If signup completed: mark SUCCESS
  13. Broadcast update via WebSocket
  14. Go to step 6

CLEANUP:
  15. Record final result (completed/quit/error)
  16. Close Chrome subprocess
  17. Return AgentResult
```

### CAPTCHA Solving

The system uses a **multi-provider cascade** to handle CAPTCHAs:

```
CAPTCHA Detected
       |
       v
  Provider 1: FlareSolverr (self-hosted, free, Cloudflare bypass)
       |-- Success? --> Continue
       |-- Fail? --> Next provider
       v
  Provider 2: CapSolver API (paid, cheapest, hCaptcha/reCAPTCHA)
       |-- Success? --> Continue
       |-- Fail? --> Next provider
       v
  Provider 3: 2Captcha API (paid, human fallback)
       |-- Success? --> Continue
       |-- Fail? --> Next provider
       v
  Provider 4: AI Vision (uses existing LLM for image CAPTCHAs)
       |-- Success? --> Continue
       |-- Fail? --> Skip CAPTCHA
```

Additionally, **Google account pre-login** can bypass Google reCAPTCHA entirely by injecting authenticated cookies.

---

## Notification System

### Telegram Alerts (Team-Routed)

Issues are classified by team and routed to the correct Telegram group:

```
Issue Detected
      |
      v
  Team Classification (AI-powered keyword matching)
      |
      +-- Frontend issue --> TELEGRAM_FRONTEND_CHAT_ID
      +-- Backend issue  --> TELEGRAM_BACKEND_CHAT_ID
      +-- UX issue       --> TELEGRAM_UX_CHAT_ID
      +-- Infra issue    --> TELEGRAM_INFRA_CHAT_ID
      +-- Mobile issue   --> TELEGRAM_MOBILE_CHAT_ID
      +-- Unclassified   --> TELEGRAM_DEFAULT_CHAT_ID
```

Alert types:

| Alert | When | Content |
|-------|------|---------|
| Test Started | Test begins | Target URLs, persona count |
| Live Issue | Issue detected mid-test (rate-limited) | Issue text, persona, severity |
| Issue Alert | Per root cause after analysis | Full root cause with screenshot |
| Test Summary | Test completes | Completion rates, issue count, top issues |
| CI Result | CI pipeline finishes | Pass/fail, build time, issues found |
| Error Alert | Test or CI failure | Error message, stack trace |

### GitHub Integration

| Integration | When | Content |
|-------------|------|---------|
| PR Comment | CI run on pull request | Results table, issues, completion rates |
| Check Run | CI run completes | Pass/fail status with build logs |
| Issue | P0/P1 bug detected | Detailed bug report with reproduction steps |
| Pull Request | Fix accepted | Code changes with linked issue |

---

## Database Schema

Versus.AI uses **Supabase** (PostgreSQL) with the following schema:

### Tables

**`users`** -- GitHub-authenticated users
```sql
id              UUID PRIMARY KEY
github_id       BIGINT UNIQUE
github_username TEXT
github_avatar_url TEXT
github_access_token TEXT (encrypted)
email           TEXT
created_at      TIMESTAMPTZ
```

**`projects`** -- Connected GitHub repositories
```sql
id                  UUID PRIMARY KEY
user_id             UUID REFERENCES users(id)
name                TEXT
github_repo         TEXT            -- "owner/repo"
github_webhook_id   BIGINT
target_paths        TEXT[]          -- ["/signup", "/login"]
targets             JSONB           -- multi-target A/B/n config
control_target_id   TEXT
build_command       TEXT
start_command       TEXT
enabled_persona_ids TEXT[]
trigger_on_push     BOOLEAN
trigger_on_pr       BOOLEAN
trigger_on_release  BOOLEAN
trigger_branches    TEXT[]          -- ["main", "develop"]
created_at          TIMESTAMPTZ
```

**`ci_runs`** -- CI pipeline execution records
```sql
id                UUID PRIMARY KEY
project_id        UUID REFERENCES projects(id)
test_id           TEXT
github_event      TEXT             -- push/pull_request/release/manual
github_ref        TEXT
github_sha        TEXT
github_pr_number  INTEGER
status            TEXT             -- queued/cloning/building/testing/completed/failed
build_log         TEXT
target_results    JSONB
root_causes       JSONB
agent_results     JSONB
github_check_id   BIGINT
github_comment_id BIGINT
started_at        TIMESTAMPTZ
completed_at      TIMESTAMPTZ
error_message     TEXT
```

**`visual_baselines`** -- Screenshot baselines for visual regression
```sql
id            UUID PRIMARY KEY
project_id    UUID REFERENCES projects(id)
persona_name  TEXT
step_number   INTEGER
page_url      TEXT
screenshot_b64 TEXT
created_at    TIMESTAMPTZ
UNIQUE(project_id, persona_name, step_number)
```

---

## Tech Stack

### Backend
| Component | Technology |
|-----------|------------|
| Framework | FastAPI (Python 3.10+) |
| Browser Automation | [browser-use](https://github.com/browser-use/browser-use) 1.0 (AI-native Playwright wrapper) |
| Browser Engine | Real Chrome via CDP (Cloudflare bypass) |
| AI/LLM | MaynorAPI (OpenAI-compatible), Google Gemini 3 Flash, OpenAI |
| Database | Supabase (PostgreSQL) |
| Real-time | WebSocket (native FastAPI) |
| MCP Server | FastMCP |
| Async | asyncio |
| Validation | Pydantic |
| Alerts | Telegram Bot API |
| Git | GitPython |
| HTTP | httpx (async) |

### Frontend
| Component | Technology |
|-----------|------------|
| Framework | Next.js 16.1 (App Router) |
| Language | TypeScript 5.0 |
| Styling | Tailwind CSS 4 |
| State | React Hooks + Context API |
| Real-time | WebSocket (native) |
| Auth | Supabase SSR |
| Animations | Framer Motion |
| Code Editor | Monaco Editor |
| Charts | Recharts |

---

## Project Structure

```
versus-ai/
├── backend/
│   ├── main.py                    # FastAPI app + WebSocket server
│   ├── config.py                  # Pydantic settings (env vars)
│   ├── supabase_client.py         # Database client
│   ├── personas.json              # Default persona definitions
│   ├── llm_defaults.json          # LLM model configurations
│   ├── requirements.txt
│   ├── routers/
│   │   ├── personas.py            # Persona CRUD
│   │   ├── tests.py               # Test execution + scheduling
│   │   ├── issues.py              # Historical issue management
│   │   ├── fixes.py               # Fix generation + GitHub integration
│   │   ├── projects.py            # GitHub project CRUD + webhook setup
│   │   ├── ci.py                  # Webhook receiver + CI run management
│   │   ├── auth.py                # Google OAuth (CAPTCHA bypass)
│   │   ├── auth_github.py         # GitHub OAuth
│   │   ├── captcha.py             # CAPTCHA provider status
│   │   └── investigation_ws.py    # WebSocket for investigation events
│   ├── utils/
│   │   ├── agent_runner.py        # PersonaAgent (browser-use wrapper)
│   │   ├── test_orchestrator.py   # Parallel agent coordinator
│   │   ├── ci_pipeline.py         # Clone -> Build -> Serve -> Test
│   │   ├── root_cause_analyzer.py # AI issue classification
│   │   ├── fix_generator.py       # AI code fix generation
│   │   ├── github_integration.py  # GitHub Issues/PRs creation
│   │   ├── github_ci_reporter.py  # PR comments + Check Runs
│   │   ├── telegram_notifier.py   # Team-routed alerts
│   │   ├── chrome_launcher.py     # Real Chrome subprocess management
│   │   ├── network_profiles.py    # 4G/3G/Slow3G throttling
│   │   ├── device_profiles.py     # Mobile/Desktop/Tablet emulation
│   │   ├── framework_detector.py  # Next.js/Vite auto-detection
│   │   ├── llm_factory.py         # Multi-provider LLM client
│   │   ├── visual_regression.py   # Screenshot diffing (perceptual hash)
│   │   ├── accessibility_auditor.py # Axe-core WCAG audit
│   │   ├── performance_monitor.py # Core Web Vitals tracking
│   │   └── captcha/
│   │       ├── solver.py          # Multi-provider orchestrator
│   │       └── providers.py       # FlareSolverr, CapSolver, 2Captcha
│   ├── models/
│   │   ├── persona.py             # Persona, BrowserConfig
│   │   ├── test_config.py         # TestConfig, AgentUpdate, RootCause
│   │   ├── fix_models.py          # FixProposal, CodeFix
│   │   └── llm_config.py          # LLMConfig, LLMProvider
│   ├── mcp/
│   │   ├── server.py              # FastMCP app (27 tools)
│   │   ├── stdio_runner.py        # stdio transport for Claude/Cursor
│   │   └── tools/
│   │       ├── test_tools.py      # 8 test tools
│   │       ├── ci_tools.py        # 5 CI tools
│   │       ├── fix_tools.py       # 4 fix tools
│   │       ├── issue_tools.py     # 5 issue tools
│   │       ├── persona_tools.py   # 2 persona tools
│   │       └── system_tools.py    # 2 system tools
│   ├── migrations/
│   │   ├── 001_cicd_tables.sql    # users, projects, ci_runs, visual_baselines
│   │   └── 002_add_target_paths.sql
│   └── investigation/             # LangGraph investigation pipeline
│       ├── tracers/               # Code analysis tracers
│       └── flow/                  # PlanningFlow runtime
│
├── frontend/
│   ├── app/
│   │   ├── layout.tsx             # Root layout
│   │   ├── page.tsx               # Landing page
│   │   ├── dashboard/
│   │   │   ├── page.tsx           # War room UI
│   │   │   └── components/
│   │   │       ├── Header.tsx
│   │   │       ├── TacticalSetup.tsx      # Test configuration
│   │   │       ├── AgentRoster.tsx        # Persona selection
│   │   │       ├── LiveBrainView.tsx      # Real-time agent grid
│   │   │       ├── MissionChat.tsx        # Thought stream
│   │   │       ├── PostBattleDebrief.tsx  # Test results + radar chart
│   │   │       ├── CIPipelineProgress.tsx # CI build status
│   │   │       ├── CIFixReview.tsx        # Fix proposal review + diffs
│   │   │       ├── BattleAgentCard.tsx    # Agent viewport card
│   │   │       ├── CodeDiffViewer.tsx     # Monaco diff rendering
│   │   │       └── IssueReviewCard.tsx    # Issue review card
│   │   ├── projects/
│   │   │   ├── page.tsx           # Project list
│   │   │   └── [id]/page.tsx      # Project detail + CI runs
│   │   ├── history/page.tsx       # Test run history
│   │   ├── review/[testId]/page.tsx # Post-test analysis
│   │   ├── auth/github/page.tsx   # OAuth callback
│   │   ├── login/page.tsx
│   │   └── lib/
│   │       ├── api.ts             # FastAPI client functions
│   │       ├── types.ts           # TypeScript interfaces
│   │       └── constants.ts       # API_BASE_URL, WS_URL
│   ├── lib/
│   │   ├── auth.ts                # JWT auth hooks
│   │   └── supabase/              # Supabase client setup
│   ├── tailwind.config.ts
│   ├── next.config.ts
│   └── package.json
│
├── docs/plans/                    # Design documents
├── tests/                         # Backend tests
└── README.md
```

---

## Quick Start

### Prerequisites

- **Node.js** 18+ and **npm**
- **Python** 3.10+
- **16GB+ RAM** (for running 6 parallel Chrome instances)
- **Supabase** project ([supabase.com](https://supabase.com))
- **API Keys:**
  - [Gemini API Key](https://ai.google.dev/) (Google AI Studio) -- required
  - [OpenAI API Key](https://platform.openai.com/) -- optional
  - [Telegram Bot Token](https://t.me/BotFather) -- optional, for alerts
  - [GitHub OAuth App](https://github.com/settings/developers) -- required for CI/CD

### 1. Clone Repository

```bash
git clone https://github.com/your-org/versus-ai.git
cd versus-ai
```

### 2. Setup Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
cp .env.example .env
# Edit .env with your API keys (see Environment Variables below)
fastapi dev main.py
```

Backend running at: http://localhost:8000
API Docs: http://localhost:8000/docs

### 3. Setup Frontend

```bash
cd frontend
npm install
echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local
echo "NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws" >> .env.local
npm run dev
```

Frontend running at: http://localhost:3000

### 4. Run Database Migrations

Execute in your Supabase SQL editor:
- `backend/migrations/001_cicd_tables.sql`
- `backend/migrations/002_add_target_paths.sql`

### 5. Start Testing

1. Open http://localhost:3000
2. Select personas (Margaret, Alex, David)
3. Enter target URLs
4. Select network (4G/3G/Slow3G) and device (Mobile/Desktop)
5. Click **"Start Battle"**
6. Watch live agent viewports with real-time thought streams

---

## Environment Variables

### Backend (`.env`)

```bash
# LLM Providers
OPENAI_API_KEY=sk-...
MAYNOR_API_KEY=...
GOOGLE_API_KEY=...
PRIMARY_AI_PROVIDER=maynor            # or 'official'

# Supabase
SUPABASE_URL=https://xxx.supabase.co
SUPABASE_ANON_KEY=eyJ...
SUPABASE_SECRET_KEY=eyJ...

# Security
API_KEY_ENCRYPTION_SECRET=...         # cryptography.fernet key
JWT_SECRET_KEY=...                    # secrets.token_urlsafe(48)
JWT_ALGORITHM=HS256
JWT_EXPIRY_HOURS=168

# GitHub OAuth & CI
GITHUB_CLIENT_ID=Iv...
GITHUB_CLIENT_SECRET=...
GITHUB_TOKEN=ghp_...                  # Personal access token
BACKEND_PUBLIC_URL=https://xxx.ngrok-free.app
FRONTEND_URL=http://localhost:3000

# Telegram (optional)
TELEGRAM_ENABLED=true
TELEGRAM_BOT_TOKEN=7123456789:AAFxxx
TELEGRAM_DEFAULT_CHAT_ID=-100...
TELEGRAM_FRONTEND_CHAT_ID=-100...     # Team-specific (optional)
TELEGRAM_BACKEND_CHAT_ID=-100...
TELEGRAM_UX_CHAT_ID=-100...

# CAPTCHA Solving (optional)
CAPSOLVER_API_KEY=CAP-...
CAPSOLVER_ENABLED=true
TWO_CAPTCHA_API_KEY=...
TWO_CAPTCHA_ENABLED=true

# CI/CD
CI_BUILD_TIMEOUT=300
CI_MAX_CONCURRENT_BUILDS=3

# Browser
HEADLESS=true
DEBUG=false
```

### Frontend (`.env.local`)

```bash
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws
```

---

## API Reference

### Personas
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/personas` | List all personas |
| POST | `/api/personas` | Create custom persona |
| GET | `/api/personas/{id}` | Get persona details |
| PATCH | `/api/personas/{id}` | Update persona |
| DELETE | `/api/personas/{id}` | Delete custom persona |
| POST | `/api/personas/generate` | AI-generate personas from spec |

### Tests
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/tests/start` | Start competitive test |
| GET | `/api/tests/{id}/status` | Get test progress |
| GET | `/api/tests/{id}/results` | Get complete results |
| POST | `/api/tests/{id}/stop` | Stop running test |
| GET | `/api/tests/{id}/evaluation` | Get quality metrics |
| GET | `/api/tests/{id}/agents/{key}/history` | Get agent thought history |
| POST | `/api/tests/schedule` | Create recurring schedule |

### Fixes
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/fixes/generate` | Generate AI code fixes |
| GET | `/api/fixes/{id}` | Get fix proposal details |
| POST | `/api/fixes/{id}/accept` | Accept fix |
| POST | `/api/fixes/{id}/refuse` | Refuse fix |
| POST | `/api/fixes/{id}/github-issue` | Create GitHub issue |
| POST | `/api/fixes/{id}/github-pr` | Create GitHub PR |

### Issues
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/issues` | List issues (filterable) |
| GET | `/api/issues/trends` | Get statistics |
| GET | `/api/issues/recurring` | Get recurring issues |
| GET | `/api/issues/{id}` | Get issue details |
| POST | `/api/issues/search` | Semantic similarity search |
| PATCH | `/api/issues/{id}/resolve` | Mark resolved |

### CI/CD & Projects
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/projects` | Create project + install webhook |
| GET | `/api/projects` | List projects |
| GET | `/api/projects/{id}` | Get project details |
| PATCH | `/api/projects/{id}` | Update project config |
| DELETE | `/api/projects/{id}` | Delete project + remove webhook |
| POST | `/api/webhooks/github` | GitHub webhook receiver |
| GET | `/api/projects/{id}/runs` | List CI runs |
| POST | `/api/projects/{id}/trigger` | Manual trigger |

### Auth
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/auth/github` | Start GitHub OAuth flow |
| GET | `/api/auth/github/callback` | OAuth callback |

### WebSocket
| Protocol | Endpoint | Description |
|----------|----------|-------------|
| WS | `/ws` | Real-time agent updates |

Full interactive docs: http://localhost:8000/docs

---

## CI/CD Setup Guide

### Step 1: Create GitHub OAuth App

1. Go to [GitHub Developer Settings](https://github.com/settings/developers)
2. Click **"New OAuth App"**
3. Fill in:
   - **Application name:** `Versus.AI`
   - **Homepage URL:** `http://localhost:3000`
   - **Authorization callback URL:** `http://localhost:8000/api/auth/github/callback`
4. Copy the **Client ID** and generate a **Client Secret**

### Step 2: Expose Backend for Webhooks

GitHub needs to reach your backend. For local development:

```bash
ngrok http 8000
```

Set `BACKEND_PUBLIC_URL=https://xxxx.ngrok-free.app` in your `.env`.

### Step 3: Connect a Repository

1. Open http://localhost:3000/projects
2. Sign in with GitHub
3. Click **"Connect Repo"**
4. Enter repository (e.g., `your-org/your-app`) and target paths
5. Webhook is automatically installed

### Step 4: Configure Triggers

On the project detail page, choose which events trigger tests:
- **Push** -- test on push to specific branches (default: `main`, `master`)
- **Pull Request** -- test on PR opened/updated
- **Release** -- test on new releases

---

## Development

### Running Tests

```bash
# Backend
cd backend && pytest tests/ -v

# Frontend
cd frontend && npm test
```

### Code Formatting

```bash
# Backend
cd backend && black . && ruff check .

# Frontend
cd frontend && npm run lint
```

---

## License

MIT License -- see [LICENSE](LICENSE) file for details.

---

## Built for Deriv AI Hackathon 2026

**Team:** 5 Engineers | **Goal:** Detect UX issues before users quit

---

<div align="center">

**[Star this repo](https://github.com/your-org/versus-ai)** if you find it useful!

Made with care by the Versus.AI Team

</div>
