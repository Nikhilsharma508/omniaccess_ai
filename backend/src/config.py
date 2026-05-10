"""
Application-wide configuration using pydantic-settings.

Loads settings from environment variables and .env file.
All configuration constants live here — never hardcode secrets or paths in modules.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field
import os


class Settings(BaseSettings):
    """
    Central settings object for the entire application.
    Values can be overridden via environment variables or a .env file.
    """

    # ─── LLM / Ollama Settings ────────────────────────────────────────
    # Base URL where the Ollama server is running
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        description="Base URL of the Ollama API server",
    )
    # Chat model used by the LangGraph agent for tool-calling and responses
    ollama_model: str = Field(
        default="gemma4:31b-cloud",
        description="Ollama model name for the chat LLM (supports tool calling)",
    )
    # Embedding model used for vector store operations (ChromaDB)
    ollama_embedding_model: str = Field(
        default="qwen3-embedding:0.6b",
        description="Ollama embedding model for ChromaDB vector storage",
    )

    # ─── Redis Settings (Session Memory) ──────────────────────────────
    # Redis URL for LangGraph checkpointer (session-scoped conversation memory)
    redis_url: str = Field(
        default="redis://localhost:6379",
        description="Redis connection URL for session memory",
    )

    # ─── Database & Memory Settings ───────────────────────────────────
    # Directory where SQLite persists session memory
    sqlite_db_path: str = Field(
        default=os.path.join(os.getcwd(), "backend", "database", "sessions.sqlite"),
        description="Path to the SQLite database for session memory",
    )
    
    # ─── Logging Settings ─────────────────────────────────────────────
    # Directory where application logs are stored
    log_file_path: str = Field(
        default=os.path.join(os.getcwd(), "backend", "logs", "app.log"),
        description="Path to the application log file",
    )

    # ─── ChromaDB Settings (Permanent Memory) ─────────────────────────
    # Directory where ChromaDB persists its vector data on disk
    chroma_persist_dir: str = Field(
        default=os.path.join(os.getcwd(), "backend", "database", "chroma"),
        description="Path to the ChromaDB persistent storage directory",
    )

    # ─── MediaPipe Model Paths ────────────────────────────────────────
    # Paths to the pre-downloaded MediaPipe task files (used by vision sensor)
    face_landmarker_path: str = Field(
        default=os.path.join(os.getcwd(), "face_landmarker.task"),
        description="Path to the MediaPipe face landmarker task file",
    )
    hand_landmarker_path: str = Field(
        default=os.path.join(os.getcwd(), "hand_landmarker.task"),
        description="Path to the MediaPipe hand landmarker task file",
    )
    gesture_recognizer_path: str = Field(
        default=os.path.join(os.getcwd(), "gesture_recognizer.task"),
        description="Path to the MediaPipe gesture recognizer task file",
    )

    # ─── Actuator Safety Defaults ─────────────────────────────────────
    # PyAutoGUI fail-safe: moving mouse to screen corner aborts execution
    pyautogui_failsafe: bool = Field(
        default=True,
        description="Enable PyAutoGUI fail-safe (mouse to corner stops execution)",
    )
    # Automatic pause between PyAutoGUI calls (prevents runaway clicks)
    pyautogui_pause: float = Field(
        default=0.1,
        description="Automatic pause (seconds) after each PyAutoGUI call",
    )

    # ─── FastAPI Server Settings ──────────────────────────────────────
    host: str = Field(default="0.0.0.0", description="Host address for FastAPI server")
    port: int = Field(default=8000, description="Port for FastAPI server")

    # ─── CORS Settings ────────────────────────────────────────────────
    # Origins allowed to make cross-origin requests (Vite dev server)
    cors_origins: list[str] = Field(
        default=["http://localhost:5173"],
        description="Allowed CORS origins for the frontend",
    )

    # ─── Pydantic Settings Config ─────────────────────────────────────
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
    )


# ─── Singleton instance used across the application ──────────────────
settings = Settings()
