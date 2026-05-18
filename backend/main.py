# TODO: LLM part needs to be integrated later.
"""
Entry point — initialises the backend subsystems.

On startup:
  1. Load settings from .env.
  2. Configure logging (file + stdout).
  3. Check macOS Accessibility permission.
  4. Print ready message.

No server, no LLM. Use manual_test.py to interact.
"""

from __future__ import annotations

import logging
import sys

logger = logging.getLogger(__name__)


def main() -> None:
    """Initialise all subsystems and print ready status."""

    # ── 1. Load settings ──────────────────────────────────────────
    from backend.config.settings import get_settings

    settings = get_settings()

    # ── 2. Configure logging ──────────────────────────────────────
    from backend.utils.logging_setup import setup_logging

    setup_logging()
    logger.info("=" * 50)
    logger.info("macOS AI Accessibility Assistant — starting up")
    logger.info("=" * 50)

    # ── 3. Check AX permissions ───────────────────────────────────
    from backend.utils.permissions import (
        AccessibilityPermissionError,
        check_accessibility,
    )

    try:
        check_accessibility(open_settings=True)
    except AccessibilityPermissionError:
        logger.warning(
            "Accessibility permission not granted — "
            "AX features will be unavailable."
        )

    # ── Ready ─────────────────────────────────────────────────────
    logger.info("Backend initialised. Use manual_test.py to interact.")
    print("\n✅ Backend ready. Run manual_test.py to test.\n")


if __name__ == "__main__":
    main()
