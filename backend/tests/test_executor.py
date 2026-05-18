"""Tests for the task executor — tool registry, single execution, multi-step."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest


class TestToolRegistry:
    """Verify the tool registry is complete and correct."""

    def test_registry_has_all_tools(self):
        """All 22 tools are registered."""
        from backend.executor import get_tool_registry

        registry = get_tool_registry()
        expected = {
            "launch_app", "activate_app", "open_url",
            "click_element", "right_click", "double_click", "click_at",
            "type_text", "key_press", "hotkey",
            "scroll", "drag", "move_mouse",
            "capture_screen", "capture_screenshot", "find_element",
            "wait_for_element", "get_frontmost_app", "get_screen_size",
            "get_clipboard", "set_clipboard",
            "delay", "run_shell", "speak",
        }
        assert expected == set(registry.keys()), f"Missing: {expected - set(registry.keys())}"

    def test_get_tool_names_sorted(self):
        """get_tool_names returns a sorted list."""
        from backend.executor import get_tool_names

        names = get_tool_names()
        assert names == sorted(names)
        assert len(names) >= 22


class TestExecuteSingle:
    """Test execute_single for various scenarios."""

    def test_unknown_tool_returns_failure(self):
        """Calling a nonexistent tool returns a failure dict."""
        from backend.executor import execute_single

        result = execute_single("nonexistent_tool_xyz", {})
        assert result["success"] is False
        assert "Unknown tool" in result["message"]

    @patch("backend.actuators.shell_actuator.subprocess.run")
    @patch("backend.actuators.shell_actuator.subprocess.Popen")
    def test_speak_tool(self, mock_popen, mock_run):
        """speak tool calls TTS."""
        from backend.executor import execute_single

        with patch("backend.actuators.shell_actuator.get_settings") as mock_settings:
            mock_settings.return_value.tts_enabled = True
            mock_settings.return_value.tts_voice = "Samantha"
            result = execute_single("speak", {"text": "hello"})
            assert result["success"] is True

    def test_delay_tool(self):
        """delay tool waits the specified time."""
        import time

        from backend.executor import execute_single

        start = time.time()
        result = execute_single("delay", {"seconds": 0.1})
        elapsed = time.time() - start
        assert result["success"] is True
        assert elapsed >= 0.1

    @patch("backend.actuators.shell_actuator.subprocess.run")
    def test_get_clipboard_tool(self, mock_run):
        """get_clipboard tool calls pbpaste."""
        from backend.executor import execute_single

        mock_run.return_value = MagicMock(stdout="test clipboard", returncode=0)
        result = execute_single("get_clipboard", {})
        assert result["success"] is True

    @patch("backend.actuators.shell_actuator.subprocess.run")
    def test_set_clipboard_tool(self, mock_run):
        """set_clipboard tool calls pbcopy."""
        from backend.executor import execute_single

        mock_run.return_value = MagicMock(returncode=0)
        result = execute_single("set_clipboard", {"text": "hello"})
        assert result["success"] is True


class TestExecuteSteps:
    """Test multi-step execution."""

    def test_empty_steps_returns_empty(self):
        """Empty step list returns empty results."""
        from backend.executor import execute_steps

        results = execute_steps([])
        assert results == []

    def test_stops_on_failure_by_default(self):
        """Execution stops on the first failure when stop_on_failure=True."""
        from backend.executor import execute_steps

        steps = [
            {"tool": "nonexistent_1", "args": {}},
            {"tool": "delay", "args": {"seconds": 0}},
        ]
        results = execute_steps(steps, stop_on_failure=True)
        # Should stop after the first failure
        assert len(results) == 1
        assert results[0]["success"] is False

    def test_continues_on_failure_when_disabled(self):
        """Execution continues past failures when stop_on_failure=False."""
        from backend.executor import execute_steps

        steps = [
            {"tool": "nonexistent_1", "args": {}},
            {"tool": "delay", "args": {"seconds": 0}},
        ]
        results = execute_steps(steps, stop_on_failure=False)
        assert len(results) == 2
        assert results[0]["success"] is False
        assert results[1]["success"] is True

    def test_step_numbers_are_sequential(self):
        """Each result has a correct step number."""
        from backend.executor import execute_steps

        steps = [
            {"tool": "delay", "args": {"seconds": 0}},
            {"tool": "delay", "args": {"seconds": 0}},
        ]
        results = execute_steps(steps)
        assert results[0]["step"] == 1
        assert results[1]["step"] == 2
