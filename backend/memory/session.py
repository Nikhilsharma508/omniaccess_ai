"""
SQLite session persistence — create, read, update sessions across restarts.

Maintains a ``sessions`` table in a SQLite database at ``SQLITE_DB_PATH``.
All operations are safe for concurrent access (``check_same_thread=False``
with serialised writes via a threading lock).

The same database file may also be used by the LangGraph
``MemorySaver`` checkpointer (different table names, no conflict).
"""

from __future__ import annotations

import logging
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)

# ── Module-level lock for serialised writes ───────────────────────────
_write_lock = threading.Lock()

# ── Module-level connection (initialised lazily) ──────────────────────
_connection: sqlite3.Connection | None = None


def _get_conn() -> sqlite3.Connection:
    """Return the module-level SQLite connection, creating it if needed.

    Returns:
        An open ``sqlite3.Connection`` with ``check_same_thread=False``
        and ``row_factory=sqlite3.Row``.
    """
    global _connection
    if _connection is None:
        settings = get_settings()
        db_path = settings.abs_sqlite_path
        db_path.parent.mkdir(parents=True, exist_ok=True)

        _connection = sqlite3.connect(
            str(db_path),
            check_same_thread=False,
        )
        _connection.row_factory = sqlite3.Row
        logger.info("SQLite session store opened at %s", db_path)
    return _connection


def init_db() -> None:
    """Create the ``sessions`` table if it does not already exist.

    Safe to call multiple times (uses ``CREATE TABLE IF NOT EXISTS``).
    """
    conn = _get_conn()
    with _write_lock:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id   TEXT PRIMARY KEY,
                created_at   TEXT NOT NULL,
                updated_at   TEXT NOT NULL,
                transcript   TEXT DEFAULT '',
                status       TEXT DEFAULT 'running',
                steps_completed INTEGER DEFAULT 0,
                steps_total    INTEGER DEFAULT 0,
                error_message  TEXT DEFAULT ''
            )
            """
        )
        conn.commit()
    logger.info("Sessions table initialised.")


def create_session(transcript: str = "", steps_total: int = 0) -> str:
    """Create a new session and return its UUID.

    Args:
        transcript: The original spoken command.
        steps_total: Number of planned steps (may be updated later).

    Returns:
        The new session's UUID hex string.
    """
    session_id = uuid.uuid4().hex
    now = datetime.now(timezone.utc).isoformat()
    conn = _get_conn()

    with _write_lock:
        conn.execute(
            """
            INSERT INTO sessions
                (session_id, created_at, updated_at, transcript, status,
                 steps_completed, steps_total)
            VALUES (?, ?, ?, ?, 'running', 0, ?)
            """,
            (session_id, now, now, transcript, steps_total),
        )
        conn.commit()

    logger.info("Created session %s", session_id)
    return session_id


def update_step(session_id: str, steps_completed: int) -> None:
    """Update the step progress for a session.

    Args:
        session_id: The session to update.
        steps_completed: Number of steps completed so far.
    """
    now = datetime.now(timezone.utc).isoformat()
    conn = _get_conn()

    with _write_lock:
        conn.execute(
            """
            UPDATE sessions
            SET steps_completed = ?, updated_at = ?
            WHERE session_id = ?
            """,
            (steps_completed, now, session_id),
        )
        conn.commit()


def mark_complete(session_id: str) -> None:
    """Mark a session as completed successfully.

    Args:
        session_id: The session to mark.
    """
    now = datetime.now(timezone.utc).isoformat()
    conn = _get_conn()

    with _write_lock:
        conn.execute(
            """
            UPDATE sessions
            SET status = 'completed', updated_at = ?
            WHERE session_id = ?
            """,
            (now, session_id),
        )
        conn.commit()
    logger.info("Session %s marked complete", session_id)


def mark_failed(session_id: str, error_message: str = "") -> None:
    """Mark a session as failed with an error message.

    Args:
        session_id: The session to mark.
        error_message: Description of the failure.
    """
    now = datetime.now(timezone.utc).isoformat()
    conn = _get_conn()

    with _write_lock:
        conn.execute(
            """
            UPDATE sessions
            SET status = 'failed', error_message = ?, updated_at = ?
            WHERE session_id = ?
            """,
            (error_message, now, session_id),
        )
        conn.commit()
    logger.warning("Session %s marked failed: %s", session_id, error_message[:100])


def get_session(session_id: str) -> dict[str, Any] | None:
    """Retrieve a session by ID.

    Args:
        session_id: The session UUID to look up.

    Returns:
        A dict of session fields, or ``None`` if not found.
    """
    conn = _get_conn()
    row = conn.execute(
        "SELECT * FROM sessions WHERE session_id = ?",
        (session_id,),
    ).fetchone()

    if row is None:
        return None
    return dict(row)


def get_recent_sessions(limit: int = 20) -> list[dict[str, Any]]:
    """Retrieve the most recent sessions, ordered by creation time.

    Args:
        limit: Maximum number of sessions to return.

    Returns:
        A list of session dicts.
    """
    conn = _get_conn()
    rows = conn.execute(
        "SELECT * FROM sessions ORDER BY created_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def close() -> None:
    """Close the SQLite connection (for clean shutdown)."""
    global _connection
    if _connection is not None:
        _connection.close()
        _connection = None
        logger.info("SQLite session store closed.")
