"""
Observation tools — wait for UI elements to appear.

These tools handle passive observation of the screen state,
polling until conditions are met or a timeout is reached.

Tools in this module:
- ``wait_for_element`` — poll the AX tree until an element appears.
"""

from __future__ import annotations

import logging
import time

from langchain_core.tools import tool  # type: ignore[import-untyped]

logger = logging.getLogger(__name__)


@tool
def wait_for_element(
    label: str,
    role: str = "",
    timeout: float = 10.0,
    poll_interval: float = 0.5,
) -> str:
    """Poll the AX tree until a UI element with the given label/role appears.

    Useful after launching an app or performing an action that takes time
    to produce UI changes.  Polls at regular intervals until the element
    is found or the timeout is reached.

    Args:
        label: Text label (substring) to search for.
        role: Optional role filter (e.g. "button", "textField").
        timeout: Maximum seconds to wait (default 10).
        poll_interval: Seconds between polls (default 0.5).

    Returns:
        Success message with element info, or timeout failure message.
    """
    logger.debug(
        "Tool wait_for_element: label='%s', role='%s', timeout=%s",
        label, role, timeout,
    )

    from backend.sensors.screen_sensor import capture_screen_state

    label_lower = label.lower()
    deadline = time.time() + timeout

    while time.time() < deadline:
        try:
            screen = capture_screen_state()
            for el in screen.elements:
                label_match = label_lower in el.label.lower() if label_lower else True
                role_match = el.role.lower() == role.lower() if role else True
                if label_match and role_match:
                    logger.info(
                        "Found element: '%s' (%s) at (%s, %s)",
                        el.label, el.role, el.x, el.y,
                    )
                    return (
                        f"Found '{el.label}' ({el.role}) at "
                        f"({el.x}, {el.y}, {el.width}×{el.height})"
                    )
        except Exception as exc:
            logger.warning("AX poll failed: %s", exc)

        time.sleep(poll_interval)

    logger.warning(
        "Timed out waiting for element: label='%s', role='%s'",
        label, role,
    )
    return f"Timeout: element '{label}' (role='{role}') not found after {timeout}s"
