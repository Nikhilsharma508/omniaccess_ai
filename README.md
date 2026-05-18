# macOS AI Accessibility Assistant

Voice-controlled desktop assistant that listens for spoken commands, understands screen state via macOS Accessibility APIs, plans and executes multi-step GUI interactions, and streams real-time progress via WebSocket.

## Quick Start

```bash
# Install dependencies
npm install

# Start both backend and frontend
npm run dev:all

# Or run individually:
npm run backend   # Start FastAPI backend only
npm run frontend  # Start Vite dev server only
```

## Requirements

- **Python 3.13+** with `uv` package manager
- **Node.js 18+** with npm
- **Ollama** running locally (for LLM capabilities)
- **macOS** with Accessibility and Microphone permissions

## Environment Setup

Create a `.env` file in the project root (copy from `.env.example`):

```bash
# LLM Configuration
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=gemma4:31b-cloud
OLLAMA_VISION_MODEL=gemma4:31b-cloud
OLLAMA_EMBEDDING_MODEL=qwen3-embedding:0.6b

# RAG / ChromaDB
CHROMA_PERSIST_DIR=./data/chromadb

# Session / Cache
SQLITE_DB_PATH=./data/sessions.db
DISKCACHE_DIR=./data/cache
CACHE_LLM_TTL_SECONDS=3600
CACHE_SCREEN_TTL_SECONDS=5

# Speech
SPEECH_LANGUAGE=en-US
SPEECH_ENERGY_THRESHOLD=300
SPEECH_PAUSE_THRESHOLD=0.8

# TTS
TTS_ENABLED=true
TTS_VOICE=Samantha

# API
API_HOST=0.0.0.0
API_PORT=8000

# Logging
LOG_LEVEL=INFO
```

## Architecture

```
┌─────────────────┐     WebSocket     ┌─────────────────┐
│   React/Vite    │ ◄──────────────► │   FastAPI       │
│   Frontend      │   ws://localhost: │   Backend       │
│   (Port 5173)   │   8000/ws        │   (Port 8000)   │
└────────┬────────┘                  └────────┬────────┘
         │                                    │
         │                          ┌─────────┴─────────┐
         │                          │   LangGraph       │
         │                          │   Workflow        │
         │                          └─────────┬─────────┘
         │                                    │
    ┌────┴────┐                         ┌─────┴─────┐
    │ Sensors │                         │ Actuators │
    │         │                         │           │
    │ - Speech│                         │ - AX API  │
    │ - Screen│                         │ - Mouse   │
    │ - Vision│                         │ - Shell   │
    └─────────┘                         └───────────┘
```

### Backend Components

| Directory | Purpose |
|-----------|---------|
| `sensors/` | Voice input, AX tree screen state, screenshot fallback |
| `actuators/` | AX API actions, mouse control, app launching |
| `planner/` | Jinja2 prompts + Ollama LLM for planning |
| `rag/` | ChromaDB for persistent memory |
| `memory/` | SQLite for session persistence |
| `tools/` | LangGraph tool nodes: launch_app, click, scroll |

### Frontend

- React 19 + TypeScript + Vite
- WebSocket connection to backend
- Real-time state updates (listening, thinking, acting)
- Chat interface with action logs

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/ws` | WebSocket | Real-time event streaming |
| `/start` | POST | Start listening loop |
| `/stop` | POST | Stop listening loop |
| `/command` | POST | Inject text command |
| `/status` | GET | Current session status |
| `/sessions` | GET | List recent sessions |
| `/sessions/{id}` | GET | Get session details |

## macOS Permissions

The app requires:
- **Accessibility** - for reading screen elements and performing actions
- **Microphone** - for voice input

Check permissions in System Settings → Privacy & Security → Accessibility (and Microphone).

## Development

```bash
# Run tests
pytest

# Debug mode (verbose logging)
uv run python backend/main.py --debug

# Clean ports before restart
npm run clean
```