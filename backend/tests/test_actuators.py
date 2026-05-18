"""Tests for actuators — AX, mouse, and shell."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest


# ── AX Actuator ──────────────────────────────────────────────────────

class TestAXActuator:
    """Tests for ax_actuator.py."""

    def test_missing_ax_ref_raises_on_press(self):
        """Pressing an element without ax_ref raises MissingAXRefError."""
        from backend.actuators.ax_actuator import MissingAXRefError, press

        element = {"label": "OK", "role": "AXButton", "ax_ref": None}
        with pytest.raises(MissingAXRefError):
            press(element)

    def test_missing_ax_ref_raises_on_set_value(self):
        """set_value without ax_ref raises MissingAXRefError."""
        from backend.actuators.ax_actuator import MissingAXRefError, set_value

        element = {"label": "Name", "role": "AXTextField", "ax_ref": None}
        with pytest.raises(MissingAXRefError):
            set_value(element, "hello")

    def test_missing_ax_ref_raises_on_show_menu(self):
        """show_menu without ax_ref raises MissingAXRefError."""
        from backend.actuators.ax_actuator import MissingAXRefError, show_menu

        element = {"label": "Item", "role": "AXButton", "ax_ref": None}
        with pytest.raises(MissingAXRefError):
            show_menu(element)


# ── Mouse Actuator ───────────────────────────────────────────────────

class TestMouseActuator:
    """Tests for mouse_actuator.py."""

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
    def test_double_click(self, mock_pyautogui):
        """Double click calls pyautogui.doubleClick."""
        from backend.actuators.mouse_actuator import double_click

        result = double_click(100, 200, 80, 30)
        assert result is True
        mock_pyautogui.doubleClick.assert_called_once()

    @patch("backend.actuators.mouse_actuator.pyautogui")
    def test_click_at(self, mock_pyautogui):
        """click_at calls pyautogui.click at exact coordinates."""
        from backend.actuators.mouse_actuator import click_at

        result = click_at(500, 300)
        assert result is True
        mock_pyautogui.click.assert_called_once_with(500, 300)

    @patch("backend.actuators.mouse_actuator.pyautogui")
    def test_scroll_down(self, mock_pyautogui):
        """Scroll down sends negative scroll clicks."""
        from backend.actuators.mouse_actuator import scroll

        result = scroll(100, 200, 0, 0, "down", 5)
        assert result is True
        mock_pyautogui.scroll.assert_called_once_with(-5)

    @patch("backend.actuators.mouse_actuator.pyautogui")
    def test_scroll_up(self, mock_pyautogui):
        """Scroll up sends positive scroll clicks."""
        from backend.actuators.mouse_actuator import scroll

        result = scroll(0, 0, 0, 0, "up", 3)
        assert result is True
        mock_pyautogui.scroll.assert_called_once_with(3)

    @patch("backend.actuators.mouse_actuator.pyautogui")
    def test_key_press(self, mock_pyautogui):
        """key_press calls pyautogui.press."""
        from backend.actuators.mouse_actuator import key_press

        result = key_press("enter")
        assert result is True
        mock_pyautogui.press.assert_called_once_with("enter")

    @patch("backend.actuators.mouse_actuator.pyautogui")
    def test_hotkey(self, mock_pyautogui):
        """hotkey calls pyautogui.hotkey."""
        from backend.actuators.mouse_actuator import hotkey

        result = hotkey("command", "c")
        assert result is True
        mock_pyautogui.hotkey.assert_called_once_with("command", "c")

    @patch("backend.actuators.mouse_actuator.pyautogui")
    def test_type_text(self, mock_pyautogui):
        """type_text calls pyautogui.write."""
        from backend.actuators.mouse_actuator import type_text

        result = type_text("hello world")
        assert result is True
        mock_pyautogui.write.assert_called_once_with("hello world", interval=0.02)

    @patch("backend.actuators.mouse_actuator.pyautogui")
    def test_drag(self, mock_pyautogui):
        """drag moves to start and drags."""
        from backend.actuators.mouse_actuator import drag

        result = drag(100, 100, 200, 200, 0.5)
        assert result is True
        mock_pyautogui.moveTo.assert_called_once()
        mock_pyautogui.drag.assert_called_once()

    @patch("backend.actuators.mouse_actuator.pyautogui")
    def test_get_screen_size(self, mock_pyautogui):
        """get_screen_size returns width and height."""
        from backend.actuators.mouse_actuator import get_screen_size

        mock_pyautogui.size.return_value = MagicMock(width=1920, height=1080)
        w, h = get_screen_size()
        assert w == 1920
        assert h == 1080


# ── Shell Actuator ───────────────────────────────────────────────────

class TestShellActuator:
    """Tests for shell_actuator.py."""

    @patch("backend.actuators.shell_actuator.subprocess.run")
    @patch("backend.actuators.shell_actuator.activate_app")
    def test_launch_app_success(self, mock_activate, mock_run):
        """Successful app launch returns True."""
        from backend.actuators.shell_actuator import launch_app

        mock_run.return_value = MagicMock(returncode=0, stderr="")
        result = launch_app("Safari")
        assert result is True

    @patch("backend.actuators.shell_actuator.subprocess.run")
    def test_launch_app_failure(self, mock_run):
        """Failed app launch raises RuntimeError."""
        from backend.actuators.shell_actuator import launch_app

        mock_run.return_value = MagicMock(returncode=1, stderr="not found")
        with pytest.raises(RuntimeError, match="Could not launch"):
            launch_app("NonExistentApp")

    @patch("backend.actuators.shell_actuator.subprocess.Popen")
    def test_speak_disabled(self, mock_popen):
        """TTS does not call subprocess when disabled."""
        from backend.actuators.shell_actuator import speak

        with patch("backend.actuators.shell_actuator.get_settings") as mock_settings:
            mock_settings.return_value.tts_enabled = False
            result = speak("hello")
            assert result is False
            mock_popen.assert_not_called()

    @patch("backend.actuators.shell_actuator.subprocess.Popen")
    def test_speak_enabled(self, mock_popen):
        """TTS calls macOS say command when enabled."""
        from backend.actuators.shell_actuator import speak

        with patch("backend.actuators.shell_actuator.get_settings") as mock_settings:
            mock_settings.return_value.tts_enabled = True
            mock_settings.return_value.tts_voice = "Samantha"
            result = speak("hello world")
            assert result is True
            mock_popen.assert_called_once()

    @patch("backend.actuators.shell_actuator.subprocess.run")
    def test_open_url(self, mock_run):
        """open_url calls 'open' command."""
        from backend.actuators.shell_actuator import open_url

        mock_run.return_value = MagicMock(returncode=0)
        result = open_url("https://google.com")
        assert result is True

    @patch("backend.actuators.shell_actuator.subprocess.run")
    def test_get_clipboard(self, mock_run):
        """get_clipboard reads from pbpaste."""
        from backend.actuators.shell_actuator import get_clipboard

        mock_run.return_value = MagicMock(stdout="clipboard content", returncode=0)
        result = get_clipboard()
        assert result == "clipboard content"

    @patch("backend.actuators.shell_actuator.subprocess.run")
    def test_set_clipboard(self, mock_run):
        """set_clipboard writes to pbcopy."""
        from backend.actuators.shell_actuator import set_clipboard

        mock_run.return_value = MagicMock(returncode=0)
        result = set_clipboard("test")
        assert result is True

    @patch("backend.actuators.shell_actuator.subprocess.run")
    def test_activate_app(self, mock_run):
        """activate_app calls osascript."""
        from backend.actuators.shell_actuator import activate_app

        mock_run.return_value = MagicMock(returncode=0)
        result = activate_app("Safari")
        assert result is True
