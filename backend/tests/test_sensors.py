"""Tests for sensors — screen sensor and vision sensor."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest


# ── Screen Sensor ────────────────────────────────────────────────────

class TestScreenSensor:
    """Tests for screen_sensor.py."""

    def test_find_element_exact_match_preferred(self):
        """find_element prefers exact match over substring."""
        from backend.sensors.screen_sensor import find_element

        screen = {
            "app_name": "Test",
            "elements": [
                {"label": "Bookmark", "role": "AXButton", "ax_ref": None},
                {"label": "OK", "role": "AXButton", "ax_ref": None},
            ],
        }
        result = find_element("OK", screen_state=screen)
        assert result is not None
        assert result["label"] == "OK"

    def test_find_element_substring_fallback(self):
        """find_element falls back to substring when no exact match."""
        from backend.sensors.screen_sensor import find_element

        screen = {
            "app_name": "Test",
            "elements": [
                {"label": "Search Google", "role": "AXTextField", "ax_ref": None},
            ],
        }
        result = find_element("Google", screen_state=screen)
        assert result is not None
        assert "Google" in result["label"]

    def test_find_element_not_found(self):
        """find_element returns None when nothing matches."""
        from backend.sensors.screen_sensor import find_element

        screen = {
            "app_name": "Test",
            "elements": [
                {"label": "OK", "role": "AXButton", "ax_ref": None},
            ],
        }
        result = find_element("Cancel", screen_state=screen)
        assert result is None

    def test_find_element_with_role_filter(self):
        """find_element filters by role."""
        from backend.sensors.screen_sensor import find_element

        screen = {
            "app_name": "Test",
            "elements": [
                {"label": "Submit", "role": "AXStaticText", "ax_ref": None},
                {"label": "Submit", "role": "AXButton", "ax_ref": None},
            ],
        }
        result = find_element("Submit", role="AXButton", screen_state=screen)
        assert result is not None
        assert result["role"] == "AXButton"

    def test_extract_element_skips_non_interactive(self):
        """_extract_element returns None for non-interactive roles."""
        from backend.sensors.screen_sensor import _extract_element

        mock_el = MagicMock()
        with patch("backend.sensors.screen_sensor._get_ax_attribute") as mock_get:
            mock_get.return_value = "AXScrollBar"  # Not in _INTERACTIVE_ROLES
            result = _extract_element(mock_el)
            assert result is None


# ── Vision Sensor ────────────────────────────────────────────────────

class TestVisionSensor:
    """Tests for vision_sensor.py (screenshot only)."""

    def test_capture_screenshot_quartz_fallback(self):
        """capture_screenshot tries Quartz then mss."""
        from backend.sensors.vision_sensor import capture_screenshot

        # Mock both as failing, should raise RuntimeError
        with patch("backend.sensors.vision_sensor._capture_screenshot_quartz", return_value=None):
            with patch("backend.sensors.vision_sensor._capture_screenshot_mss", return_value=None):
                with pytest.raises(RuntimeError, match="Failed to capture"):
                    capture_screenshot()

    def test_capture_screenshot_quartz_success(self):
        """capture_screenshot returns bytes when Quartz works."""
        from backend.sensors.vision_sensor import capture_screenshot

        fake_jpeg = b"\xff\xd8\xff\xe0test_jpeg_data"
        with patch("backend.sensors.vision_sensor._capture_screenshot_quartz", return_value=fake_jpeg):
            result = capture_screenshot()
            assert result == fake_jpeg

    def test_capture_screenshot_mss_fallback(self):
        """capture_screenshot falls back to mss when Quartz fails."""
        from backend.sensors.vision_sensor import capture_screenshot

        fake_jpeg = b"\xff\xd8\xff\xe0mss_jpeg_data"
        with patch("backend.sensors.vision_sensor._capture_screenshot_quartz", return_value=None):
            with patch("backend.sensors.vision_sensor._capture_screenshot_mss", return_value=fake_jpeg):
                result = capture_screenshot()
                assert result == fake_jpeg
