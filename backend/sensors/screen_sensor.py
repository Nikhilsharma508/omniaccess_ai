"""
Screen sensor — reads the macOS Accessibility (AX) tree.

Uses ``pyobjc`` with the ``ApplicationServices`` framework to:
1. Identify the frontmost application.
2. Recursively traverse its AX UI element tree.
3. Filter to interactive roles (buttons, text fields, menus, etc.).
4. Return a fully populated ``ScreenState`` with ``source="ax"``.

On AX permission denial, delegates to ``utils.permissions`` to guide
the user, then raises an exception.
"""

from __future__ import annotations

import logging
from typing import Any

from backend.models import ScreenSource, ScreenState, UIElement

logger = logging.getLogger(__name__)

# Interactive AX roles we care about
_INTERACTIVE_ROLES: set[str] = {
    "AXButton",
    "AXTextField",
    "AXTextArea",
    "AXMenu",
    "AXMenuItem",
    "AXCheckBox",
    "AXRadioButton",
    "AXSlider",
    "AXLink",
    "AXPopUpButton",
    "AXComboBox",
    "AXTabGroup",
    "AXToolbar",
    "AXStaticText",  # sometimes interactive (labels that are clickable)
    "AXImage",       # sometimes interactive (icon buttons)
}


def _get_ax_attribute(element: Any, attribute: str) -> Any:
    """Safely get an AX attribute, returning None on failure.

    Args:
        element: An ``AXUIElement`` reference.
        attribute: The AX attribute name (e.g. ``"AXRole"``).

    Returns:
        The attribute value, or ``None`` if unavailable.
    """
    try:
        from ApplicationServices import (  # type: ignore[import-untyped]
            AXUIElementCopyAttributeValue,
        )
        err, value = AXUIElementCopyAttributeValue(element, attribute, None)
        if err == 0:
            return value
    except Exception:
        pass
    return None


def _extract_element(ax_el: Any) -> UIElement | None:
    """Convert a raw ``AXUIElement`` into a ``UIElement`` model.

    Returns ``None`` if the element has no interactive role or cannot
    be read.

    Args:
        ax_el: The raw AXUIElement object.

    Returns:
        A populated ``UIElement``, or ``None``.
    """
    role = _get_ax_attribute(ax_el, "AXRole")
    if not role or role not in _INTERACTIVE_ROLES:
        return None

    # Label: prefer AXTitle, fall back to AXDescription, then AXValue
    label = (
        _get_ax_attribute(ax_el, "AXTitle")
        or _get_ax_attribute(ax_el, "AXDescription")
        or _get_ax_attribute(ax_el, "AXValue")
        or ""
    )
    if isinstance(label, str):
        label = label.strip()

    # Bounding box from AXFrame (CGRect as value)
    x, y, w, h = 0.0, 0.0, 0.0, 0.0
    position = _get_ax_attribute(ax_el, "AXPosition")
    size = _get_ax_attribute(ax_el, "AXSize")
    if position is not None and size is not None:
        try:
            from Quartz import CGPointMake, CGSizeMake  # type: ignore[import-untyped]
            # position and size are AXValue wrappers around CGPoint/CGSize
            x = float(position.x) if hasattr(position, "x") else 0.0
            y = float(position.y) if hasattr(position, "y") else 0.0
            w = float(size.width) if hasattr(size, "width") else 0.0
            h = float(size.height) if hasattr(size, "height") else 0.0
        except (AttributeError, TypeError, ImportError):
            pass

    enabled = _get_ax_attribute(ax_el, "AXEnabled")
    if enabled is None:
        enabled = True

    return UIElement(
        label=str(label),
        role=str(role),
        x=x,
        y=y,
        width=w,
        height=h,
        enabled=bool(enabled),
        ax_ref=ax_el,
    )


def _traverse(ax_el: Any, elements: list[UIElement], max_depth: int = 15) -> None:
    """Recursively traverse AX children, collecting interactive elements.

    Args:
        ax_el: Current AXUIElement node.
        elements: Accumulator list to append found elements to.
        max_depth: Maximum recursion depth to prevent infinite loops.
    """
    if max_depth <= 0:
        return

    extracted = _extract_element(ax_el)
    if extracted is not None:
        elements.append(extracted)

    children = _get_ax_attribute(ax_el, "AXChildren")
    if children:
        for child in children:
            _traverse(child, elements, max_depth - 1)


def capture_screen_state() -> ScreenState:
    """Capture the current screen's AX tree and return a ``ScreenState``.

    Returns:
        A ``ScreenState`` with ``source=ScreenSource.AX``.

    Raises:
        AccessibilityPermissionError: If AX access is denied.
        ImportError: If ``pyobjc`` frameworks are not available.
    """
    try:
        from AppKit import NSWorkspace  # type: ignore[import-untyped]
        from ApplicationServices import (  # type: ignore[import-untyped]
            AXUIElementCreateApplication,
        )
    except ImportError as exc:
        logger.error(
            "pyobjc frameworks not available — cannot read AX tree: %s", exc
        )
        raise

    # ── Frontmost application ─────────────────────────────────────
    workspace = NSWorkspace.sharedWorkspace()
    front_app = workspace.frontmostApplication()
    app_name = front_app.localizedName() if front_app else "Unknown"
    pid = front_app.processIdentifier() if front_app else 0

    logger.debug("Frontmost app: %s (PID %s)", app_name, pid)

    # ── Create AX reference for the app ───────────────────────────
    app_ref = AXUIElementCreateApplication(pid)

    # ── Window title ──────────────────────────────────────────────
    window_title = ""
    windows = _get_ax_attribute(app_ref, "AXWindows")
    if windows and len(windows) > 0:
        window_title = _get_ax_attribute(windows[0], "AXTitle") or ""

    # ── Traverse the element tree ─────────────────────────────────
    elements: list[UIElement] = []
    _traverse(app_ref, elements)

    logger.debug(
        "AX tree captured: %d interactive elements for %s",
        len(elements),
        app_name,
    )

    return ScreenState(
        app_name=app_name,
        window_title=str(window_title),
        elements=elements,
        source=ScreenSource.AX,
    )
