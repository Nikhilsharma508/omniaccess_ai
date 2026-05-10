"""
FastAPI Application Factory.

Creates and configures the FastAPI app instance with:
  - CORS middleware (allowing the Vite frontend dev server)
  - Router mounting from routes.py
  - Lifespan events for startup/shutdown resource management
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.src.config import settings
from backend.src.api.routes import router
from backend.src.utils.logging import setup_logging

# Apply custom settings to logger infrastructure
setup_logging()

# ─── Module Logger ────────────────────────────────────────────────────
logger = logging.getLogger(__name__)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  LIFESPAN — startup/shutdown resource management
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Manages application lifecycle events.

    On startup: Initialize the speech sensor, agent graph, etc.
    On shutdown: Gracefully stop background services.
    """
    # ─── STARTUP ──────────────────────────────────────────────────────
    logger.info("═══ AutomateEverything Backend Starting ═══")
    logger.info(f"Ollama model: {settings.ollama_model}")
    logger.info(f"Ollama URL: {settings.ollama_base_url}")
    logger.info(f"CORS origins: {settings.cors_origins}")

    yield  # Application is running

    # ─── SHUTDOWN ─────────────────────────────────────────────────────
    logger.info("═══ AutomateEverything Backend Shutting Down ═══")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  APP CREATION
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

app = FastAPI(
    title="AutomateEverything API",
    description="AI Accessibility Assistant — control your macOS computer with voice and text",
    version="0.1.0",
    lifespan=lifespan,
)

# ─── CORS Middleware ──────────────────────────────────────────────────
# Allow the Vite frontend dev server to make cross-origin requests
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Mount the API router ────────────────────────────────────────────
app.include_router(router)
