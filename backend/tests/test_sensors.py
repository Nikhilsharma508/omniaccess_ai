"""
Tests for the sensor modules: speech adapter, screen sensor, and vision sensor.

Uses mocks for hardware-dependent APIs (microphone, AX tree, Quartz).
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from backend.models import ScreenSource, ScreenState, UIElement


# ── Speech Adapter Tests ─────────────────────────────────────────────

class TestSpeechAdapter:
    """Test suite for ``sensors/speech_adapter.py``."""

    @patch("backend.sensors.speech_adapter.sr.Microphone")
    @patch("backend.sensors.speech_adapter.sr.Recognizer")
    def test_listen_returns_transcript(self, mock_recognizer_cls, mock_mic_cls):
        """Successful speech recognition returns a transcript string."""
        from backend.sensors.speech_adapter import listen_for_command

        mock_recognizer = MagicMock()
        mock_recognizer_cls.return_value = mock_recognizer
        mock_recognizer.recognize_google.return_value = "open safari"

        mock_mic = MagicMock()
        mock_mic_cls.return_value.__enter__ = MagicMock(return_value=mock_mic)
        mock_mic_cls.return_value.__exit__ = MagicMock(return_value=False)

        result = listen_for_command()
        assert result == "open safari"

    @patch("backend.sensors.speech_adapter.sr.Microphone")
    @patch("backend.sensors.speech_adapter.sr.Recognizer")
    def test_listen_raises_on_unintelligible(self, mock_recognizer_cls, mock_mic_cls):
        """Unintelligible audio raises SpeechUnrecognisedError."""
        import speech_recognition as sr

        from backend.sensors.speech_adapter import (
            SpeechUnrecognisedError,
            listen_for_command,
        )

        mock_recognizer = MagicMock()
        mock_recognizer_cls.return_value = mock_recognizer
        mock_recognizer.recognize_google.side_effect = sr.UnknownValueError()

        mock_mic = MagicMock()
        mock_mic_cls.return_value.__enter__ = MagicMock(return_value=mock_mic)
        mock_mic_cls.return_value.__exit__ = MagicMock(return_value=False)

        with pytest.raises(SpeechUnrecognisedError):
            listen_for_command()

    @patch("backend.sensors.speech_adapter.sr.Microphone")
    @patch("backend.sensors.speech_adapter.sr.Recognizer")
    def test_listen_raises_on_network_error(self, mock_recognizer_cls, mock_mic_cls):
        """Network failure raises SpeechNetworkError."""
        import speech_recognition as sr

        from backend.sensors.speech_adapter import (
            SpeechNetworkError,
            listen_for_command,
        )

        mock_recognizer = MagicMock()
        mock_recognizer_cls.return_value = mock_recognizer
        mock_recognizer.recognize_google.side_effect = sr.RequestError("timeout")

        mock_mic = MagicMock()
        mock_mic_cls.return_value.__enter__ = MagicMock(return_value=mock_mic)
        mock_mic_cls.return_value.__exit__ = MagicMock(return_value=False)

        with pytest.raises(SpeechNetworkError):
            listen_for_command()


# ── Screen Sensor Tests ──────────────────────────────────────────────

class TestScreenSensor:
    """Test suite for ``sensors/screen_sensor.py``."""

    def test_screen_state_model_creation(self):
        """ScreenState can be created with UIElement list."""
        state = ScreenState(
            app_name="TestApp",
            window_title="Test Window",
            elements=[
                UIElement(label="OK", role="AXButton", x=100, y=200, width=80, height=30),
                UIElement(label="Cancel", role="AXButton", x=200, y=200, width=80, height=30),
            ],
            source=ScreenSource.AX,
        )
        assert state.app_name == "TestApp"
        assert len(state.elements) == 2
        assert state.source == ScreenSource.AX

    def test_ui_element_excludes_ax_ref_from_json(self):
        """ax_ref is excluded from JSON serialisation."""
        el = UIElement(label="Test", role="AXButton", ax_ref=object())
        data = el.model_dump(mode="json")
        assert "ax_ref" not in data

    def test_screen_state_json_round_trip(self):
        """ScreenState can be serialised to JSON and back."""
        state = ScreenState(
            app_name="Safari",
            window_title="Google",
            elements=[
                UIElement(label="Search", role="AXTextField"),
            ],
        )
        json_str = state.model_dump_json()
        restored = ScreenState.model_validate_json(json_str)
        assert restored.app_name == "Safari"
        assert len(restored.elements) == 1


# ── Vision Sensor Tests ──────────────────────────────────────────────

class TestVisionSensor:
    """Test suite for ``sensors/vision_sensor.py``."""

    def test_parse_vision_response_valid_json(self):
        """Valid JSON array of elements parses correctly."""
        from backend.sensors.vision_sensor import _parse_vision_response

        raw = '[{"label": "OK", "role": "button", "x": 100, "y": 200, "width": 80, "height": 30}]'
        elements = _parse_vision_response(raw)
        assert len(elements) == 1
        assert elements[0].label == "OK"
        assert elements[0].role == "button"

    def test_parse_vision_response_strips_markdown(self):
        """Markdown-fenced JSON is handled gracefully."""
        from backend.sensors.vision_sensor import _parse_vision_response

        raw = '```json\n[{"label": "Cancel", "role": "button", "x": 0, "y": 0, "width": 50, "height": 25}]\n```'
        elements = _parse_vision_response(raw)
        assert len(elements) == 1
        assert elements[0].label == "Cancel"

    def test_parse_vision_response_invalid_json(self):
        """Invalid JSON returns an empty list."""
        from backend.sensors.vision_sensor import _parse_vision_response

        elements = _parse_vision_response("not json at all")
        assert elements == []
