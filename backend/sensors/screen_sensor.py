"""
Screen sensor — reads the macOS Accessibility (AX) tree.

Capabilities:
  - Capture the full AX tree of the frontmost app.
  - Find elements by label/role.
  - Get the frontmost app name.
  - Wait/poll for an element to appear within a timeout.
"""

from __future__ import annotations

import logging
import time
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

    subrole = _get_ax_attribute(ax_el, "AXSubrole") or ""
    role_desc = _get_ax_attribute(ax_el, "AXRoleDescription") or ""

    label = (
        _get_ax_attribute(ax_el, "AXTitle")
        or _get_ax_attribute(ax_el, "AXDescription")
        or _get_ax_attribute(ax_el, "AXValue")
        or subrole
        or role_desc
        or ""
    )
    if isinstance(label, str):
        label = label.strip()

    x, y, w, h = 0.0, 0.0, 0.0, 0.0
    position = _get_ax_attribute(ax_el, "AXPosition")
    size = _get_ax_attribute(ax_el, "AXSize")
    if position is not None:
        try:
            from ApplicationServices import AXValueGetValue, AXValueGetType  # type: ignore[import-untyped]
            val_type = AXValueGetType(position)
            if val_type == 1:  # kAXValueTypeCGPoint
                ok, val = AXValueGetValue(position, val_type, None)
                if ok:
                    x = float(val.x)
                    y = float(val.y)
        except Exception:
            pass

    if size is not None:
        try:
            from ApplicationServices import AXValueGetValue, AXValueGetType  # type: ignore[import-untyped]
            val_type = AXValueGetType(size)
            if val_type == 2:  # kAXValueTypeCGSize
                ok, val = AXValueGetValue(size, val_type, None)
                if ok:
                    w = float(val.width)
                    h = float(val.height)
        except Exception:
            pass

    enabled = _get_ax_attribute(ax_el, "AXEnabled")
    if enabled is None:
        enabled = True

    return {
        "label": str(label),
        "role": str(role),
        "subrole": str(subrole),
        "role_desc": str(role_desc),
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
    NOTE: The origin according to these lies at bottom left.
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


def wait_for_element(
    label: str,
    role: str = "",
    timeout: float = 10.0,
    poll_interval: float = 0.5,
) -> str:
    """Poll the AX tree until an element with the given label appears.

    Useful when a UI element takes time to render (e.g. after a button click).

    Args:
        label:         Text to search for (substring match).
        role:          Optional AX role filter.
        timeout:       Maximum seconds to wait before giving up.
        poll_interval: Seconds between AX tree captures.

    Returns:
        Description string of the found element, or a timeout message.
    """
    label_lower = label.lower()
    deadline = time.time() + timeout

    while time.time() < deadline:
        try:
            screen = capture_screen_state()
            for el in screen.get("elements", []):
                el_label = el.get("label", "").lower()
                label_match = label_lower in el_label if label_lower else True
                role_match = el.get("role", "").lower() == role.lower() if role else True
                if label_match and role_match:
                    return (
                        f"Found '{el.get('label')}' ({el.get('role')}) "
                        f"at ({el.get('x')}, {el.get('y')})"
                    )
        except Exception as exc:
            logger.warning("AX poll failed: %s", exc)

        time.sleep(poll_interval)

    return f"Timeout: element '{label}' not found after {timeout}s"


if __name__ == "__main__":
    # get_frontmost_app — works without Accessibility permission denial
    time.sleep(3)
    app = get_frontmost_app()
    print(f"Frontmost app: {app}")

    # capture_screen_state — requires Accessibility permission
    print("Capturing AX tree...")
    state = capture_screen_state()
    print(f"  app_name:     {state['app_name']}")
    print(f"  window_title: {state['window_title']}")
    # count the len where the enabled is True
    enabled_count = len([el for el in state['elements'] if el['enabled']])
    print(f"  elements:     {len(state['elements'])} elements found")
    print(f" Interative element: {enabled_count}")

    # find_element — search the freshly captured tree
    print(f"  elements:     {state['elements']}")
    # if state["elements"]:
    #     first = state["elements"][0]
    #     found = find_element(first["label"], screen_state=state)
    #     print(f"  find_element('{first['label']}'): {found['role'] if found else 'not found'}")

    # wait_for_element — instant hit using the already-captured state
    # (We exercise the timeout path so we don't hang)
    result = wait_for_element("__nonexistent_element_xyz__", timeout=1.0, poll_interval=0.3)
    print(f"  wait_for_element (timeout test): {result}")

    print("screen_sensor smoke test done.")
