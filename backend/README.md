# Versus.AI Backend

**AI-Powered Autonomous Mystery Shopper System**

A FastAPI-based backend that orchestrates AI "Persona Swarms" to test mobile signup flows. Each AI persona experiences frustration and reports UX issues in human terms, providing actionable insights for product teams.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Quick Start](#quick-start)
- [API Documentation](#api-documentation)
- [Core Components](#core-components)
- [Configuration](#configuration)
- [Development Guide](#development-guide)
- [Testing](#testing)
- [Deployment](#deployment)
- [Troubleshooting](#troubleshooting)

---

## Overview

### What It Does

Versus.AI deploys AI agents with distinct personalities (Margaret/accessibility, Alex/speed, David/security) to test signup flows on mobile sites. Each agent:

1. **Navigates** through signup flows using browser automation
2. **Experiences frustration** based on UX triggers (small text, jargon, security issues)
3. **Reports issues** in real-time via WebSocket with screenshots and thoughts
4. **Quits** when frustration exceeds their threshold
5. **Generates reports** comparing completion rates between competitors

### Key Features

- **Parallel Execution**: 6 agents (3 personas × 2 sites) run simultaneously
- **Memory Efficient**: Single browser with isolated contexts (~4GB RAM)
- **Real-time Streaming**: Live updates via WebSocket as agents progress
- **Network Throttling**: Test under realistic 4G/3G/Slow3G conditions
- **Root Cause Analysis**: LLM-powered bug classification with team routing
- **Cancellable Tests**: Stop running tests mid-execution

### Technology Stack

- **Framework**: FastAPI 0.100+ with WebSocket support
- **Browser Automation**: browser-use 0.11.0+ (wraps Playwright)
- **LLM**: OpenAI-compatible models via browser-use ChatOpenAI (official or Maynor proxy)
- **Database**: Supabase (PostgreSQL)
- **Real-time**: WebSocket broadcast to all connected clients

---

## Architecture

### System Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                     Frontend (Next.js)                      │
│                   localhost:3000                            │
└────────────┬────────────────────────────────────┬───────────┘
             │ HTTP REST API                      │ WebSocket
             ▼                                    ▼
┌─────────────────────────────────────────────────────────────┐
│                  Backend (FastAPI)                          │
│                   localhost:8000                            │
│                                                             │
│  ┌──────────────────────────────────────────────────────┐  │
│  │           Test Orchestrator                          │  │
│  │  - Manages test lifecycle                            │  │
│  │  - Creates shared browser                            │  │
│  │  - Coordinates 6 parallel agents                     │  │
│  └──────────────────┬───────────────────────────────────┘  │
│                     │                                       │
│                     ▼                                       │
│  ┌──────────────────────────────────────────────────────┐  │
│  │      Shared Browser (browser-use)                    │  │
│  │      Memory: ~4GB                                    │  │
│  │                                                      │  │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐            │  │
│  │  │ Context 1│ │ Context 2│ │ Context 3│ ...        │  │
│  │  │ Margaret │ │ Margaret │ │  Alex    │            │  │
│  │  │ + Deriv  │ │+ Compet. │ │ + Deriv  │            │  │
│  │  └──────────┘ └──────────┘ └──────────┘            │  │
│  └──────────────────────────────────────────────────────┘  │
│                     │                                       │
│                     ▼                                       │
│  ┌──────────────────────────────────────────────────────┐  │
│  │      WebSocket Connection Manager                    │  │
│  │  - Broadcasts agent updates to all clients           │  │
│  │  - Manages active connections                        │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

### Directory Structure

```
backend/
├── main.py                      # FastAPI app entry point
├── config.py                    # Settings with Pydantic
├── requirements.txt             # Python dependencies
│
├── models/                      # Pydantic models
│   ├── persona.py              # Persona configuration
│   ├── test_config.py          # Test execution models
│   └── llm_config.py           # LLM provider configs
│
├── routers/                     # API route modules
│   ├── personas.py             # Persona CRUD endpoints
│   └── tests.py                # Test execution endpoints
│
└── utils/                       # Business logic utilities
    ├── agent_runner.py         # PersonaAgent wrapper
    ├── test_orchestrator.py    # Parallel test coordination
    ├── connection_manager.py   # WebSocket management
    ├── persona_repository.py   # Supabase persona storage
    ├── persona_prompt_builder.py # System prompt generation
    ├── llm_factory.py          # LLM client factory
    ├── network_profiles.py     # Network throttling configs
    ├── root_cause_analyzer.py  # Root cause classification
    └── api_key_encryption.py   # Fernet encryption for keys
```

---

## Quick Start

### Prerequisites

- Python 3.10+
- Playwright Chromium browser
- Supabase account (for persona storage)
- OpenAI API key (or Maynor proxy key)

# 2. Create virtual environment
python -m venv venv

# 4. Install Playwright browser
playwright install chromium

# 5. Configure environment variables
cp .env.example .env
# Edit .env with your credentials
```

### Environment Variables

Create a `.env` file:

```bash
# LLM (Required)
# Official OpenAI:
OPENAI_API_KEY=your_openai_api_key_here
# or Maynor OpenAI-compatible proxy:
MAYNOR_API_KEY=your_maynor_api_key_here
PRIMARY_AI_PROVIDER=official  # or maynor

# Supabase (Required)
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_KEY=your_anon_key
SUPABASE_SECRET_KEY=your_secret_key
SUPABASE_PUBLISHABLE_KEY=your_publishable_key

# Security (Required - generate with command below)
API_KEY_ENCRYPTION_SECRET=your_fernet_key_here

# Browser Configuration
HEADLESS=true          # false for debugging
DEBUG=false            # true for verbose logs

# Logging
LOG_LEVEL=INFO         # DEBUG, INFO, WARNING, ERROR, CRITICAL
LOG_FORMAT=%(asctime)s - %(name)s - %(levelname)s - %(message)s

# LLM Models
DEFAULT_LLM_MODEL=gpt-5.2
ROOT_CAUSE_ANALYSIS_MODEL=gpt-5.2
```

**Generate Encryption Key:**

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### Run Backend

```bash
# Development mode (with hot reload)
fastapi dev main.py

# Production mode
fastapi run main.py

# Server starts at http://localhost:8000
# API docs at http://localhost:8000/docs
```

---

## API Documentation

### Base URL

```
Development: http://localhost:8000
Production: https://your-domain.com
```

### Interactive Docs

- **Swagger UI**: <http://localhost:8000/docs>
- **ReDoc**: <http://localhost:8000/redoc>
- **OpenAPI JSON**: <http://localhost:8000/openapi.json>

### Core Endpoints

#### Health Check

```http
GET /health
```

**Response:**

```json
{
  "status": "healthy",
  "websocket_connections": 3
}
```

---

#### List Personas

```http
GET /api/personas
```

**Response:**

```json
[
  {
    "id": "margaret_67_retiree",
    "name": "Margaret",
    "age": 67,
    "archetype": "accessibility_focused",
    "icon": "👵",
    "enabled": true,
    "quit_threshold": 8,
    "metric_name": "frustration",
    "traits": "Needs 16px+ text, clear labels...",
    "triggers": ["text < 16px", "financial jargon"],
    "browser_config": {
      "step_timeout": 120,
      "max_steps": 30,
      "max_failures": 3
    }
  }
]
```

---

#### Start Test

```http
POST /api/tests/start
Content-Type: application/json
```

**Request:**

```json
{
  "targets": [
    { "url": "https://deriv.com/signup", "name": "Deriv", "is_control": true },
    { "url": "https://my.exness.com/accounts/sign-up", "name": "Exness" }
  ],
  "control_target_id": null,
  "network_profile": "4G",
  "enabled_persona_ids": [
    "margaret_67_retiree",
    "alex_32_trader",
    "david_45_compliance"
  ]
}
```

**Response:**

```json
{
  "test_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "running",
  "message": "Test started successfully"
}
```

**Network Profiles:**

- `4G`: 4 Mbps down, 3 Mbps up, 20ms latency
- `3G`: 1.6 Mbps down, 750 Kbps up, 150ms latency
- `Slow3G`: 500 Kbps down, 500 Kbps up, 400ms latency
- `NoThrottle`: No throttling

---

#### Get Test Status

```http
GET /api/tests/{test_id}
```

**Response:**

```json
{
  "test_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "running",
  "started_at": "2026-02-07T10:00:00Z",
  "config": {
    "targets": [
      { "url": "https://deriv.com/signup", "name": "Deriv", "is_control": true },
      { "url": "https://my.exness.com/accounts/sign-up", "name": "Exness" }
    ],
    "control_target_id": null,
    "network_profile": "4G"
  },
  "personas": [...],
  "agent_results": []
}
```

**Statuses:**

- `pending`: Test queued
- `running`: Agents active
- `completed`: Test finished successfully
- `failed`: Test encountered error
- `stopped`: Test cancelled by user

---

#### Stop Test

```http
POST /api/tests/{test_id}/stop
```

**Response:**

```json
{
  "test_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "stopped",
  "message": "Test stopped successfully"
}
```

---

### WebSocket API

#### Connect

```javascript
const ws = new WebSocket('ws://localhost:8000/ws');

ws.onmessage = (event) => {
  const message = JSON.parse(event.data);
  console.log(message);
};
```

#### Message Types

**Agent Update:**

```json
{
  "type": "agent_update",
  "persona": "Margaret",
  "site": "https://deriv.com/signup",
  "timestamp": "2026-02-07T10:23:45Z",
  "current_url": "https://deriv.com/signup/step-2",
  "screenshot": "data:image/png;base64,...",
  "thought": "This text is too small for me to read",
  "metric_value": 7,
  "metric_name": "frustration",
  "issue_detected": "Text under 16px detected",
  "step_number": 12,
  "target_id": "abcd1234",
  "target_name": "Deriv"
}
```

**Test Complete:**

```json
{
  "type": "test_complete",
  "test_id": "550e8400-e29b-41d4-a716-446655440000",
  "target_results": {
    "abcd1234": { "completion_rate": 0.67, "target_name": "Deriv" },
    "efgh5678": { "completion_rate": 0.33, "target_name": "Exness" }
  },
  "root_causes": [...]
}
```

---

## Core Components

### 1. Test Orchestrator (`utils/test_orchestrator.py`)

**Responsibilities:**

- Manage test lifecycle (start, stop, status)
- Create shared Browser instance
- Coordinate 6 parallel PersonaAgent tasks
- Aggregate results and trigger root cause analysis

**Key Methods:**

- `start_test(test_config, personas)` → Returns test_id
- `stop_test(test_id)` → Cancels running test
- `get_test_status(test_id)` → Returns current state

---

### 2. Persona Agent (`utils/agent_runner.py`)

**Responsibilities:**

- Wrap browser-use Agent with persona behavior
- Apply persona-specific system prompt
- Track frustration metrics
- Stream updates via WebSocket
- Enforce quit threshold

**Key Methods:**

- `run()` → Execute agent through signup flow
- `_on_step_end(agent)` → Lifecycle hook for updates
- `_check_triggers(thought, url)` → Detect UX issues

---

### 3. Connection Manager (`utils/connection_manager.py`)

**Responsibilities:**

- Manage WebSocket connections
- Broadcast messages to all clients
- Handle connection/disconnection

**Key Methods:**

- `connect(websocket)` → Register new client
- `disconnect(websocket)` → Remove client
- `broadcast(message)` → Send to all clients

---

### 4. LLM Factory (`utils/llm_factory.py`)

**Responsibilities:**

- Create browser-use compatible LLM clients
- Support multiple providers (OpenAI, Anthropic, Ollama)
- Decrypt encrypted API keys
- Validate LLM configurations

**Supported Providers:**

- `OPENAI`: GPT via ChatOpenAI
- `ANTHROPIC`: Claude via ChatAnthropic
- `OLLAMA`: Local models via ChatOllama

---

### 5. Root Cause Analyzer (`utils/root_cause_analyzer.py`)

**Responsibilities:**

- Analyze detected UX issues
- Classify by team responsibility
- Assign severity (P0/P1/P2)
- Generate reproduction steps
- Suggest fixes

---

### 6. Network Profiles (`utils/network_profiles.py`)

**Responsibilities:**

- Define network throttling configurations
- Apply CDP-based throttling to browser

**Profiles:**

```python
NetworkProfile.FOUR_G     # 4 Mbps down, 20ms latency
NetworkProfile.THREE_G    # 1.6 Mbps down, 150ms latency
NetworkProfile.SLOW_3G    # 500 Kbps down, 400ms latency
NetworkProfile.NO_THROTTLE # No throttling
```

---

## Configuration

### Settings Management

Uses Pydantic Settings with `@lru_cache`:

```python
from backend.config import get_settings

settings = get_settings()  # Cached singleton
api_key = settings.OPENAI_API_KEY or settings.MAYNOR_API_KEY
```

### Available Settings

| Setting | Type | Default | Description |
|---------|------|---------|-------------|
| `OPENAI_API_KEY` | str | None | Official OpenAI API key |
| `MAYNOR_API_KEY` | str | None | Maynor OpenAI-compatible proxy key |
| `PRIMARY_AI_PROVIDER` | str | official | Preferred provider: official or maynor |
| `SUPABASE_URL` | str | Required | Supabase project URL |
| `SUPABASE_ANON_KEY` | str | Required | Supabase anonymous key |
| `API_KEY_ENCRYPTION_SECRET` | str | Required | Fernet key for encryption |
| `HEADLESS` | bool | true | Run browser in headless mode |
| `DEBUG` | bool | false | Enable debug logging |
| `LOG_LEVEL` | str | INFO | Logging level |
| `DEFAULT_LLM_MODEL` | str | gpt-5.2 | Default LLM model |

---

## Development Guide

### Code Style

```bash
# Format code
black .

# Lint code
ruff check .
```

### Adding a New API Endpoint

1. Create model in `models/`
2. Create router in `routers/`
3. Include router in `main.py`

### Logging Best Practices

```python
import logging

logger = logging.getLogger(__name__)

logger.info("General information")
logger.error("Error that needs attention", exc_info=True)
```

### Memory Management

**Current Architecture:**

- 1 Browser instance shared across 6 agents
- Each agent gets isolated browser context
- Memory usage: ~4GB total

---

## Testing

### Manual Testing

```bash
# 1. Start backend
fastapi dev main.py

# 2. Test health endpoint
curl http://localhost:8000/health

# 3. Start a test
curl -X POST http://localhost:8000/api/tests/start \
  -H "Content-Type: application/json" \
  -d '{
    "targets": [
      { "url": "https://deriv.com/signup", "name": "Deriv", "is_control": true },
      { "url": "https://my.exness.com/accounts/sign-up", "name": "Exness" }
    ],
    "network_profile": "4G",
    "enabled_persona_ids": ["margaret_67_retiree"]
  }'
```

---

## Deployment

### Production Checklist

- [ ] Set `HEADLESS=true`
- [ ] Set `DEBUG=false`
- [ ] Set `LOG_LEVEL=WARNING` or `ERROR`
- [ ] Use strong encryption key (32+ chars)
- [ ] Configure CORS for specific origins
- [ ] Set up SSL/TLS certificates
- [ ] Configure reverse proxy (Nginx/Caddy)
- [ ] Set up monitoring
- [ ] Configure auto-restart on crash

---

## Troubleshooting

### Common Issues

#### Port Already in Use

```bash
# Find and kill process
lsof -ti:8000 | xargs kill -9
```

#### Browser Timeout

```bash
# Reinstall playwright
playwright install --force chromium
```

#### API Key Encryption Error

```bash
# Generate new key
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### Debug Mode

```bash
# In .env
DEBUG=true
LOG_LEVEL=DEBUG
```

---

## Recent Updates

### v3.1.0 (2026-02-07)

**Performance Improvements:**

- ✅ 33% memory reduction (6GB → 4GB) via shared browser
- ✅ Functional network throttling via CDP
- ✅ Cancellable tests with proper task management

**Code Quality:**

- ✅ Production-ready logging infrastructure
- ✅ Type-safe URL validation with HttpUrl
- ✅ Centralized model configuration

See `/docs/BACKEND_IMPROVEMENTS_COMPLETE.md` for full details.

---

## Support

For questions or issues:

- Check API docs at <http://localhost:8000/docs>
- Review `/docs` folder for detailed documentation
- Enable `LOG_LEVEL=DEBUG` for troubleshooting

---

**Built with ❤️ by the Versus.AI Team**
