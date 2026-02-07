# Backend - FastAPI

## Setup

1. **Create virtual environment:**
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

2. **Install dependencies:**
```bash
pip install -r requirements.txt
```

3. **Run development server:**
```bash
fastapi dev main.py
```

The server will start at:
- **API:** http://127.0.0.1:8000
- **Docs:** http://127.0.0.1:8000/docs
- **ReDoc:** http://127.0.0.1:8000/redoc

## Project Structure

```
backend/
├── main.py           # Main FastAPI application
├── routers/          # API route modules
├── utils/            # Helper functions
└── requirements.txt  # Python dependencies
```

## Development

- The server auto-reloads on code changes
- Interactive API docs available at `/docs`
- Alternative docs at `/redoc`
