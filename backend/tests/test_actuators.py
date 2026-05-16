"""
Tests for the actuator modules: AX, mouse, and shell actuators.

Uses mocks for macOS-specific APIs (ApplicationServices, pyautogui, subprocess).
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from backend.models import UIElement


# ── AX Actuator Tests ────────────────────────────────────────────────

class TestAXActuator:
    """Test suite for ``actuators/ax_actuator.py``."""

    def test_missing_ax_ref_raises(self):
        """Pressing an element without ax_ref raises MissingAXRefError."""
        from backend.actuators.ax_actuator import MissingAXRefError, press

        element = UIElement(label="OK", role="AXButton", ax_ref=None)
        with pytest.raises(MissingAXRefError):
            press(element)

    def test_set_value_missing_ref_raises(self):
        """Setting value without ax_ref raises MissingAXRefError."""
        from backend.actuators.ax_actuator import MissingAXRefError, set_value

        element = UIElement(label="Name", role="AXTextField", ax_ref=None)
        with pytest.raises(MissingAXRefError):
            set_value(element, "hello")


# ── Mouse Actuator Tests ─────────────────────────────────────────────

class TestMouseActuator:
    """Test suite for ``actuators/mouse_actuator.py``."""

    @patch("backend.actuators.mouse_actuator.pyautogui")
    def test_click_left(self, mock_pyautogui):
        """Left click calls pyautogui.click with centre coordinates."""
        from backend.actuators.mouse_actuator import ClickType, click

        result = click(100, 200, 80, 30, ClickType.LEFT)
        assert result is True
        mock_pyautogui.click.assert_called_once_with(140, 215)

    @patch("backend.actuators.mouse_actuator.pyautogui")
    def test_click_right(self, mock_pyautogui):
        """Right click calls pyautogui.rightClick."""
        from backend.actuators.mouse_actuator import ClickType, click

        result = click(100, 200, 80, 30, ClickType.RIGHT)
        assert result is True
        mock_pyautogui.rightClick.assert_called_once()

    @patch("backend.actuators.mouse_actuator.pyautogui")
    def test_scroll_down(self, mock_pyautogui):
        """Scroll down sends negative scroll clicks."""
        from backend.actuators.mouse_actuator import scroll

        result = scroll(100, 200, 0, 0, "down", 5)
        assert result is True
        mock_pyautogui.scroll.assert_called_once_with(-5)


# ── Shell Actuator Tests ─────────────────────────────────────────────

class TestShellActuator:
    """Test suite for ``actuators/shell_actuator.py``."""

    @patch("backend.actuators.shell_actuator.subprocess.run")
    def test_launch_app_success(self, mock_run):
        """Successful app launch returns True."""
        from backend.actuators.shell_actuator import launch_app

        mock_run.return_value = MagicMock(returncode=0, stderr="")
        result = launch_app("Safari")
        assert result is True
        mock_run.assert_called_once()

    @patch("backend.actuators.shell_actuator.subprocess.run")
    def test_launch_app_failure(self, mock_run):
        """Failed app launch raises RuntimeError."""
        from backend.actuators.shell_actuator import launch_app

        mock_run.return_value = MagicMock(returncode=1, stderr="not found")
        with pytest.raises(RuntimeError, match="Could not launch"):
            launch_app("NonExistentApp")

    @patch("backend.actuators.shell_actuator.subprocess.run")
    def test_speak_disabled(self, mock_run):
        """TTS does not call subprocess when disabled."""
        from backend.actuators.shell_actuator import speak

        with patch("backend.actuators.shell_actuator.get_settings") as mock_settings:
            mock_settings.return_value.tts_enabled = False
            result = speak("hello")
            assert result is False
            mock_run.assert_not_called()

    @patch("backend.actuators.shell_actuator.subprocess.run")
    def test_speak_enabled(self, mock_run):
        """TTS calls macOS say command when enabled."""
        from backend.actuators.shell_actuator import speak

        with patch("backend.actuators.shell_actuator.get_settings") as mock_settings:
            mock_settings.return_value.tts_enabled = True
            mock_settings.return_value.tts_voice = "Samantha"
            mock_run.return_value = MagicMock(returncode=0)
            result = speak("hello world")
            assert result is True
            mock_run.assert_called_once()
