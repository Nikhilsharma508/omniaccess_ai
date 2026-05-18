"""
Screen sensor — reads the macOS Accessibility (AX) tree.

Capabilities:
  - Capture the full AX tree of the frontmost app.
  - Find elements by label/role.
  - Get the frontmost app name.
"""

from __future__ import annotations

import logging
from typing import Any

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
    "AXStaticText",
    "AXImage",
}


def _get_ax_attribute(element: Any, attribute: str) -> Any:
    """Safely get an AX attribute, returning None on failure."""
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


def _extract_element(ax_el: Any) -> dict | None:
    """Convert a raw AXUIElement into a dict. Returns None if not interactive."""
    role = _get_ax_attribute(ax_el, "AXRole")
    if not role or role not in _INTERACTIVE_ROLES:
        return None

    label = (
        _get_ax_attribute(ax_el, "AXTitle")
        or _get_ax_attribute(ax_el, "AXDescription")
        or _get_ax_attribute(ax_el, "AXValue")
        or ""
    )
    if isinstance(label, str):
        label = label.strip()

    x, y, w, h = 0.0, 0.0, 0.0, 0.0
    position = _get_ax_attribute(ax_el, "AXPosition")
    size = _get_ax_attribute(ax_el, "AXSize")
    if position is not None and size is not None:
        try:
            x = float(position.x) if hasattr(position, "x") else 0.0
            y = float(position.y) if hasattr(position, "y") else 0.0
            w = float(size.width) if hasattr(size, "width") else 0.0
            h = float(size.height) if hasattr(size, "height") else 0.0
        except (AttributeError, TypeError):
            pass

    enabled = _get_ax_attribute(ax_el, "AXEnabled")
    if enabled is None:
        enabled = True

    return {
        "label": str(label),
        "role": str(role),
        "x": x,
        "y": y,
        "width": w,
        "height": h,
        "enabled": bool(enabled),
        "ax_ref": ax_el,
    }


def _traverse(ax_el: Any, elements: list[dict], max_depth: int = 15) -> None:
    """Recursively traverse AX children, collecting interactive elements."""
    if max_depth <= 0:
        return

    extracted = _extract_element(ax_el)
    if extracted is not None:
        elements.append(extracted)

    children = _get_ax_attribute(ax_el, "AXChildren")
    if children:
        for child in children:
            _traverse(child, elements, max_depth - 1)


def capture_screen_state() -> dict:
    """Capture the current screen's AX tree.

    Returns a dict with: app_name, window_title, elements (list of dicts).
    """
    try:
        from AppKit import NSWorkspace  # type: ignore[import-untyped]
        from ApplicationServices import (  # type: ignore[import-untyped]
            AXUIElementCreateApplication,
        )
    except ImportError as exc:
        logger.error("pyobjc not available — cannot read AX tree: %s", exc)
        raise

    workspace = NSWorkspace.sharedWorkspace()
    front_app = workspace.frontmostApplication()
    app_name = front_app.localizedName() if front_app else "Unknown"
    pid = front_app.processIdentifier() if front_app else 0

    logger.debug("Frontmost app: %s (PID %s)", app_name, pid)

    app_ref = AXUIElementCreateApplication(pid)

    window_title = ""
    windows = _get_ax_attribute(app_ref, "AXWindows")
    if windows and len(windows) > 0:
        window_title = _get_ax_attribute(windows[0], "AXTitle") or ""

    elements: list[dict] = []
    _traverse(app_ref, elements)

    logger.debug("AX tree: %d interactive elements for %s", len(elements), app_name)

    return {
        "app_name": app_name,
        "window_title": str(window_title),
        "elements": elements,
    }


def get_frontmost_app() -> str:
    """Return the name of the current frontmost application."""
    try:
        from AppKit import NSWorkspace  # type: ignore[import-untyped]

        workspace = NSWorkspace.sharedWorkspace()
        front_app = workspace.frontmostApplication()
        return front_app.localizedName() if front_app else "Unknown"
    except ImportError:
        logger.error("pyobjc not available")
        return "Unknown"


def find_element(
    label: str = "",
    role: str = "",
    screen_state: dict | None = None,
) -> dict | None:
    """Search for a UI element by label and/or role.

    If screen_state is not provided, captures a fresh AX tree.
    Prefers exact match, falls back to substring match.
    """
    if screen_state is None:
        screen_state = capture_screen_state()

    elements = screen_state.get("elements", [])
    label_lower = label.lower()

    # Pass 1: exact match
    for el in elements:
        el_label = el.get("label", "").lower()
        if label_lower and el_label == label_lower:
            if role and el.get("role", "").lower() != role.lower():
                continue
            return el

    # Pass 2: substring match
    for el in elements:
        el_label = el.get("label", "").lower()
        if label_lower and label_lower in el_label:
            if role and el.get("role", "").lower() != role.lower():
                continue
            return el

    return None
