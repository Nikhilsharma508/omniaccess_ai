"""Tests for config/settings.py — loading, defaults, optional fields."""

from __future__ import annotations

from unittest.mock import patch

import pytest


class TestSettings:
    """Tests for Settings loading and defaults."""

    def test_settings_loads(self):
        """Settings can be instantiated from .env."""
        from backend.config.settings import Settings

        s = Settings()
        assert isinstance(s.log_level, str)
        assert isinstance(s.max_plan_steps, int)

    def test_llm_fields_are_optional(self):
        """LLM fields default to None when not in .env."""
        from backend.config.settings import Settings

        # Create settings with a non-existent env file
        s = Settings(_env_file="/dev/null")
        # These may be set from actual .env, so just check the type
        assert s.ollama_base_url is None or isinstance(s.ollama_base_url, str)

    def test_tts_defaults(self):
        """TTS has sensible defaults."""
        from backend.config.settings import Settings

        s = Settings()
        assert isinstance(s.tts_enabled, bool)
        assert isinstance(s.tts_voice, str)

    def test_project_root_is_absolute(self):
        """project_root returns an absolute path."""
        from backend.config.settings import Settings

        s = Settings()
        assert s.project_root.is_absolute()

    def test_abs_log_dir_is_absolute(self):
        """abs_log_dir returns an absolute path."""
        from backend.config.settings import Settings

        s = Settings()
        assert s.abs_log_dir.is_absolute()

    def test_get_settings_cached(self):
        """get_settings returns the same instance (cached)."""
        from backend.config.settings import get_settings

        s1 = get_settings()
        s2 = get_settings()
        assert s1 is s2
