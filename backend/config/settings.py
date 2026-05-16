"""
Application settings loaded from ``.env`` via pydantic-settings.

This is the single source of configuration for the entire backend.
Every tuneable value lives in ``.env`` and is validated here with
type annotations and sensible defaults. No component should ever
read ``os.environ`` directly — import ``get_settings()`` instead.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


# Resolve project root (two levels up from this file: config/ → backend/ → project)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """Validated application settings sourced from ``.env``.

    Fields are grouped by concern and mirror the ``.env`` sections.
    """

    model_config = SettingsConfigDict(
        env_file=str(_PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── LLM ──────────────────────────────────────────────────────────
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "gemma3:27b"
    ollama_vision_model: str = "gemma3:27b"
    ollama_embedding_model: str = "nomic-embed-text"

    # ── RAG / ChromaDB ───────────────────────────────────────────────
    chroma_persist_dir: str = "./data/chromadb"
    chroma_collection_plans: str = "action_plans"
    chroma_collection_ui: str = "ui_elements"
    chroma_collection_sessions: str = "session_summaries"

    # ── Session / Cache ──────────────────────────────────────────────
    sqlite_db_path: str = "./data/sessions.db"
    diskcache_dir: str = "./data/cache"
    cache_llm_ttl_seconds: int = 3600
    cache_screen_ttl_seconds: int = 5

    # ── Speech ───────────────────────────────────────────────────────
    speech_language: str = "en-US"
    speech_energy_threshold: int = 300
    speech_pause_threshold: float = 0.8

    # ── TTS ───────────────────────────────────────────────────────────
    tts_enabled: bool = True
    tts_voice: str = "Samantha"

    # ── API ──────────────────────────────────────────────────────────
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # ── Logging ──────────────────────────────────────────────────────
    log_dir: str = "./logs"
    log_level: str = "INFO"

    # ── Workflow ─────────────────────────────────────────────────────
    max_plan_steps: int = 15
    max_retry_per_step: int = 3
    ax_fallback_to_vision: bool = True

    # ── Derived helpers (not from .env) ──────────────────────────────

    @property
    def project_root(self) -> Path:
        """Absolute path to the project root directory."""
        return _PROJECT_ROOT

    @property
    def prompts_dir(self) -> Path:
        """Absolute path to the Jinja2 prompts directory."""
        return Path(__file__).resolve().parent / "prompts"

    @property
    def abs_sqlite_path(self) -> Path:
        """Absolute path to the SQLite database file."""
        return self._resolve(self.sqlite_db_path)

    @property
    def abs_chroma_dir(self) -> Path:
        """Absolute path to the ChromaDB persistence directory."""
        return self._resolve(self.chroma_persist_dir)

    @property
    def abs_cache_dir(self) -> Path:
        """Absolute path to the diskcache directory."""
        return self._resolve(self.diskcache_dir)

    @property
    def abs_log_dir(self) -> Path:
        """Absolute path to the log output directory."""
        return self._resolve(self.log_dir)

    def _resolve(self, relative: str) -> Path:
        """Resolve a potentially-relative path against the project root."""
        p = Path(relative)
        if p.is_absolute():
            return p
        return _PROJECT_ROOT / p


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the singleton ``Settings`` instance.

    Cached so ``.env`` is read exactly once per process lifetime.
    Call ``get_settings.cache_clear()`` in tests to reload.
    """
    return Settings()
