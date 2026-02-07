# Versus.AI v3 - Browser-use Integration

**Autonomous Mystery Shopper** - A Market Simulation Engine that deploys AI "Persona Swarms" to test Deriv's mobile signup flow against competitors in real-time.

## 🚀 Quick Start

### Prerequisites
- Python 3.10+
- 16GB+ RAM (for running 6 parallel agents)
- Gemini API Key (Google AI Studio)
- Slack Bot Token (optional, for alerts)

### Installation

1. **Clone and setup virtual environment:**
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

2. **Install dependencies:**
```bash
pip install -r requirements.txt
playwright install chromium  # Install browser binaries
```

3. **Configure environment variables:**
```bash
cp .env.example .env
# Edit .env with your API keys
```

4. **Run the server:**
```bash
cd backend
python main.py
```

5. **Open dashboard:**
```
http://localhost:8000
```

## 🏗️ Architecture

- **Backend:** FastAPI + WebSocket for real-time streaming
- **Browser Automation:** browser-use (AI-native Playwright wrapper)
- **LLM:** Gemini 3 Flash (optimized for agentic workflows)
- **Frontend:** Vanilla JS + WebSocket client

## 📁 Project Structure

```
versus-ai/
├── backend/              # FastAPI server
├── frontend/             # Web dashboard
├── tests/                # Test suite
└── docs/                 # Documentation
```

## 🎯 Key Features

- ✅ **3 Default Personas:** Margaret (Accessibility), Alex (Speed), David (Security)
- ✅ **Custom Persona Builder:** Template-based + advanced prompt editing
- ✅ **Network Simulation:** 4G, 3G, Slow 3G throttling
- ✅ **Real-time Streaming:** Live thought bubbles + screenshots
- ✅ **Smart Root Cause Analysis:** Auto-routes bugs to correct team
- ✅ **Competitive Comparison:** Side-by-side Deriv vs Competitor testing

## 📊 Demo Flow

1. Select personas (Margaret, Alex, David) or create custom
2. Enter Deriv URL + Competitor URL
3. Choose network profile (4G/3G/Slow3G)
4. Click "Start Battle"
5. Watch live 2×3 grid of agents navigating sites
6. Review final scorecard + Slack alerts

## 🧪 Running Tests

```bash
pytest tests/ -v
```

## 📝 License

MIT License - Deriv Hackathon 2026

## 🤝 Team

5-person team - 24-hour build
