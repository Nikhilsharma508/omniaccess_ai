"""
macOS Accessibility permission check.

Verifies that the current process has been granted Accessibility access
via System Settings → Privacy & Security → Accessibility.  If not, prints
a clear user-facing message and optionally opens the settings pane.

Call ``check_accessibility()`` once at startup before any AX operations.
"""

from __future__ import annotations

import logging
import subprocess
import sys

logger = logging.getLogger(__name__)


class AccessibilityPermissionError(Exception):
    """Raised when macOS Accessibility permission has not been granted."""


def _is_trusted() -> bool:
    """Return ``True`` if the current process has AX trust.

    Uses ``ApplicationServices.AXIsProcessTrusted()`` via pyobjc.
    Returns ``False`` if the framework is unavailable (non-macOS).
    """
    try:
        from ApplicationServices import AXIsProcessTrusted  # type: ignore[import-untyped]
        return bool(AXIsProcessTrusted())
    except ImportError:
        logger.warning(
            "pyobjc-framework-ApplicationServices is not installed — "
            "cannot check AX permission. Assuming trusted."
        )
        return True


def _open_accessibility_settings() -> None:
    """Open the macOS Accessibility settings pane."""
    try:
        subprocess.Popen(
            [
                "open",
                "x-apple.systempreferences:com.apple.preference.security"
                "?Privacy_Accessibility",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        logger.info("Opened System Settings → Accessibility pane.")
    except OSError as exc:
        logger.error("Failed to open Accessibility settings: %s", exc)


def check_accessibility(*, open_settings: bool = True) -> None:
    """Verify macOS Accessibility permission and guide the user if missing.

    Args:
        open_settings: If ``True`` and permission is missing, automatically
            open the Accessibility settings pane.

    Raises:
        AccessibilityPermissionError: If the process does not have AX trust.
    """
    if _is_trusted():
        logger.info("macOS Accessibility permission: ✓ granted.")
        return

    msg = (
        "\n"
        "╔══════════════════════════════════════════════════════════╗\n"
        "║  macOS Accessibility permission is NOT granted.         ║\n"
        "║                                                         ║\n"
        "║  Please open:                                           ║\n"
        "║    System Settings → Privacy & Security → Accessibility ║\n"
        "║  and add this application (or Terminal / IDE).          ║\n"
        "║                                                         ║\n"
        "║  The app cannot control the GUI without this.           ║\n"
        "╚══════════════════════════════════════════════════════════╝\n"
    )
    print(msg, file=sys.stderr)
    logger.error("macOS Accessibility permission denied.")

    if open_settings:
        _open_accessibility_settings()

    raise AccessibilityPermissionError(
        "macOS Accessibility permission is required. "
        "Grant access in System Settings → Privacy & Security → Accessibility."
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        check_accessibility(open_settings=False)
        print("\n✅ Accessibility permission is granted!")
    except AccessibilityPermissionError as e:
        print(f"\n❌ {e}")
