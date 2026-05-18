"""Tests for utils — permissions and logging setup."""

from __future__ import annotations

from unittest.mock import patch

import pytest


# ── Permissions ──────────────────────────────────────────────────────

class TestPermissions:
    """Tests for utils/permissions.py."""

    @patch("backend.utils.permissions._is_trusted", return_value=True)
    def test_check_passes_when_trusted(self, mock_trusted):
        """check_accessibility passes silently when trusted."""
        from backend.utils.permissions import check_accessibility

        # Should not raise
        check_accessibility(open_settings=False)

    @patch("backend.utils.permissions._is_trusted", return_value=False)
    @patch("backend.utils.permissions._open_accessibility_settings")
    def test_check_raises_when_untrusted(self, mock_open, mock_trusted):
        """check_accessibility raises when not trusted."""
        from backend.utils.permissions import (
            AccessibilityPermissionError,
            check_accessibility,
        )

        with pytest.raises(AccessibilityPermissionError):
            check_accessibility(open_settings=False)


# ── Logging Setup ────────────────────────────────────────────────────

class TestLoggingSetup:
    """Tests for utils/logging_setup.py."""

    def test_setup_logging_is_idempotent(self):
        """Calling setup_logging twice does not add duplicate handlers."""
        import logging

        from backend.utils.logging_setup import setup_logging

        # Clear any existing handlers from other tests
        root = logging.getLogger()
        original_count = len(root.handlers)

        setup_logging()
        count_after_first = len(root.handlers)

        setup_logging()
        count_after_second = len(root.handlers)

        # Should not increase on second call
        assert count_after_second == count_after_first
