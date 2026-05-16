"""
Logging configuration for the macOS AI Accessibility Assistant.

Call ``setup_logging()`` once at startup (from ``main.py``) to configure
the root Python logger. After that, every module should obtain its own
named logger via ``logging.getLogger(__name__)`` — never use the root
logger directly in component code.

Log output goes to:
  1. A daily-rotating file in ``LOG_DIR`` (``assistant_YYYY-MM-DD.log``).
  2. Stdout for development convenience.
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime, timezone
from logging.handlers import TimedRotatingFileHandler

from backend.config.settings import get_settings

# ── Format ────────────────────────────────────────────────────────────
_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"


def setup_logging() -> None:
    """Configure the root logger with file + stdout handlers.

    Reads ``LOG_DIR`` and ``LOG_LEVEL`` from the application settings.
    Creates the log directory if it does not exist.

    Raises:
        OSError: If the log directory cannot be created.
    """
    settings = get_settings()
    log_dir = settings.abs_log_dir
    log_dir.mkdir(parents=True, exist_ok=True)

    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    # ── Root logger ───────────────────────────────────────────────
    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # Avoid adding duplicate handlers on repeated calls (e.g. in tests)
    if root_logger.handlers:
        return

    formatter = logging.Formatter(_LOG_FORMAT)

    # ── File handler (daily rotation) ─────────────────────────────
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    log_file = log_dir / f"assistant_{today}.log"
    file_handler = TimedRotatingFileHandler(
        filename=str(log_file),
        when="midnight",
        interval=1,
        backupCount=30,
        encoding="utf-8",
        utc=True,
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    # ── Stdout handler ────────────────────────────────────────────
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setLevel(level)
    stream_handler.setFormatter(formatter)
    root_logger.addHandler(stream_handler)

    root_logger.info("Logging initialised — level=%s, file=%s", settings.log_level, log_file)
