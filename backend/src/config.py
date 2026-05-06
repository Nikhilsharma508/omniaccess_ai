from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field
import os

class Settings(BaseSettings):
    """
    Application settings, loaded from environment variables and .env file.
    Provides type-safe configuration across the project.
    """
    # LLM Settings
    llm_provider: str = Field(default="ollama", description="Provider for the LLM (e.g., ollama, nebius)")
    nebius_api_key: str | None = Field(default=None, description="API Key for Nebius (if used)")
    
    # Model Paths
    face_landmarker_path: str = Field(
        default=os.path.join(os.getcwd(), "face_landmarker.task"),
        description="Path to the MediaPipe face landmarker task file"
    )
    hand_landmarker_path: str = Field(
        default=os.path.join(os.getcwd(), "hand_landmarker.task"),
        description="Path to the MediaPipe hand landmarker task file"
    )
    gesture_recognizer_path: str = Field(
        default=os.path.join(os.getcwd(), "gesture_recognizer.task"),
        description="Path to the MediaPipe gesture recognizer task file"
    )

    # Actuator Safety Defaults
    pyautogui_failsafe: bool = Field(default=True, description="Enable PyAutoGUI fail-safe (moving mouse to corner stops execution)")
    pyautogui_pause: float = Field(default=0.1, description="Automatic pause (seconds) after each PyAutoGUI call")

    # FastAPI settings
    host: str = Field(default="0.0.0.0", description="Host address for FastAPI server")
    port: int = Field(default=8000, description="Port for FastAPI server")

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", )

settings = Settings()
