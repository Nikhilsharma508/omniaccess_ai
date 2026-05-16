"""
Entry point — starts the macOS AI Accessibility Assistant backend.

On startup:
1. Load settings via ``config/settings.py``.
2. Configure logging via ``utils/logging_setup.py``.
3. Check macOS Accessibility permission via ``utils/permissions.py``.
4. Initialise ChromaDB store (``rag/store.py``).
5. Initialise SQLite session store (``memory/session.py``).
6. Initialise diskcache (``memory/cache.py``).
7. Start the FastAPI app via ``uvicorn``.

The speech listening loop runs as a background asyncio task, triggered
by the ``POST /start`` endpoint.  No business logic lives here —
this file only wires components together.

Usage:
    uv run python -m backend.main
    uv run python -m backend.main --debug
"""

from __future__ import annotations

import argparse
import logging
import sys

logger = logging.getLogger(__name__)


def main() -> None:
    """Application entry point — initialise all subsystems and start the server."""

    # ── Parse CLI args ────────────────────────────────────────────
    parser = argparse.ArgumentParser(
        description="macOS AI Accessibility Assistant backend"
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Set LOG_LEVEL=DEBUG regardless of .env value.",
    )
    args = parser.parse_args()

    # ── 1. Load settings ──────────────────────────────────────────
    from backend.config.settings import get_settings

    settings = get_settings()

    if args.debug:
        import os
        os.environ["LOG_LEVEL"] = "DEBUG"
        # Clear cached settings so debug level takes effect
        get_settings.cache_clear()
        settings = get_settings()

    # ── 2. Configure logging ──────────────────────────────────────
    from backend.utils.logging_setup import setup_logging
    setup_logging()
    logger.info("=" * 60)
    logger.info("macOS AI Accessibility Assistant — starting up")
    logger.info("=" * 60)

    # ── 3. Check AX permissions ───────────────────────────────────
    from backend.utils.permissions import AccessibilityPermissionError, check_accessibility
    try:
        check_accessibility(open_settings=True)
    except AccessibilityPermissionError:
        logger.warning(
            "Accessibility permission not granted — "
            "AX features will be unavailable. "
            "The server will still start for testing with /command endpoint."
        )

    # ── 4. Initialise ChromaDB ────────────────────────────────────
    from backend.rag.store import init_store
    try:
        init_store()
        logger.info("ChromaDB store initialised.")
    except Exception as exc:
        logger.error("ChromaDB init failed: %s", exc, exc_info=True)
        logger.warning("RAG features will be unavailable.")

    # ── 5. Initialise SQLite ──────────────────────────────────────
    from backend.memory.session import init_db
    try:
        init_db()
        logger.info("SQLite session store initialised.")
    except Exception as exc:
        logger.error("SQLite init failed: %s", exc, exc_info=True)

    # ── 6. Initialise diskcache ───────────────────────────────────
    # Just importing triggers lazy init on first use — no explicit call needed
    logger.info("Diskcache will initialise on first use at %s", settings.abs_cache_dir)

    # ── 7. Start FastAPI via uvicorn ──────────────────────────────
    import uvicorn

    logger.info(
        "Starting uvicorn on %s:%d",
        settings.api_host,
        settings.api_port,
    )

    uvicorn.run(
        "backend.api.server:app",
        host=settings.api_host,
        port=settings.api_port,
        log_level=settings.log_level.lower(),
        reload=False,
    )


if __name__ == "__main__":
    main()
