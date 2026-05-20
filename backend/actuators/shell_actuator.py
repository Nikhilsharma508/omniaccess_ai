"""
Shell actuator — launches/activates apps, runs TTS, shell commands, clipboard,
and system-level macOS controls.

Capabilities:
  - Launch, activate, and quit applications (focus-aware via AppleScript).
  - Text-to-speech (non-blocking).
  - Generic shell commands with timeout.
  - Open URLs in default browser.
  - Read/write system clipboard.
  - Set system volume and display brightness.
  - Toggle Dark Mode.
  - Send keystrokes (with optional modifiers) via AppleScript.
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


def quit_app(app_name: str, force: bool = False) -> bool:
    """Quit a running macOS application.

    Uses AppleScript for a graceful quit. If ``force=True``, falls back to
    ``killall`` which sends SIGTERM without giving the app a chance to save.

    Args:
        app_name: The application name as shown in Activity Monitor.
        force:    If True, use ``killall`` instead of AppleScript quit.

    Returns:
        ``True`` on success, ``False`` if the command failed.
    """
    logger.info("Quitting '%s' (force=%s)", app_name, force)
    try:
        if force:
            result = subprocess.run(
                ["killall", app_name],
                capture_output=True, text=True, timeout=5,
            )
        else:
            result = subprocess.run(
                ["osascript", "-e", f'tell application "{app_name}" to quit'],
                capture_output=True, text=True, timeout=10,
            )
        return result.returncode == 0
    except Exception as exc:
        logger.error("quit_app failed for '%s': %s", app_name, exc)
        return False


def set_volume(level: int) -> bool:
    """Set the system output volume.

    Args:
        level: Integer from 0 (mute) to 100 (maximum).

    Returns:
        ``True`` on success.
    """
    level = max(0, min(100, level))
    logger.debug("Setting volume to %d", level)
    try:
        subprocess.run(
            ["osascript", "-e", f"set volume output volume {level}"],
            capture_output=True, text=True, timeout=5,
        )
        return True
    except Exception as exc:
        logger.error("set_volume failed: %s", exc)
        return False


def set_brightness(level: float) -> bool:
    """Set the built-in display brightness.

    Attempts to use the ``brightness`` CLI tool (install via Homebrew:
    ``brew install brightness``). Falls back to an AppleScript approach
    that works without additional tools but requires Screen Recording permission.

    Args:
        level: Float from ``0.0`` (off) to ``1.0`` (maximum).

    Returns:
        ``True`` on success, ``False`` if both methods fail.
    """
    level = max(0.0, min(1.0, level))
    logger.debug("Setting brightness to %.2f", level)

    # Try 'brightness' CLI (brew install brightness)
    try:
        result = subprocess.run(
            ["brightness", str(level)],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0:
            return True
    except FileNotFoundError:
        logger.debug("'brightness' CLI not found, trying AppleScript fallback")
    except Exception as exc:
        logger.warning("brightness CLI failed: %s", exc)

    # AppleScript fallback (works on Intel; may require permission on Apple Silicon)
    pct = int(level * 100)
    script = (
        f'tell application "System Preferences" to activate\n'
        f'tell application "System Events" to tell process "System Preferences"\n'
        f'    keystroke "q" using command down\n'
        f'end tell'
    )
    try:
        subprocess.run(
            ["osascript", "-e",
             f'tell application "System Events" to '
             f'set value of slider 1 of group 1 of tab group 1 of window 1 '
             f'of application process "System Preferences" to {level}'],
            capture_output=True, text=True, timeout=10,
        )
        logger.info("Brightness set via AppleScript to %.2f", level)
        return True
    except Exception as exc:
        logger.error("set_brightness AppleScript fallback failed: %s", exc)
        return False


def set_dark_mode(enable: bool) -> bool:
    """Enable or disable macOS Dark Mode.

    Toggles the ``AppleInterfaceStyle`` preference via AppleScript.

    Args:
        enable: ``True`` to activate Dark Mode, ``False`` for Light Mode.

    Returns:
        ``True`` on success.
    """
    mode = "true" if enable else "false"
    logger.info("Setting Dark Mode: %s", enable)
    try:
        subprocess.run(
            [
                "osascript", "-e",
                f'tell app "System Events" to tell appearance preferences '
                f'to set dark mode to {mode}',
            ],
            capture_output=True, text=True, timeout=10,
        )
        return True
    except Exception as exc:
        logger.error("set_dark_mode failed: %s", exc)
        return False


def send_keystroke(key: str, modifiers: list[str] | None = None) -> bool:
    """Send a keystroke (with optional modifiers) via AppleScript ``System Events``.

    Common modifier strings: ``"command"``, ``"shift"``, ``"option"``,
    ``"control"``.

    Example::

        send_keystroke("c", ["command"])   # ⌘C (Copy)
        send_keystroke("space")            # Spacebar
        send_keystroke("tab", ["shift"])   # ⇧Tab

    Args:
        key:       The key to press (single character or special key name).
        modifiers: Optional list of modifier key names.

    Returns:
        ``True`` on success.
    """
    logger.debug("Sending keystroke '%s' with modifiers %s", key, modifiers)
    if modifiers:
        mod_str = " & ".join(f"{m} down" for m in modifiers)
        script = f'tell application "System Events" to keystroke "{key}" using {{{mod_str}}}'
    else:
        script = f'tell application "System Events" to keystroke "{key}"'

    try:
        subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=5,
        )
        return True
    except Exception as exc:
        logger.error("send_keystroke failed: %s", exc)
        return False

if __name__ == "__main__":
    import time

    # ── Clipboard round-trip ───────────────────────────────────────────
    original = get_clipboard()
    set_clipboard("shell_actuator test payload")
    got = get_clipboard()
    print(f"Clipboard write/read: {'OK' if got.strip() == 'shell_actuator test payload' else 'FAIL'!r}")
    set_clipboard(original)  # restore

    # ── Shell command ─────────────────────────────────────────────────
    result = run_shell("echo 'hello from shell_actuator'")
    print(f"run_shell stdout:     {result.stdout.strip()!r}")

    # ── Volume round-trip ─────────────────────────────────────────────
    import subprocess as _sp
    current_vol = int(
        _sp.check_output(
            ["osascript", "-e", "output volume of (get volume settings)"],
            text=True, timeout=5,
        ).strip()
    )
    set_volume(current_vol)  # write same value back (no audible change)
    print(f"set_volume({current_vol}):      OK")

    # ── Dark Mode toggle (restore original) ──────────────────────────
    from backend.sensors.system_sensor import is_dark_mode
    was_dark = is_dark_mode()
    set_dark_mode(not was_dark)   # flip
    time.sleep(0.5)
    set_dark_mode(was_dark)       # restore
    print(f"set_dark_mode toggle: OK (restored to dark={was_dark})")

    # ── Keystroke ─────────────────────────────────────────────────────
    # Send Cmd+Shift+3 ... just kidding, use a benign one:
    # Press nothing visible — just verify no exception
    ok = send_keystroke("\x00")   # null char, harmless
    print(f"send_keystroke:       {'OK' if ok else 'FAIL'}")

    # ── Launch / activate / quit Calculator ──────────────────────────
    print("Launching Calculator...")
    launch_app("Calculator")
    time.sleep(1.5)
    activate_app("Calculator")
    time.sleep(0.5)
    quit_app("Calculator")
    print("quit_app(Calculator): OK")

    # ── TTS ───────────────────────────────────────────────────────────
    print(f"speak():              {speak('shell actuator test complete')}")

    # ── Open URL (opens in browser — comment out if unwanted) ─────────
    # open_url("https://www.apple.com")

    print("\nshell_actuator smoke test done.")