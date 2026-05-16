"""
Input tools — type text and scroll.

These tools handle user-input-style interactions: typing text into
focused elements and scrolling regions of the screen.

Tools in this module:
- ``type_text`` — type a string into the focused element.
- ``scroll`` — scroll a screen region up or down.
"""

from __future__ import annotations

import logging

from langchain_core.tools import tool  # type: ignore[import-untyped]

from backend.actuators import ax_actuator, mouse_actuator
from backend.actuators.ax_actuator import MissingAXRefError

logger = logging.getLogger(__name__)


@tool
def type_text(
    text: str,
    label: str = "",
    role: str = "",
) -> str:
    """Type text into a UI element (text field).

    If a label/role is provided, finds the element in the current screen
    state and attempts to set its value via AX first. If no label is
    given or AX fails, falls back to pyautogui.write() which simulates
    keyboard input into the currently focused element.

    Args:
        text: The string to type.
        label: Optional label of the target text field.
        role: Optional role filter (e.g. "textField").

    Returns:
        Success or failure message.
    """
    import pyautogui  # type: ignore[import-untyped]

    logger.debug("Tool type_text: text='%s', label='%s'", text[:50], label)

    # Try AX setValue if we can identify the element
    if label:
        from backend.workflow import get_current_screen_state
        from backend.tools.navigation import _find_element

        screen = get_current_screen_state()
        element = _find_element(screen, label, role)

        if element is not None:
            try:
                ax_actuator.set_value(element, text)
                return f"Typed into '{element.label}' via AX"
            except MissingAXRefError:
                logger.debug("No AX ref, falling back to keyboard simulation")
            except Exception as exc:
                logger.warning("AX set_value failed: %s", exc)

    # Fall back to keyboard simulation
    try:
        pyautogui.write(text, interval=0.02)
        return f"Typed '{text[:30]}…' via keyboard simulation"
    except Exception as exc:
        logger.error("type_text failed: %s", exc, exc_info=True)
        return f"Failed to type text: {exc}"


@tool
def scroll(
    direction: str = "down",
    amount: int = 3,
    x: float = 0,
    y: float = 0,
    width: float = 0,
    height: float = 0,
) -> str:
    """Scroll a region on screen in a given direction.

    Scrolls at the specified coordinates, or at the current mouse
    position if no coordinates are given.

    Args:
        direction: "up" or "down".
        amount: Number of scroll steps (higher = more scrolling).
        x: Region origin X (0 = current mouse position).
        y: Region origin Y.
        width: Region width.
        height: Region height.

    Returns:
        Success or failure message.
    """
    logger.debug(
        "Tool scroll: direction='%s', amount=%d, coords=(%s,%s)",
        direction, amount, x, y,
    )

    success = mouse_actuator.scroll(x, y, width, height, direction, amount)
    if success:
        return f"Scrolled {direction} by {amount} steps"
    return f"Failed to scroll {direction}"
