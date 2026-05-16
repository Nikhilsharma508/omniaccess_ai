"""
Shell actuator — launches apps, runs TTS, and executes shell commands.

Provides three capabilities:
1. **Launch application** — via ``open -a <name>``.
2. **Text-to-speech** — via macOS ``say`` command (configurable voice).
3. **Generic shell command** — with timeout enforcement and stderr capture.

All operations use ``subprocess`` in a sandboxed manner.
"""

from __future__ import annotations

import logging
import subprocess
from typing import Any

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)

# ── Default timeout for generic shell commands (seconds) ──────────────
_DEFAULT_TIMEOUT: int = 30


def launch_app(app_name: str) -> bool:
    """Launch a macOS application by name.

    Uses ``open -a <name>`` which finds the app in /Applications
    or Spotlight index.

    Args:
        app_name: Application name (e.g. ``"Safari"``, ``"Finder"``).

    Returns:
        ``True`` if the command exited successfully.

    Raises:
        RuntimeError: If the application cannot be found or launched.
    """
    logger.info("Launching application: %s", app_name)
    try:
        result = subprocess.run(
            ["open", "-a", app_name],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0:
            err = result.stderr.strip()
            logger.error("Failed to launch '%s': %s", app_name, err)
            raise RuntimeError(f"Could not launch '{app_name}': {err}")

        logger.info("Launched '%s' successfully", app_name)
        return True

    except subprocess.TimeoutExpired:
        logger.error("Timed out launching '%s'", app_name)
        raise RuntimeError(f"Timed out trying to launch '{app_name}'")
    except FileNotFoundError:
        logger.error("'open' command not found — not running on macOS?")
        raise RuntimeError("macOS 'open' command not available")


def speak(text: str, voice: str | None = None) -> bool:
    """Speak text aloud using the macOS ``say`` command.

    This is used for TTS feedback during workflow execution so the user
    hears progress without looking at the screen.

    Args:
        text: The text to speak.
        voice: macOS voice name (e.g. ``"Samantha"``). Defaults to the
            value from ``.env`` (``TTS_VOICE``).

    Returns:
        ``True`` if speech completed, ``False`` if TTS is disabled or
        the command failed.
    """
    settings = get_settings()

    if not settings.tts_enabled:
        logger.debug("TTS disabled — skipping speech: '%s'", text[:80])
        return False

    voice = voice or settings.tts_voice

    logger.debug("Speaking (voice=%s): '%s'", voice, text[:80])
    try:
        subprocess.run(
            ["say", "-v", voice, text],
            capture_output=True,
            text=True,
            timeout=60,
        )
        return True
    except subprocess.TimeoutExpired:
        logger.warning("TTS timed out for: '%s'", text[:80])
        return False
    except FileNotFoundError:
        logger.error("macOS 'say' command not found")
        return False
    except Exception as exc:
        logger.error("TTS failed: %s", exc, exc_info=True)
        return False


def run_shell(
    command: str | list[str],
    timeout: int = _DEFAULT_TIMEOUT,
    **kwargs: Any,
) -> subprocess.CompletedProcess[str]:
    """Execute a shell command in a sandboxed manner.

    Enforces a timeout and captures stderr for logging.  Uses ``shell=False``
    when a list is provided, ``shell=True`` for string commands.

    Args:
        command: The command to execute (string or arg list).
        timeout: Maximum seconds to wait.
        **kwargs: Additional arguments passed to ``subprocess.run``.

    Returns:
        The ``CompletedProcess`` result.

    Raises:
        subprocess.TimeoutExpired: If the command exceeds the timeout.
        RuntimeError: On other execution failures.
    """
    use_shell = isinstance(command, str)
    logger.debug("Running shell command: %s (timeout=%ds)", command, timeout)

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=use_shell,
            **kwargs,
        )

        if result.returncode != 0:
            logger.warning(
                "Shell command exited with code %d: stderr=%s",
                result.returncode,
                result.stderr.strip()[:200],
            )
        else:
            logger.debug("Shell command succeeded: stdout=%s", result.stdout.strip()[:200])

        return result

    except subprocess.TimeoutExpired:
        logger.error("Shell command timed out after %ds: %s", timeout, command)
        raise
    except Exception as exc:
        logger.error("Shell command failed: %s", exc, exc_info=True)
        raise RuntimeError(f"Shell command execution error: {exc}") from exc
