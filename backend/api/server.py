"""
FastAPI application — REST endpoints + WebSocket manager.

Provides:
- ``POST /start`` — start the listening loop.
- ``POST /stop`` — request graceful stop.
- ``POST /command`` — inject a text command (bypasses speech).
- ``GET /status`` — current session status.
- ``GET /sessions`` — recent sessions from SQLite.
- ``GET /sessions/{session_id}`` — session details.
- ``GET /ws`` — WebSocket for real-time event streaming.

No business logic lives here — this file only wires together the
workflow, sensors, and memory components.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.config.settings import get_settings
from backend.memory import session as session_store
from backend.models import WebSocketEvent

logger = logging.getLogger(__name__)


# ── WebSocket connection manager ──────────────────────────────────────

class ConnectionManager:
    """Manages active WebSocket connections for broadcasting events.

    Thread-safe via asyncio lock. Supports multiple simultaneous clients.
    """

    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        """Accept and register a new WebSocket connection.

        Args:
            websocket: The incoming WebSocket.
        """
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)
        logger.info("WebSocket connected — total: %d", len(self._connections))

    async def disconnect(self, websocket: WebSocket) -> None:
        """Remove a WebSocket connection.

        Args:
            websocket: The disconnecting WebSocket.
        """
        async with self._lock:
            self._connections.discard(websocket)
        logger.info("WebSocket disconnected — total: %d", len(self._connections))

    async def broadcast(self, event: WebSocketEvent) -> None:
        """Send an event to all connected WebSocket clients.

        Silently removes clients that have disconnected.

        Args:
            event: The event to broadcast.
        """
        payload = event.model_dump_json()
        dead: list[WebSocket] = []

        async with self._lock:
            targets = list(self._connections)

        for ws in targets:
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)

        if dead:
            async with self._lock:
                for ws in dead:
                    self._connections.discard(ws)


# ── Singleton manager ─────────────────────────────────────────────────
manager = ConnectionManager()


# ── Request / response schemas ────────────────────────────────────────

class CommandRequest(BaseModel):
    """Body for ``POST /command``."""
    transcript: str


class StatusResponse(BaseModel):
    """Response for ``GET /status``."""
    status: str = "idle"
    session_id: str = ""
    current_step: str = ""


# ── Shared workflow state ─────────────────────────────────────────────

_workflow_task: asyncio.Task | None = None
_stop_flag: bool = False
_current_session_id: str = ""
_current_step_desc: str = ""


# ── App lifecycle ─────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle hook."""
    session_store.init_db()
    logger.info("FastAPI server starting.")
    yield
    # Shutdown cleanup
    session_store.close()
    logger.info("FastAPI server stopped.")


# ── FastAPI app ───────────────────────────────────────────────────────

app = FastAPI(
    title="macOS AI Accessibility Assistant",
    description="Voice-controlled desktop assistant API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── REST endpoints ────────────────────────────────────────────────────

@app.post("/start")
async def start_listening() -> dict[str, str]:
    """Start the listening loop (spawns the workflow in a background task).

    Returns:
        ``{"status": "started"}`` or ``{"status": "already_running"}``.
    """
    global _workflow_task, _stop_flag

    if _workflow_task and not _workflow_task.done():
        return {"status": "already_running"}

    _stop_flag = False

    # Import here to avoid circular imports
    from backend.workflow import run_listening_loop

    _workflow_task = asyncio.create_task(
        run_listening_loop(manager, lambda: _stop_flag)
    )
    logger.info("Listening loop started.")
    return {"status": "started"}


@app.post("/stop")
async def stop_listening() -> dict[str, str]:
    """Set the stop flag — workflow exits gracefully after the current step.

    Returns:
        ``{"status": "stopping"}``.
    """
    global _stop_flag
    _stop_flag = True
    logger.info("Stop requested.")
    return {"status": "stopping"}


@app.post("/command")
async def inject_command(body: CommandRequest) -> dict[str, str]:
    """Manually inject a transcript string, bypassing speech input.

    Useful for testing and debugging.

    Args:
        body: JSON body with ``transcript`` field.

    Returns:
        ``{"status": "accepted", "transcript": "..."}``.
    """
    from backend.workflow import run_single_command

    asyncio.create_task(run_single_command(body.transcript, manager))
    logger.info("Injected command: '%s'", body.transcript[:80])
    return {"status": "accepted", "transcript": body.transcript}


@app.get("/status")
async def get_status() -> StatusResponse:
    """Return current session status (running/idle/error).

    Returns:
        A ``StatusResponse`` with status, session_id, and current step.
    """
    if _workflow_task and not _workflow_task.done():
        return StatusResponse(
            status="running",
            session_id=_current_session_id,
            current_step=_current_step_desc,
        )
    return StatusResponse(status="idle")


@app.get("/sessions")
async def list_sessions(limit: int = 20) -> list[dict[str, Any]]:
    """Return the most recent sessions from SQLite.

    Args:
        limit: Maximum number of sessions to return.

    Returns:
        A list of session dicts.
    """
    return session_store.get_recent_sessions(limit=limit)


@app.get("/sessions/{session_id}")
async def get_session(session_id: str) -> dict[str, Any]:
    """Return full details of a specific session.

    Args:
        session_id: The session UUID.

    Returns:
        Session dict, or ``{"error": "not_found"}``.
    """
    result = session_store.get_session(session_id)
    if result is None:
        return {"error": "not_found"}
    return result


# ── WebSocket endpoint ────────────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """WebSocket endpoint for real-time event streaming.

    Keeps the connection alive and removes it on disconnect.

    Args:
        websocket: The incoming WebSocket connection.
    """
    await manager.connect(websocket)
    try:
        while True:
            # Keep connection alive; client can send pings
            await websocket.receive_text()
    except WebSocketDisconnect:
        await manager.disconnect(websocket)
    except Exception:
        await manager.disconnect(websocket)
