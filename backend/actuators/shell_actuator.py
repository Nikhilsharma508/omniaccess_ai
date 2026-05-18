"""
Shell actuator — launches/activates apps, runs TTS, shell commands, clipboard.

Capabilities:
  - Launch and activate applications (focus-aware via AppleScript).
  - Text-to-speech (non-blocking).
  - Generic shell commands with timeout.
  - Open URLs in default browser.
  - Read/write system clipboard.
"""

from __future__ import annotations

import logging
import subprocess
from typing import Any

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT: int = 30


def launch_app(app_name: str) -> bool:
    """Launch a macOS application by name and force it to foreground.

    Uses ``open -a`` followed by AppleScript activate to guarantee
    the app steals keyboard focus.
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

        # Force foreground focus via AppleScript
        activate_app(app_name)
        logger.info("Launched and activated '%s'", app_name)
        return True

    except subprocess.TimeoutExpired:
        logger.error("Timed out launching '%s'", app_name)
        raise RuntimeError(f"Timed out trying to launch '{app_name}'")
    except FileNotFoundError:
        logger.error("'open' command not found — not running on macOS?")
        raise RuntimeError("macOS 'open' command not available")


def activate_app(app_name: str) -> bool:
    """Force an application to the foreground via AppleScript.

    Does not launch the app — only brings it forward if already running.
    """
    logger.debug("Activating application: %s", app_name)
    try:
        subprocess.run(
            [
                "osascript", "-e",
                f'tell application "{app_name}" to activate',
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return True
    except Exception as exc:
        logger.warning("Failed to activate '%s': %s", app_name, exc)
        return False


def speak(text: str, voice: str | None = None) -> bool:
    """Speak text aloud using macOS ``say`` command (non-blocking).

    Fires and forgets — does not wait for speech to finish.
    """
    settings = get_settings()

    if not settings.tts_enabled:
        logger.debug("TTS disabled — skipping: '%s'", text[:80])
        return False

    voice = voice or settings.tts_voice
    logger.debug("Speaking (voice=%s): '%s'", voice, text[:80])

    try:
        subprocess.Popen(
            ["say", "-v", voice, text],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except FileNotFoundError:
        logger.error("macOS 'say' command not found")
        return False
    except Exception as exc:
        logger.error("TTS failed: %s", exc, exc_info=True)
        return False


def open_url(url: str) -> bool:
    """Open a URL in the default browser."""
    logger.info("Opening URL: %s", url[:100])
    try:
        subprocess.run(["open", url], capture_output=True, text=True, timeout=10)
        return True
    except Exception as exc:
        logger.error("Failed to open URL: %s", exc)
        return False


def get_clipboard() -> str:
    """Read the current system clipboard contents."""
    try:
        result = subprocess.run(
            ["pbpaste"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.stdout
    except Exception as exc:
        logger.error("Failed to read clipboard: %s", exc)
        return ""


def set_clipboard(text: str) -> bool:
    """Write text to the system clipboard."""
    try:
        proc = subprocess.run(
            ["pbcopy"],
            input=text,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return proc.returncode == 0
    except Exception as exc:
        logger.error("Failed to write clipboard: %s", exc)
        return False


def run_shell(
    command: str | list[str],
    timeout: int = _DEFAULT_TIMEOUT,
    **kwargs: Any,
) -> subprocess.CompletedProcess[str]:
    """Execute a shell command with timeout and stderr capture."""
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
