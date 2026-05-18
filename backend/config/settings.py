"""
Settings loaded from .env via pydantic-settings.

Single source of configuration. Every tuneable value lives in .env
and is validated here. No component should read os.environ directly.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """Validated application settings from .env."""

    model_config = SettingsConfigDict(
        env_file=str(_PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── LLM (Optional — deferred) ────────────────────────────────
    ollama_base_url: str | None = None
    ollama_model: str | None = None
    ollama_vision_model: str | None = None
    ollama_embedding_model: str | None = None

    # ── RAG / ChromaDB (Optional — deferred) ─────────────────────
    chroma_persist_dir: str | None = None
    chroma_collection_plans: str | None = None
    chroma_collection_ui: str | None = None
    chroma_collection_sessions: str | None = None

    # ── Cache (Optional — deferred) ──────────────────────────────
    diskcache_dir: str | None = None
    cache_llm_ttl_seconds: int | None = None
    cache_screen_ttl_seconds: int | None = None

    # ── Session / SQLite (Optional — deferred) ───────────────────
    sqlite_db_path: str = "./data/sessions.db"

    # ── Speech ───────────────────────────────────────────────────
    speech_language: str = "en-US"
    speech_energy_threshold: int = 300
    speech_pause_threshold: float = 0.8

    # ── TTS ───────────────────────────────────────────────────────
    tts_enabled: bool = True
    tts_voice: str = "Samantha"

    # ── Logging ──────────────────────────────────────────────────
    log_dir: str = "./logs"
    log_level: str = "INFO"

    # ── Workflow ─────────────────────────────────────────────────
    max_plan_steps: int = 15
    max_retry_per_step: int = 3

    # ── Derived helpers ──────────────────────────────────────────

    @property
    def project_root(self) -> Path:
        """Absolute path to the project root directory."""
        return _PROJECT_ROOT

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
    """Return the singleton Settings instance (cached)."""
    return Settings()
