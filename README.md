# Versus.AI v4 🤖

**Autonomous Mystery Shopper** - An AI-powered market simulation engine that deploys "Persona Swarms" to test Deriv's mobile signup flow against competitors in real-time.

[![Next.js](https://img.shields.io/badge/Next.js-15.1-black?logo=next.js)](https://nextjs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.109-009688?logo=fastapi)](https://fastapi.tiangolo.com/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.0-blue?logo=typescript)](https://www.typescriptlang.org/)
[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## 🎯 What is Versus.AI?

Versus.AI simulates **real users with distinct personalities** testing your signup flow. Instead of generic automated tests, you get insights like:

> _"Margaret (67, retiree) quit at step 3 because text was too small (12px)"_
> _"Alex (32, day trader) abandoned signup after 4.9s load time on 3G"_
> _"David (45, compliance officer) flagged missing HTTPS on form submit"_

**Key Innovation:** AI agents don't just click buttons—they **experience frustration**, detect UX issues, and explain **why** users quit in human terms.

---

## ✨ Key Features

| Feature | Description |
|---------|-------------|
| 🎭 **Persona Swarms** | 3 default personas (Accessibility, Speed, Security) + custom builder |
| 🔄 **Competitive Testing** | Side-by-side comparison: Deriv vs Competitor |
| 📡 **Real-time Streaming** | Live screenshots, thought bubbles, frustration meters |
| 🧠 **Smart Root Cause Analysis** | AI classifies bugs and routes to correct team via Telegram |
| 🌐 **Network Simulation** | Test under 4G, 3G, or Slow 3G conditions |
| 🎨 **Modern UI** | Next.js dashboard with TypeScript + Tailwind CSS |

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Next.js Frontend                         │
│  ┌─────────────┐  ┌──────────────┐  ┌──────────────┐       │
│  │ Dashboard   │  │ Persona      │  │ Live Agent   │       │
│  │ Page        │→ │ Builder      │→ │ Viewports    │       │
│  └─────────────┘  └──────────────┘  └──────────────┘       │
│                          ↕ WebSocket                        │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                    FastAPI Backend                          │
│  ┌──────────────┐  ┌───────────────┐  ┌─────────────┐      │
│  │ Persona      │  │ Test          │  │ Agent       │      │
│  │ Manager      │→ │ Orchestrator  │→ │ Runner      │      │
│  └──────────────┘  └───────────────┘  └─────────────┘      │
│                          ↓                                  │
│  ┌──────────────────────────────────────────────────┐      │
│  │         browser-use + Gemini 3 Flash             │      │
│  │  (AI-native browser automation + persona logic)  │      │
│  └──────────────────────────────────────────────────┘      │
└─────────────────────────────────────────────────────────────┘
```

### Tech Stack

**Frontend:**
- **Framework:** Next.js 15 (App Router)
- **Language:** TypeScript 5.0
- **Styling:** Tailwind CSS
- **State Management:** React Hooks + Context API
- **Real-time:** WebSocket client

**Backend:**
- **Framework:** FastAPI (Python 3.10+)
- **Browser Automation:** [browser-use](https://github.com/browser-use/browser-use) 1.0
- **AI/LLM:** Google Gemini 3 Flash (via `google-generativeai`)
- **Browser Engine:** Playwright (Chromium)
- **MCP Server:** [FastMCP](https://github.com/jlowin/fastmcp) (IDE/Agent integration)
- **Alerts:** Telegram Bot API

### Ecosystem Flow: MCP → CI/CD → Dashboard

The three layers of Versus.AI work together as a closed feedback loop:

```
┌───────────────────────────────────────────────────────────────────────────────────────┐
│  1. MCP SERVER — 27 Tools (IDE / AI Agent Interface)                                  │
│                                                                                       │
│  ┌─────────────────┐ ┌─────────────────┐ ┌─────────────────┐ ┌─────────────────────┐  │
│  │ Test Tools (8)  │ │ CI Tools (5)    │ │ Fix Tools (4)   │ │ Issue Tools (5)     │  │
│  │ start_test      │ │ connect_repo    │ │ generate_fixes  │ │ list_issues         │  │
│  │ stop_test       │ │ configure_proj  │ │ list_fixes      │ │ get_issue_trends    │  │
│  │ get_test_status │ │ trigger_ci_test │ │ create_github   │ │ get_recurring_issues│  │
│  │ get_test_results│ │ get_ci_runs     │ │   _issue        │ │ search_similar      │  │
│  │ get_test_eval   │ │ get_ci_results  │ │ create_github   │ │   _issues           │  │
│  │ get_agent_hist  │ │                 │ │   _pr           │ │ resolve_issue       │  │
│  │ create_schedule │ │                 │ │                 │ │                     │  │
│  │ list_schedules  │ │                 │ │                 │ │                     │  │
│  └────────┬────────┘ └────────┬────────┘ └────────┬────────┘ └──────────┬──────────┘  │
│                                                                                       │
│  ┌──────────────────┐ ┌───────────────────┐                                           │
│  │ Persona Tools (2)│ │ System Tools (2)  │                                           │
│  │ list_personas    │ │ health_check      │                                           │
│  │ get_persona      │ │ get_captcha_provs │                                           │
│  └────────┬─────────┘ └─────────┬─────────┘                                           │
└───────────┼─────────────────────┼─────────────────────────────────────────────────────┘
            │                     │
            ▼                     ▼
┌───────────────────────────────────────────────────────────────────────────────────────┐
│  2. CI/CD PIPELINE (Automated Testing)                                                │
│                                                                                       │
│  GitHub Push/PR ──→ Webhook ──→ Clone ──→ Build ──→ Serve ──→ Test                   │
│                                                          │                            │
│                              ┌────────────────────────────┘                            │
│                              ▼                                                        │
│                   Persona Agents (browser-use)                                        │
│                   Margaret, Alex, David, ...                                          │
│                              │                                                        │
│                              ▼                                                        │
│              ┌───────────────┼────────────────┐                                       │
│              ▼               ▼                ▼                                       │
│         Root Cause      Fix Proposals    Telegram Alerts                              │
│         Analysis        (AI-generated)   (per-team)                                  │
│              │               │                                                        │
│              ▼               ▼                                                        │
│         GitHub PR       GitHub Issue/PR                                               │
│         Comment         (auto-created)                                                │
└───────────────────────────────────────────────────────────────────────────────────────┘
            │
            ▼
┌───────────────────────────────────────────────────────────────────────────────────────┐
│  3. DASHBOARD (Real-time Monitoring)                                                  │
│                                                                                       │
│  ┌─────────────┐  ┌──────────────┐  ┌──────────┐  ┌──────────────┐                   │
│  │ War Room    │  │ CI Pipeline  │  │ History  │  │ Projects     │                   │
│  │ Live agents │  │ Build status │  │ All runs │  │ Repo config  │                   │
│  │ Screenshots │  │ Pass/fail    │  │ Debrief  │  │ Triggers     │                   │
│  │ Metrics     │  │ Root causes  │  │ Trends   │  │ Manual run   │                   │
│  └─────────────┘  └──────────────┘  └──────────┘  └──────────────┘                   │
└───────────────────────────────────────────────────────────────────────────────────────┘
```

**How it fits together:**

1. **MCP Server** exposes **27 tools** across 6 modules that any AI agent or IDE (Cursor, VS Code + Copilot, Claude Code) can call:
   - **Test Tools** — start/stop tests, get results, schedule recurring runs
   - **CI Tools** — connect repos, configure projects, trigger CI, view run history
   - **Fix Tools** — generate AI code fixes, create GitHub issues and PRs
   - **Issue Tools** — search, filter, and resolve detected UX issues
   - **Persona Tools** — list and inspect AI test personas
   - **System Tools** — health checks, CAPTCHA provider status

2. **CI/CD Pipeline** runs automatically on GitHub push/PR via webhooks, or manually via MCP/dashboard. It clones the repo, detects the framework (Next.js, Vite, etc.), builds locally, serves on a dynamic port, and unleashes persona agents to test the signup flow. Results are posted as GitHub PR comments and routed to Telegram groups by team.

3. **Dashboard** provides real-time visibility into everything — live agent viewports during tests, CI pipeline status with build logs, historical run trends, and project configuration. Test results from both manual and CI runs appear in the same unified history view.

**The feedback loop:** Developer pushes code → CI tests automatically → Issues posted to PR + Telegram → Developer uses MCP to generate fixes → Fixes pushed as new PR → CI tests again.

---

## 🚀 Quick Start

### Prerequisites

- **Node.js** 18+ and **npm** (for frontend)
- **Python** 3.10+ (for backend)
- **16GB+ RAM** (for running 6 parallel agents)
- **API Keys:**
  - [Gemini API Key](https://ai.google.dev/) (Google AI Studio)
  - [Telegram Bot Token](https://t.me/BotFather) (optional, for alerts)

---

### 1️⃣ Clone Repository

```bash
git clone https://github.com/your-org/versus-ai.git
cd versus-ai
```

---

### 2️⃣ Setup Backend

```bash
# Navigate to backend
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Install browser binaries
playwright install chromium

# Configure environment variables
cp .env.example .env
# Edit .env and add your GEMINI_API_KEY

# Run development server
fastapi dev main.py
```

✅ **Backend running at:** http://localhost:8000
📚 **API Docs:** http://localhost:8000/docs

---

### 3️⃣ Setup Frontend

**Open a new terminal:**

```bash
# Navigate to frontend
cd frontend

# Install dependencies
npm install

# Configure environment variables
echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local
echo "NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws" >> .env.local

# Run development server
npm run dev
```

✅ **Frontend running at:** http://localhost:3000

---

### 4️⃣ Test the Application

1. Open http://localhost:3000 in your browser
2. You'll see 3 default personas: **Margaret**, **Alex**, **David**
3. Toggle personas ON/OFF
4. Enter test URLs:
   - **Deriv URL:** `https://deriv.com/signup`
   - **Competitor URL:** `https://www.plus500.com/en/trading/signup`
5. Select network profile (4G/3G/Slow3G)
6. Click **"Start Battle"**
7. Watch live agent viewports with real-time updates

---

## 📁 Project Structure

```
versus-ai/
├── backend/                      # FastAPI Backend
│   ├── main.py                   # Entry point + WebSocket server
│   ├── config.py                 # Settings management
│   ├── requirements.txt          # Python dependencies
│   ├── migrations/               # Database migrations
│   │   └── 001_cicd_tables.sql   # CI/CD tables (projects, ci_runs, etc.)
│   ├── routers/                  # API route modules
│   │   ├── personas.py           # Persona CRUD endpoints
│   │   ├── tests.py              # Test execution endpoints
│   │   ├── ci.py                 # CI/CD webhooks & run management
│   │   ├── projects.py           # Project CRUD + webhook install
│   │   ├── auth_github.py        # GitHub OAuth flow
│   │   └── fixes.py              # Auto-fix suggestions
│   └── utils/                    # Helper functions
│       ├── agent_runner.py       # PersonaAgent wrapper (browser-use)
│       ├── persona_manager.py    # Persona loading/management
│       ├── test_orchestrator.py  # Parallel agent execution
│       ├── ci_pipeline.py        # Clone → Build → Serve → Test pipeline
│       ├── github_integration.py # GitHub API (issues, PRs)
│       ├── github_ci_reporter.py # Post results to PRs & Check Runs
│       ├── telegram_notifier.py  # Team-routed Telegram alerts
│       ├── auth_middleware.py    # JWT authentication
│       ├── fix_generator.py      # AI-powered fix suggestions
│       └── network_profiles.py   # Network throttling configs
│
├── frontend/                     # Next.js Frontend
│   ├── app/
│   │   ├── layout.tsx            # Root layout
│   │   ├── page.tsx              # Home page
│   │   ├── dashboard/
│   │   │   ├── page.tsx          # Main dashboard (war room)
│   │   │   └── components/
│   │   │       └── CIPipelineView.tsx  # CI pipeline visualization
│   │   ├── projects/
│   │   │   ├── page.tsx          # Project list + connect repo
│   │   │   └── [id]/page.tsx     # Project detail + CI run history
│   │   ├── history/
│   │   │   └── page.tsx          # Test run history
│   │   ├── auth/github/
│   │   │   └── page.tsx          # GitHub OAuth callback handler
│   │   └── lib/                  # Utilities
│   │       ├── api.ts            # FastAPI client functions
│   │       ├── types.ts          # TypeScript interfaces
│   │       └── constants.ts
│   ├── lib/
│   │   ├── auth.ts               # JWT auth hooks
│   │   └── supabase/             # Supabase client setup
│   ├── public/                   # Static assets
│   ├── tailwind.config.ts
│   ├── next.config.ts
│   └── package.json
│
├── docs/                         # Documentation
│   └── plans/
│       ├── 2026-02-07-versus-ai-design-v3-browser-use.md
│       └── 2026-02-07-versus-ai-design-v4-nextjs.md
│
└── README.md                     # This file
```

---

## 🎭 Default Personas

### 1. Margaret (👵 Accessibility-focused)
- **Age:** 67, retired teacher
- **Traits:** Mild presbyopia, needs 16px+ text, low digital literacy
- **Triggers:** Small fonts, jargon, hidden buttons
- **Quit Threshold:** 8/10 frustration

### 2. Alex (📈 Speed-focused)
- **Age:** 32, professional day trader
- **Traits:** Zero patience, makes 50+ trades/day
- **Triggers:** Page load > 2s, unnecessary steps
- **Quit Threshold:** 7/10 impatience

### 3. David (🔒 Security-focused)
- **Age:** 45, compliance officer
- **Traits:** Paranoid about security red flags
- **Triggers:** Non-HTTPS, missing privacy policy, no MFA
- **Quit Threshold:** 9/10 alarm level

---

## 🛠️ Development

### Running Tests

**Backend:**
```bash
cd backend
pytest tests/ -v
```

**Frontend:**
```bash
cd frontend
npm test
```

### Code Formatting

**Backend (Black + Ruff):**
```bash
cd backend
black .
ruff check .
```

**Frontend (ESLint + Prettier):**
```bash
cd frontend
npm run lint
npm run format
```

### Environment Variables

**Backend (`.env`):**
```bash
GEMINI_API_KEY=your_gemini_api_key
TELEGRAM_ENABLED=true                    # Optional, for alerts
TELEGRAM_BOT_TOKEN=your_bot_token        # From @BotFather
TELEGRAM_DEFAULT_CHAT_ID=-100123456789   # Your alert group
HEADLESS=true
DEBUG=true
```

**Frontend (`.env.local`):**
```bash
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws
```

---

## 📊 How It Works

### 1. Persona Creation
User selects default personas or creates custom ones via template builder:
- Choose archetype (speed/accessibility/security/mobile)
- Configure patience level, quit threshold
- Preview generated system prompt

### 2. Test Execution
Backend spawns **6 agents in parallel** (3 personas × 2 sites):
```
Margaret @ Deriv      ↔️  Margaret @ Competitor
Alex @ Deriv          ↔️  Alex @ Competitor
David @ Deriv         ↔️  David @ Competitor
```

### 3. Real-time Streaming
Each agent streams via WebSocket:
- **Screenshot:** Current viewport (mobile 375×667)
- **Thought:** Agent's inner monologue ("This text is too small...")
- **Metric:** Frustration/Impatience/Alarm level (0-10)
- **Issue:** Detected UX problem (if any)

### 4. Smart Analysis
When agent quits:
- **Root Cause Analysis:** Gemini 3 Flash analyzes why
- **Team Routing:** Auto-routes to correct Telegram group (Frontend, UX, Backend, etc.)
- **Severity Scoring:** P0/P1/P2 classification
- **Reproduction Steps:** Exact steps to recreate issue

### 5. Final Scorecard
```
DERIV:     2/3 Personas Completed  (67%)
PLUS500:   3/3 Personas Completed  (100%)

GAPS DETECTED:
❌ Performance: 3.2x slower on 3G
❌ Accessibility: Text under 16px detected
✅ Security: Passed all compliance checks
```

---

## 🔗 API Endpoints

### Personas
- `GET /api/personas` - List all personas
- `POST /api/personas` - Create custom persona
- `PATCH /api/personas/{id}/toggle` - Enable/disable persona
- `DELETE /api/personas/{id}` - Delete custom persona

### Tests
- `POST /api/tests/start` - Start competitive test
- `GET /api/tests/{id}/status` - Get test status
- `GET /api/tests/{id}/results` - Get final results
- `POST /api/tests/{id}/stop` - Stop running test

### Issues (Historical Issue Management)
- `GET /api/issues` - List issues with filters (team, severity, resolved, days_back)
- `GET /api/issues/trends` - Get issue statistics and trends
- `GET /api/issues/recurring` - Get recurring issues (min_occurrences, days_back)
- `GET /api/issues/{id}` - Get a specific issue by ID
- `POST /api/issues/search` - Find similar issues by text
- `PATCH /api/issues/{id}/resolve` - Mark an issue as resolved
- `PATCH /api/issues/{id}/reopen` - Reopen a resolved issue

### CI/CD & Projects
- `GET /api/auth/github` - Start GitHub OAuth flow
- `GET /api/auth/github/callback` - OAuth callback
- `POST /api/projects` - Create project + install webhook
- `GET /api/projects` - List user's projects
- `GET /api/projects/{id}` - Get project details
- `PATCH /api/projects/{id}` - Update project settings
- `DELETE /api/projects/{id}` - Delete project + remove webhook
- `POST /api/webhooks/github` - GitHub webhook receiver
- `GET /api/ci/runs` - List CI runs (filter by `project_id`)
- `POST /api/ci/trigger` - Manually trigger a CI run

### WebSocket
- `WS /ws` - Real-time agent updates

**Full API documentation:** http://localhost:8000/docs

---

## 🎨 Screenshots

### Dashboard - Persona Selection
```
┌─────────────────────────────────────────────────────────┐
│  Versus.AI - Autonomous Mystery Shopper                 │
├─────────────────────────────────────────────────────────┤
│  Select Personas:                                       │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌────────┐ │
│  │ 👵       │  │ 📈       │  │ 🔒       │  │   +    │ │
│  │ Margaret │  │ Alex     │  │ David    │  │ Custom │ │
│  │ ✓ ON     │  │ ✓ ON     │  │ ✓ ON     │  │        │ │
│  └──────────┘  └──────────┘  └──────────┘  └────────┘ │
└─────────────────────────────────────────────────────────┘
```

### Live Test Progress (2×3 Grid)
```
┌───────────────────┬───────────────────┐
│ Margaret @ Deriv  │ Margaret @ Plus500│
│ [Screenshot]      │ [Screenshot]      │
│ 💭 "Text too      │ 💭 "Clear labels, │
│    small..."      │    easy to read"  │
│ Frustration: 7/10 │ Frustration: 3/10 │
└───────────────────┴───────────────────┘
│ Alex @ Deriv      │ Alex @ Plus500    │
│ [Screenshot]      │ [Screenshot]      │
│ 💭 "4.9s load!    │ 💭 "Instant load, │
│    Too slow"      │    perfect"       │
│ Impatience: 10/10 │ Impatience: 2/10  │
└───────────────────┴───────────────────┘
```

---

## 🔄 CI/CD Automation

Versus.AI can automatically test your signup flow on every push, pull request, or release via GitHub webhooks.

### How It Works

```
GitHub Push/PR ──→ Webhook ──→ Versus.AI Backend
                                    │
                          ┌─────────┴─────────┐
                          │  CI Pipeline       │
                          │  1. Clone repo     │
                          │  2. Detect framework│
                          │  3. Install & Build │
                          │  4. Serve locally   │
                          │  5. Run personas    │
                          │  6. Report results  │
                          └─────────┬─────────┘
                                    │
                    ┌───────────────┼───────────────┐
                    ▼               ▼               ▼
              GitHub PR      Telegram Alert    Dashboard
              Comment          (per-team)       CI View
```

### Setup Guide

#### Step 1: Create a GitHub OAuth App

1. Go to [GitHub Developer Settings](https://github.com/settings/developers)
2. Click **"New OAuth App"**
3. Fill in:
   - **Application name:** `Versus.AI`
   - **Homepage URL:** `http://localhost:3000`
   - **Authorization callback URL:** `http://localhost:8000/api/auth/github/callback`
4. Copy the **Client ID** and generate a **Client Secret**

#### Step 2: Generate a JWT Secret

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

#### Step 3: Configure Environment Variables

Add to your `backend/.env`:

```bash
# GitHub OAuth (required)
GITHUB_CLIENT_ID=your_client_id
GITHUB_CLIENT_SECRET=your_client_secret

# JWT Auth (required)
JWT_SECRET_KEY=your_generated_secret
JWT_ALGORITHM=HS256
JWT_EXPIRY_HOURS=168

# CI Pipeline (optional, defaults shown)
CI_BUILD_TIMEOUT=300          # Max build time in seconds
CI_MAX_CONCURRENT_BUILDS=3    # Parallel build limit

# Public URL for webhooks (required if not localhost)
BACKEND_PUBLIC_URL=https://your-domain.com
FRONTEND_URL=http://localhost:3000
```

#### Step 4: Run Database Migration

Execute the migration in your Supabase SQL editor:

```bash
# The migration file is at:
# backend/migrations/001_cicd_tables.sql
```

This creates the `users`, `projects`, `ci_runs`, and `visual_baselines` tables with Row Level Security.

#### Step 5: Expose Your Backend (for Webhooks)

GitHub needs to reach your backend. For local development use [ngrok](https://ngrok.com/):

```bash
ngrok http 8000
```

Then set `BACKEND_PUBLIC_URL=https://xxxx.ngrok-free.app` in your `.env`.

#### Step 6: Connect a Repository

1. Open http://localhost:3000/projects
2. Sign in with GitHub (OAuth)
3. Click **"Connect Repo"**
4. Enter the repository (e.g. `your-org/your-app`) and target path (e.g. `/signup`)
5. A webhook is automatically installed on your GitHub repo

#### Step 7: Configure Triggers

On the project detail page, configure which events trigger tests:
- **Push** — test on push to specific branches (default: `main`, `master`)
- **Pull Request** — test on PR opened/updated
- **Release** — test on new releases

You can also manually trigger a test from the project detail page by entering a branch name or commit SHA.

### Telegram Notifications (Optional)

To receive real-time alerts routed to team-specific Telegram groups:

#### Setup

1. **Create a bot** via [@BotFather](https://t.me/BotFather) → `/newbot` → copy the bot token
2. **Create Telegram groups** and add the bot to each
3. **Get chat IDs**: add [@getmyid_bot](https://t.me/getmyid_bot) to each group to retrieve the chat ID

#### Configure

Add to `backend/.env`:

```bash
# Enable Telegram
TELEGRAM_ENABLED=true
TELEGRAM_BOT_TOKEN=7123456789:AAFxxx
TELEGRAM_DEFAULT_CHAT_ID=-1001234567890

# Team-specific groups (optional — falls back to default)
TELEGRAM_FRONTEND_CHAT_ID=-100...
TELEGRAM_BACKEND_CHAT_ID=-100...
TELEGRAM_UX_CHAT_ID=-100...
TELEGRAM_INFRA_CHAT_ID=-100...
TELEGRAM_MOBILE_CHAT_ID=-100...
```

#### What Gets Sent

| Alert | Destination | Trigger |
|-------|-------------|---------|
| Test Started | Default group | Test run begins |
| Live Issue | Team group (or default) | Issue detected during test (rate-limited) |
| Issue Alert | Team group (or default) | Per root cause with screenshot |
| Test Summary | Default group | Test completes |
| CI Result | Default group | CI pipeline finishes |
| Error Alert | Default group | Test or CI failure |

Issues are automatically classified by severity (P0/P1/P2) and routed to the correct team group via keyword matching.

### GitHub PR Comments

When a CI run is triggered by a pull request, Versus.AI automatically posts a comment on the PR with:
- Completion rates (your app vs competitor)
- Per-persona results and issues detected
- Critical issues (P0) and high priority issues (P1)
- Visual regressions (if baselines exist)

### CI/CD API Endpoints

| Endpoint | Description |
|----------|-------------|
| `POST /api/webhooks/github` | GitHub webhook receiver |
| `GET /api/projects` | List user's projects |
| `POST /api/projects` | Create project + install webhook |
| `PATCH /api/projects/{id}` | Update project settings |
| `DELETE /api/projects/{id}` | Delete project + remove webhook |
| `GET /api/ci/runs?project_id=...` | List CI runs for a project |
| `POST /api/ci/trigger` | Manually trigger a CI run |
| `GET /api/auth/github` | Start GitHub OAuth flow |

---

## 🚧 Roadmap

### v4.1 (Current)
- [x] Next.js 15 frontend with TypeScript
- [x] FastAPI backend with WebSocket
- [x] 3 default personas
- [x] Custom persona builder
- [x] Real-time streaming
- [x] CI/CD pipeline with GitHub webhooks
- [x] GitHub PR comments with test results
- [x] Telegram team-routed alerts (with screenshot/GIF uploads)
- [x] Visual regression detection

### v4.2 (Next Sprint)
- [ ] Video replay recording
- [ ] A/B test comparison mode
- [ ] Performance metrics dashboard
- [ ] Email alerts (in addition to Telegram)

### v4.3 (Future)
- [ ] Multi-language persona support
- [ ] Mobile app testing (React Native/Flutter)
- [ ] Plugin system for custom analyzers

---

## 🤝 Contributing

We welcome contributions! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

### Development Setup

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/amazing-feature`
3. Commit changes: `git commit -m 'Add amazing feature'`
4. Push to branch: `git push origin feature/amazing-feature`
5. Open a Pull Request

---

## 📄 License

MIT License - see [LICENSE](LICENSE) file for details.

---

## 🙏 Acknowledgments

- **Google Gemini Team** - For Gemini 3 Flash and browser-use integration
- **FastAPI** - For the modern Python web framework
- **Next.js Team** - For the incredible React framework
- **Deriv Team** - For the hackathon opportunity

---

## 📚 Documentation

- [v3 Design Document (Browser-use)](docs/plans/2026-02-07-versus-ai-design-v3-browser-use.md)
- [v4 Design Document (Next.js)](docs/plans/2026-02-07-versus-ai-design-v4-nextjs.md)
- [API Documentation](http://localhost:8000/docs) (when server is running)

---

## 💬 Support

- **Issues:** [GitHub Issues](https://github.com/your-org/versus-ai/issues)
- **Discussions:** [GitHub Discussions](https://github.com/your-org/versus-ai/discussions)
- **Email:** versus-ai@example.com

---

## 🎯 Built for Deriv AI Hackathon 2026

**Team:** 5 Engineers
**Timeline:** 24 Hours
**Goal:** Detect UX issues before users quit

---

<div align="center">

**[⭐ Star this repo](https://github.com/your-org/versus-ai)** if you find it useful!

Made with ❤️ and ☕ by the Versus.AI Team

</div>
