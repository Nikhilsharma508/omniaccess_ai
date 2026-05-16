"""
Navigation tools — launch apps, click elements, right-click.

These tools handle the core navigation actions: opening applications
and interacting with on-screen elements via click.  Each tool attempts
AX-based interaction first, then falls back to coordinate-based mouse
control if the AX reference is unavailable.

Tools in this module:
- ``launch_app`` — open a macOS app by name.
- ``click_element`` — left-click a UI element by label/role.
- ``right_click`` — right-click a UI element by label/role.
"""

from __future__ import annotations

import logging

from langchain_core.tools import tool  # type: ignore[import-untyped]

from backend.actuators import ax_actuator, mouse_actuator, shell_actuator
from backend.actuators.ax_actuator import MissingAXRefError
from backend.actuators.mouse_actuator import ClickType
from backend.models import ScreenState, UIElement

logger = logging.getLogger(__name__)


def _find_element(
    screen_state: ScreenState | None,
    label: str = "",
    role: str = "",
) -> UIElement | None:
    """Find a UI element in the current screen state by label and/or role.

    Performs case-insensitive substring matching on the label.

    Args:
        screen_state: Current screen snapshot.
        label: Substring to match against element labels.
        role: Exact role to filter by (optional).

    Returns:
        The first matching ``UIElement``, or ``None``.
    """
    if screen_state is None:
        return None

    label_lower = label.lower()
    for el in screen_state.elements:
        if label_lower and label_lower not in el.label.lower():
            continue
        if role and el.role.lower() != role.lower():
            continue
        return el
    return None


@tool
def launch_app(app_name: str) -> str:
    """Open a macOS application by name.

    Uses the macOS `open -a` command to launch the application.
    The app_name should match an application in /Applications
    (e.g. "Safari", "Finder", "Notes", "Terminal").

    Args:
        app_name: Name of the application to launch.

    Returns:
        Success or failure message.
    """
    logger.debug("Tool launch_app: app_name='%s'", app_name)
    try:
        shell_actuator.launch_app(app_name)
        return f"Successfully launched {app_name}"
    except Exception as exc:
        logger.error("launch_app failed: %s", exc, exc_info=True)
        return f"Failed to launch {app_name}: {exc}"


@tool
def click_element(
    label: str,
    role: str = "",
    x: float = 0,
    y: float = 0,
    width: float = 0,
    height: float = 0,
) -> str:
    """Click a UI element on screen.

    Finds the element by label and role in the current screen state.
    Tries AX-based click first (more reliable), then falls back to
    coordinate-based mouse click using the element's bounding box.

    If explicit coordinates are provided (x, y, width, height),
    they are used instead of looking up the screen state.

    Args:
        label: Text label of the element to click.
        role: UI role filter (e.g. "button", "menuItem").
        x: Override X coordinate.
        y: Override Y coordinate.
        width: Override width.
        height: Override height.

    Returns:
        Success or failure message.
    """
    logger.debug(
        "Tool click_element: label='%s', role='%s', coords=(%s,%s,%s,%s)",
        label, role, x, y, width, height,
    )

    # If explicit coordinates are given, use mouse directly
    if x or y:
        success = mouse_actuator.click(x, y, width, height, ClickType.LEFT)
        if success:
            return f"Clicked at ({x}, {y})"
        return f"Failed to click at ({x}, {y})"

    # Import here to access runtime screen state from workflow context
    from backend.workflow import get_current_screen_state

    screen = get_current_screen_state()
    element = _find_element(screen, label, role)

    if element is None:
        return f"Element not found: label='{label}', role='{role}'"

    # Try AX first
    try:
        ax_actuator.press(element)
        return f"Clicked '{element.label}' via AX"
    except MissingAXRefError:
        logger.debug("No AX ref for '%s', falling back to mouse", element.label)
    except Exception as exc:
        logger.warning("AX click failed for '%s': %s", element.label, exc)

    # Fall back to mouse
    success = mouse_actuator.click(
        element.x, element.y, element.width, element.height, ClickType.LEFT
    )
    if success:
        return f"Clicked '{element.label}' via mouse at ({element.x}, {element.y})"
    return f"Failed to click '{element.label}'"


@tool
def right_click(
    label: str,
    role: str = "",
    x: float = 0,
    y: float = 0,
    width: float = 0,
    height: float = 0,
) -> str:
    """Right-click a UI element on screen.

    Same as click_element but performs a right-click (context menu).
    Tries AX ShowMenu action first, then falls back to coordinate-based
    right-click.

    Args:
        label: Text label of the element to right-click.
        role: UI role filter.
        x: Override X coordinate.
        y: Override Y coordinate.
        width: Override width.
        height: Override height.

    Returns:
        Success or failure message.
    """
    logger.debug("Tool right_click: label='%s', role='%s'", label, role)

    if x or y:
        success = mouse_actuator.click(x, y, width, height, ClickType.RIGHT)
        if success:
            return f"Right-clicked at ({x}, {y})"
        return f"Failed to right-click at ({x}, {y})"

    from backend.workflow import get_current_screen_state

    screen = get_current_screen_state()
    element = _find_element(screen, label, role)

    if element is None:
        return f"Element not found: label='{label}', role='{role}'"

    # Try AX ShowMenu first
    try:
        ax_actuator.show_menu(element)
        return f"Opened context menu for '{element.label}' via AX"
    except MissingAXRefError:
        logger.debug("No AX ref for '%s', falling back to mouse", element.label)
    except Exception as exc:
        logger.warning("AX show_menu failed for '%s': %s", element.label, exc)

    # Fall back to mouse right-click
    success = mouse_actuator.click(
        element.x, element.y, element.width, element.height, ClickType.RIGHT
    )
    if success:
        return f"Right-clicked '{element.label}' via mouse"
    return f"Failed to right-click '{element.label}'"
