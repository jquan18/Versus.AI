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
| 🧠 **Smart Root Cause Analysis** | AI classifies bugs and routes to correct team via Slack |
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
- **Alerts:** Slack SDK

---

## 🚀 Quick Start

### Prerequisites

- **Node.js** 18+ and **npm** (for frontend)
- **Python** 3.10+ (for backend)
- **16GB+ RAM** (for running 6 parallel agents)
- **API Keys:**
  - [Gemini API Key](https://ai.google.dev/) (Google AI Studio)
  - [Slack Bot Token](https://api.slack.com/apps) (optional, for alerts)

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
│   ├── routers/                  # API route modules
│   │   ├── personas.py           # Persona CRUD endpoints
│   │   └── tests.py              # Test execution endpoints
│   └── utils/                    # Helper functions
│       ├── agent_runner.py       # PersonaAgent wrapper (browser-use)
│       ├── persona_manager.py    # Persona loading/management
│       ├── test_orchestrator.py  # Parallel agent execution
│       └── network_profiles.py   # Network throttling configs
│
├── frontend/                     # Next.js Frontend
│   ├── app/
│   │   ├── layout.tsx            # Root layout
│   │   ├── page.tsx              # Home page
│   │   ├── dashboard/
│   │   │   └── page.tsx          # Main dashboard (war room)
│   │   ├── components/           # React components
│   │   │   ├── PersonaCard.tsx
│   │   │   ├── AgentViewport.tsx # Live agent viewport
│   │   │   ├── ThoughtBubble.tsx
│   │   │   ├── MetricGauge.tsx
│   │   │   ├── PersonaBuilder/   # Custom persona modal
│   │   │   ├── TestControls/     # URL inputs, network selector
│   │   │   ├── Scorecard.tsx     # Final comparison results
│   │   │   └── WebSocketProvider.tsx
│   │   ├── hooks/                # Custom React hooks
│   │   │   ├── useWebSocket.ts
│   │   │   ├── usePersonas.ts
│   │   │   └── useTestRunner.ts
│   │   └── lib/                  # Utilities
│   │       ├── api.ts            # FastAPI client functions
│   │       ├── types.ts          # TypeScript interfaces
│   │       └── constants.ts
│   ├── public/                   # Static assets
│   ├── tailwind.config.ts
│   ├── next.config.ts
│   └── package.json
│
├── tests/                        # Test suite
│   ├── test_persona_builder.py
│   ├── test_agent_runner.py
│   └── test_memory_usage.py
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
SLACK_BOT_TOKEN=xoxb-your-slack-token  # Optional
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
- **Team Routing:** Auto-posts to correct Slack channel (#mobile-team, #ux-team)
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

## 🚧 Roadmap

### v4.1 (Current)
- [x] Next.js 15 frontend with TypeScript
- [x] FastAPI backend with WebSocket
- [x] 3 default personas
- [x] Custom persona builder
- [x] Real-time streaming

### v4.2 (Next Sprint)
- [ ] Video replay recording
- [ ] A/B test comparison mode
- [ ] Historical test database
- [ ] Performance metrics dashboard
- [ ] Email alerts (in addition to Slack)

### v4.3 (Future)
- [ ] Multi-language persona support
- [ ] Mobile app testing (React Native/Flutter)
- [ ] Integration with CI/CD pipelines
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
