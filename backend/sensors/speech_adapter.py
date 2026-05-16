"""
Speech input adapter — all speech-to-text logic lives exclusively here.

Swapping to a different STT engine (Vosk, Whisper, Deepgram) means editing
only this file. The rest of the system interacts with speech input solely
through ``listen_for_command()``.

Uses the ``speech_recognition`` library with the Google Web Speech API
backend by default.  Microphone sensitivity is configured via ``.env``.
"""

from __future__ import annotations

import logging

import speech_recognition as sr  # type: ignore[import-untyped]

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)


# ── Typed exceptions ──────────────────────────────────────────────────

class SpeechNetworkError(Exception):
    """Raised when the STT backend cannot be reached (network issue)."""


class SpeechUnrecognisedError(Exception):
    """Raised when the audio is unintelligible or empty."""


# ── Public API ────────────────────────────────────────────────────────

def listen_for_command() -> str:
    """Block until a complete spoken command is captured from the microphone.

    Returns:
        The recognised transcript as a plain string.

    Raises:
        SpeechNetworkError: On network/API failure.
        SpeechUnrecognisedError: On unintelligible or silent audio.
    """
    settings = get_settings()
    recogniser = sr.Recognizer()

    # Apply sensitivity settings from .env
    recogniser.energy_threshold = settings.speech_energy_threshold
    recogniser.pause_threshold = settings.speech_pause_threshold

    logger.debug(
        "Listening — energy_threshold=%s, pause_threshold=%s, language=%s",
        recogniser.energy_threshold,
        recogniser.pause_threshold,
        settings.speech_language,
    )

    try:
        with sr.Microphone() as source:
            logger.info("🎤 Listening for voice command…")
            # Brief ambient noise adjustment
            recogniser.adjust_for_ambient_noise(source, duration=0.5)
            audio = recogniser.listen(source)
    except OSError as exc:
        logger.error("Microphone access failed: %s", exc, exc_info=True)
        raise SpeechNetworkError(
            f"Could not access the microphone: {exc}"
        ) from exc

    try:
        transcript = recogniser.recognize_google(
            audio,
            language=settings.speech_language,
        )
        logger.info("📝 Transcribed: %s", transcript)
        return str(transcript)

    except sr.UnknownValueError as exc:
        logger.warning("Could not understand audio")
        raise SpeechUnrecognisedError(
            "Speech was unintelligible — please try again."
        ) from exc

    except sr.RequestError as exc:
        logger.error("Google STT request failed: %s", exc, exc_info=True)
        raise SpeechNetworkError(
            f"Speech recognition service unavailable: {exc}"
        ) from exc
