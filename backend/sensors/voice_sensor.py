"""
Voice sensor — captures microphone audio and transcribes it to text.

⚠️  PLACEHOLDER MODULE — functions are not yet implemented.

Planned capabilities:
  - listen_for_command:  Record audio from the microphone until silence or timeout.
  - transcribe_audio:    Convert an audio file to text using a local or cloud STT model.
  - is_microphone_available: Check whether a microphone is accessible.

Dependencies (to install when implementing):
  - ``SpeechRecognition`` (``pip install SpeechRecognition``) + ``pyaudio`` for
    live microphone capture, or
  - ``openai-whisper`` (``pip install openai-whisper``) for offline transcription.
"""

from __future__ import annotations

import logging
import subprocess

logger = logging.getLogger(__name__)


def listen_for_command(timeout: float = 5.0) -> str:
    """Listen for a spoken command from the microphone.

    Blocks until speech is detected and a pause indicates the end of the
    utterance, or until ``timeout`` seconds elapse.

    Args:
        timeout: Maximum seconds to wait for speech before giving up.

    Returns:
        Transcribed text of the spoken command, or an empty string on failure.

    Raises:
        NotImplementedError: Always — this function is not yet implemented.
    """
    raise NotImplementedError("voice_sensor.listen_for_command is not yet implemented")


def transcribe_audio(audio_path: str) -> str:
    """Transcribe an audio file to text.

    Args:
        audio_path: Path to a WAV, MP3, or M4A audio file.

    Returns:
        Transcribed text string.

    Raises:
        NotImplementedError: Always — this function is not yet implemented.
    """
    raise NotImplementedError("voice_sensor.transcribe_audio is not yet implemented")


def is_microphone_available() -> bool:
    """Check whether at least one microphone input device is accessible.

    Uses ``system_profiler SPAudioDataType`` to detect audio input devices
    without requiring any third-party library.

    Returns:
        ``True`` if a microphone or audio input device is detected.
    """
    try:
        out = subprocess.check_output(
            ["system_profiler", "SPAudioDataType"],
            text=True, timeout=10,
        )
        return "input" in out.lower()
    except Exception as exc:
        logger.warning("is_microphone_available check failed: %s", exc)
        return False


if __name__ == "__main__":
    print("voice_sensor — PLACEHOLDER")

    print(f"  is_microphone_available(): {is_microphone_available()}")

    for fn, kwargs in [
        (listen_for_command, {"timeout": 3.0}),
        (transcribe_audio,   {"audio_path": "example.wav"}),
    ]:
        try:
            fn(**kwargs)
        except NotImplementedError as e:
            print(f"  {fn.__name__}: {e}")

    print("voice_sensor placeholder check done.")
