# Versus.AI

**Autonomous persona-swarm UX testing, LangGraph root-cause investigation, and self-healing GitHub PR generation.**

[![Deriv AI Hackathon 2026](https://img.shields.io/badge/Deriv%20AI%20Hackathon%202026-5th%20Overall%20%2F%20100%20Teams-gold)](#-team--credits)
[![Track Award](https://img.shields.io/badge/Autonomous%20Mystery%20Shopper-2nd%20Place-blue)](#-team--credits)
[![Next.js](https://img.shields.io/badge/Next.js-16.1-black?logo=next.js)](https://nextjs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Python%203.10+-009688?logo=fastapi)](https://fastapi.tiangolo.com/)
[![MCP](https://img.shields.io/badge/FastMCP-26%20Tools-purple)](#-mcp-server-26-tools)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

Versus.AI deploys AI browser personas with distinct accessibility, speed, and security thresholds to experience web flows like real users, stream live frustration telemetry to a Next.js war room, trace detected UX issues to exact source lines via a 26-tracer LangGraph pipeline, and open verified GitHub pull requests.

> Design informed by published agent research (UXAgent, TinyTroupe, WebPilot, AppAgent v2).

---

## Architecture

```mermaid
flowchart TD
    subgraph Triggers["1. Entry Points"]
        UI["Next.js War Room (POST /api/tests/start)"]
        GH["GitHub Webhooks (POST /api/webhooks/github)"]
        MCP["FastMCP STDIO Server (26 IDE Tools)"]
    end

    subgraph Execution["2. CI Build & Persona Swarm"]
        CI["CIPipeline (Preview Check or Clone / Detect / Build / Serve)"]
        ORCH["TestOrchestrator (Parallel Target x Persona Matrix)"]
        SWARM["PersonaAgent + PlanningFlow (browser-use + Playwright + Chrome CDP)"]
        EVAL["EvaluationEngine & RootCauseAnalyzer"]
    end

    subgraph Investigation["3. LangGraph Investigation & Fix Pipeline"]
        MEM["check_memory (Semantic Recall)"]
        PLAN["summarize_evidence -> plan_investigation"]
        TRACERS["26 Specialist Tracers (Parallel Fan-Out)"]
        VERIFY["cross_verify -> generate_fix"]
        POST["Post-Decision Flow (apply_fix -> run_regression -> auto_merge / create_ticket -> store_memory)"]
    end

    subgraph Outputs["4. Persistence & Alerts"]
        WS["WebSocket Streams (/ws and /ws/investigation)"]
        DB["Supabase (PostgreSQL + AsyncPostgresSaver)"]
        TG["TelegramNotifier (Team-Routed Alerts)"]
        PR["GitHub PRs, Issues & Check Runs"]
    end

    UI --> ORCH
    GH --> CI
    CI --> ORCH
    MCP --> ORCH
    MCP --> CI
    ORCH --> SWARM
    SWARM --> WS
    SWARM --> EVAL
    EVAL --> MEM
    MEM --> PLAN
    PLAN --> TRACERS
    TRACERS --> VERIFY
    VERIFY --> POST
    POST --> PR
    POST --> DB
    ORCH --> DB
    EVAL --> TG
```

---

## Problem -> Solution -> Key Engineering Decisions

### Problem
Conventional end-to-end test suites verify DOM selectors and HTTP status codes, not whether a real human can complete a flow without abandoning it. Teams discover unreadable typography, slow mobile rendering, confusing financial jargon, or missing security cues only after conversion drops—and diagnosing which component caused a UX failure still requires manual triage across codebases.

### Solution
Versus.AI runs parallel, stateful AI mystery shoppers across target and competitor URLs, measures real-time frustration/impatience/alarm metrics, and connects observed browser evidence directly to source-level root-cause investigation and automated GitHub PR generation.

### Key Engineering Decisions & Tradeoffs

1. **Real Chrome Subprocesses via CDP over Bundled Playwright Chromium** (`backend/utils/chrome_launcher.py`, `backend/utils/test_orchestrator.py`)
   - *Decision*: `TestOrchestrator` allocates ephemeral debugging ports (`find_free_port`) and launches isolated real Chrome processes with temporary profiles, connecting `browser-use` over CDP rather than using Playwright's bundled Chromium.
   - *Tradeoff*: Avoids anti-bot and Cloudflare browser fingerprinting on real production targets, at the cost of higher per-agent memory usage and explicit subprocess lifecycle cleanup (`kill_chrome`, `atexit` hooks).

2. **LangGraph `StateGraph` Fan-Out Across 26 Specialist Tracers** (`backend/investigation/graph.py`, `backend/investigation/tracers/registry.py`)
   - *Decision*: Issues are routed through `check_memory -> summarize_evidence -> plan_investigation -> [parallel tracers] -> cross_verify -> generate_fix`, dispatching category-matched `BaseTracer` subclasses (`CATEGORY_TRACERS`) with `RetryPolicy` and optional `AsyncPostgresSaver` checkpointing (`backend/investigation/runner.py`).
   - *Tradeoff*: Parallel specialist tracing yields higher file/line localization precision than single-prompt RCA, while increasing LLM calls per issue; concurrency and timeouts are bounded via `INVESTIGATION_MAX_TRACERS_PARALLEL` and `INVESTIGATION_TRACER_TIMEOUT_SEC`.

3. **Transactional `PlanningFlow` + Emotional `PersonaStateManager` Wrapper** (`backend/utils/agent_runner.py`, `backend/utils/flow/planning_flow.py`, `backend/utils/persona_state_manager.py`)
   - *Decision*: `ObservableAgent` wraps `browser-use`'s `Agent` with `PlanningFlow` state stores (`PlanStore`, `TaskStateStore`, `PersonaStateStore`, `EvidenceStore`), multi-signal metric blending (`metric_strategies.py`), self-reflection (`reflection_loop.py`), and hard quit thresholds.
   - *Tradeoff*: Introduces state-versioning and persistence overhead (`backend/sql/migrations/2026-02-14_create_flow_runtime_persistence.sql`), in exchange for deterministic step tracking, crash recovery, and 5-dimension `EvaluationEngine` scoring (`backend/utils/evaluation.py`).

4. **Preview-First CI Pipeline with Ephemeral Local Build Fallback** (`backend/utils/ci_pipeline.py`, `backend/utils/framework_detector.py`, `backend/utils/port_manager.py`)
   - *Decision*: On GitHub push/PR/release webhooks (`backend/routers/ci.py`), `CIPipeline` checks for Vercel/Netlify preview deployments first and otherwise shallow-clones (`--depth 1`), auto-detects Next.js or Vite (`FrameworkDetector`), builds under a concurrency semaphore (`CI_MAX_CONCURRENT_BUILDS`), and serves on a dynamic port (`PortManager`).
   - *Tradeoff*: Local builds avoid external preview dependencies but rely on host Node/package-manager availability and `CI_BUILD_TIMEOUT` bounds.

5. **Dual Control Plane: FastAPI + FastMCP STDIO Server** (`backend/main.py`, `backend/mcp/server.py`, `backend/mcp/stdio_runner.py`)
   - *Decision*: Exposes 26 `@mcp.tool()` tools over clean JSON-RPC STDIO (`stdio_runner.py` suppresses noisy import stdout to `/dev/null` and routes logs to `stderr`) alongside the FastAPI REST and WebSocket server.
   - *Tradeoff*: Requires separate service initialization in standalone STDIO mode without a running FastAPI process, while keeping Supabase as the shared persistence layer.

---

## Core Subsystems

### Persona Swarm & Runtime Telemetry
Defined in `backend/personas.json` and extensible via `/api/personas`:
- **Margaret (67, Accessibility-Focused)** — tracks `frustration` (quit threshold `8`) for small text, jargon, hidden controls, and contrast issues.
- **Alex (32, Speed-Focused)** — tracks `impatience` (quit threshold `7`) for slow loads, excessive clicks, and redundant confirmations.
- **David (45, Security-Focused)** — tracks `alarm_level` (quit threshold `9`) for non-HTTPS forms, missing privacy policies, and weak auth/password signals.
- Supports configurable network profiles (`4G`, `3G`, `Slow3G`, `NoThrottle` in `backend/utils/network_profiles.py`), device viewports (`backend/utils/device_profiles.py`), accessibility/performance/network monitors, and optional CAPTCHA providers (`backend/utils/captcha/`).

### 26 Specialist Investigation Tracers (`backend/investigation/tracers/`)
Registered in `ALL_TRACER_CLASSES` (`backend/investigation/tracers/registry.py`):
- **UI & Styling**: `CSSTracer`, `ComponentTracer`, `TypographyTracer`, `DarkModeTracer`, `AnimationTracer`, `MicroInteractionTracer`, `PrintTracer`, `CrossBrowserTracer`, `ImageMediaTracer`, `ContentTracer`
- **UX, Navigation & Forms**: `AccessibilityTracer`, `MobileTracer`, `NavigationTracer`, `FormValidationTracer`, `I18nTracer`, `SEOTracer`, `MarketingTracer`
- **Application, Network & Security**: `APITracer`, `WebSocketTracer`, `StatePersistenceTracer`, `BusinessLogicTracer`, `ErrorBoundaryTracer`, `PerformanceTracer`, `InfraTracer`, `SecurityTracer`, `ThirdPartyTracer`

When a user accepts or refuses a fix proposal in `/review/[testId]` (`backend/routers/fixes.py`), the post-decision nodes (`backend/investigation/nodes/`) either branch-commit a PR, run CI regression, and auto-merge (`apply_fix.py` -> `run_regression.py` -> `auto_merge.py`), or file a GitHub Issue + Telegram alert (`create_ticket.py`), persisting resolution embeddings via `store_memory.py`.

---

## MCP Server (26 Tools)

`backend/mcp/server.py` registers **26 `@mcp.tool()` tools** across 6 modules in `backend/mcp/tools/`:

| Module | Count | Tools |
|--------|-------|-------|
| `test_tools.py` | 8 | `start_test`, `stop_test`, `get_test_status`, `get_test_results`, `get_test_evaluation`, `get_agent_history`, `create_test_schedule`, `list_test_schedules` |
| `ci_tools.py` | 5 | `connect_repo`, `configure_project`, `trigger_ci_test`, `get_ci_runs`, `get_ci_results` |
| `issue_tools.py` | 5 | `list_issues`, `get_issue_trends`, `get_recurring_issues`, `search_similar_issues`, `resolve_issue` |
| `fix_tools.py` | 4 | `generate_fixes`, `list_fixes`, `create_github_issue`, `create_github_pr` |
| `persona_tools.py` | 2 | `list_personas`, `get_persona` |
| `system_tools.py` | 2 | `health_check`, `get_captcha_providers` |

Example Claude Code / Cursor MCP configuration:

```json
{
  "mcpServers": {
    "versus-ai": {
      "command": "python",
      "args": ["-m", "backend.mcp.stdio_runner"],
      "cwd": "/path/to/Versus.AI"
    }
  }
}
```

---

## Project Structure

```text
Versus.AI/
├── run.py                          # Backend entrypoint (sets Windows ProactorEventLoop policy)
├── backend/
│   ├── main.py                     # FastAPI app, REST routers, and /ws WebSocket endpoint
│   ├── config.py                   # Pydantic Settings & validation
│   ├── personas.json               # Default persona definitions (Margaret, Alex, David)
│   ├── requirements.txt            # Python dependencies
│   ├── .env.example                # Backend environment template
│   ├── routers/                    # API routers (tests, ci, fixes, issues, personas, projects, auth, captcha, investigation_ws)
│   ├── models/                     # Pydantic schemas (test_config, persona, issue_evidence, fix_models, llm_config)
│   ├── mcp/                        # FastMCP server, stdio_runner.py, and 26 tools in tools/
│   ├── investigation/              # LangGraph StateGraph (graph.py, runner.py, state.py), nodes/, and 26 tracers/
│   ├── utils/                      # TestOrchestrator, PersonaAgent, CIPipeline, EvaluationEngine, flow/, captcha/, TelegramNotifier
│   ├── migrations/                 # CI/CD SQL migrations (users, projects, ci_runs, visual_baselines)
│   ├── sql/migrations/             # Flow runtime persistence migration
│   └── tests/                      # Backend unit tests
├── frontend/
│   ├── .env.local.example          # Frontend environment template
│   ├── package.json                # Next.js 16.1, React 19, Tailwind v4, AI SDK, Monaco, Recharts
│   └── app/
│       ├── dashboard/              # Live war room (viewports, thought feed, MissionChat, TacticalSetup, PostBattleDebrief)
│       ├── projects/               # Connected repositories & CI run history
│       ├── history/                # Past test runs
│       ├── review/[testId]/        # Fix proposal diff review & Accept/Refuse workflow
│       ├── auth/ & login/          # Supabase & GitHub OAuth flows
│       └── api/chat/route.ts       # Mission Chat streaming tool endpoint
├── tests/                          # Investigation, tracer, model, and utility pytest suite
└── LICENSE                         # MIT License
```

---

## Quick Start / Local Setup

### Prerequisites
- Python 3.10+ and Google Chrome installed
- Node.js 18+ and npm
- Supabase project (run SQL migrations in `backend/migrations/` and `backend/sql/migrations/`)
- OpenAI API key (or MaynorAPI-compatible proxy)

### 1. Clone & Configure Backend

```bash
git clone https://github.com/jquan18/Versus.AI.git
cd Versus.AI

python -m venv venv
# Linux/macOS: source venv/bin/activate
# Windows:     venv\Scripts\activate

pip install -r backend/requirements.txt
# Install LangGraph dependencies used by backend/investigation/
pip install langgraph langgraph-checkpoint-postgres
playwright install

cp backend/.env.example backend/.env
```

Generate required keys for `backend/.env`:
```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Start the FastAPI backend from the repository root:
```bash
python run.py
# API: http://localhost:8000 | Swagger: http://localhost:8000/docs
```

### 2. Configure & Start Frontend

```bash
cd frontend
cp .env.local.example .env.local
npm install
npm run dev
# Dashboard: http://localhost:3000
```

### 3. Run Tests

```bash
pytest tests/ backend/tests/ -v
cd frontend && npm run lint
```

---

## Environment Variables

### Backend (`backend/.env` — see [`backend/.env.example`](backend/.env.example))

| Variable | Required | Description |
|----------|----------|-------------|
| `OPENAI_API_KEY` | Yes (if `official`) | Official OpenAI API key |
| `PRIMARY_AI_PROVIDER` | No | `official` (default) or `maynor` |
| `MAYNOR_API_KEY` / `MAYNOR_BASE_URL` | If `maynor` | OpenAI-compatible proxy credentials |
| `GOOGLE_API_KEY` / `BROWSER_USE_API_KEY` | No | Optional fallback / Browser-Use key |
| `SUPABASE_URL` | Yes | Supabase project URL |
| `SUPABASE_ANON_KEY` / `SUPABASE_PUBLISHABLE_KEY` | Yes | Supabase public/client keys |
| `SUPABASE_SECRET_KEY` | Yes | Supabase service role secret key (backend only) |
| `SUPABASE_DB_URL` | No | Postgres URI for LangGraph `AsyncPostgresSaver` checkpointing |
| `API_KEY_ENCRYPTION_SECRET` | Yes | Fernet key (>=32 chars) for encrypting stored LLM keys |
| `GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET` | For CI/CD | GitHub OAuth App credentials |
| `GITHUB_TOKEN` / `GITHUB_REPO` | For PRs/Issues | Personal/App token and target repo (`owner/repo`) |
| `JWT_SECRET_KEY` | For CI/CD | Session signing secret (`JWT_ALGORITHM`, `JWT_EXPIRY_HOURS`) |
| `BACKEND_PUBLIC_URL` / `FRONTEND_URL` | For Webhooks | Public webhook URL (e.g., ngrok) and frontend origin |
| `TELEGRAM_ENABLED` / `TELEGRAM_BOT_TOKEN` | No | Live team-routed alerting (`TELEGRAM_*_CHAT_ID`) |
| `HEADLESS` / `CI_BUILD_TIMEOUT` / `CI_MAX_CONCURRENT_BUILDS` | No | Browser headless mode and CI build limits |

### Frontend (`frontend/.env.local` — see [`frontend/.env.local.example`](frontend/.env.local.example))

| Variable | Required | Description |
|----------|----------|-------------|
| `NEXT_PUBLIC_SUPABASE_URL` | Yes | Supabase project URL |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Yes* | Supabase publishable key (*or `NEXT_PUBLIC_SUPABASE_ANON_KEY`) |
| `NEXT_PUBLIC_API_URL` | No | FastAPI base URL (defaults to `http://localhost:8000`) |
| `NEXT_PUBLIC_WS_URL` | No | WebSocket URL (defaults to `ws://localhost:8000/ws`) |
| `OPENAI_API_KEY` | For Mission Chat | Used by `frontend/app/api/chat/route.ts` |

---

## Team & Credits

Built at **Deriv AI Hackathon 2026** — **5th overall out of 100 teams** and **2nd in track "Autonomous Mystery Shopper"**.

- **Chin Jun Quan** ([@jquan18](https://github.com/jquan18)) — Team Lead
- **Mohammad Azri**
- **Namia Nira**
- **Wong Yong Xi**

Licensed under the [MIT License](LICENSE).
