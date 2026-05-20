"""
AX actuator — macOS Accessibility actions and exception types.

Capabilities:
  - click_element: Find a UI element by label/role and click it (AX → mouse fallback).
  - right_click:   Find a UI element and open its context menu (AX → mouse fallback).

Exception types (AXActionError, MissingAXRefError) are imported by executor.py
to distinguish AX failures from generic errors.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


class AXActionError(Exception):
    """Raised when an AX action fails."""


class MissingAXRefError(AXActionError):
    """Raised when the element dict has no 'ax_ref' key."""


def click_element(label: str, role: str = "") -> str:
    """Find a UI element by label/role and click it.

    Strategy:
      1. Capture the live AX tree via screen_sensor.
      2. Try AXPress via ApplicationServices (most reliable).
      3. Fall back to a physical mouse click at the element's centre.

    Args:
        label: Text label of the element (exact or substring).
        role:  Optional AX role filter (e.g. "AXButton").

    Returns:
        Human-readable result string.

    Raises:
        ValueError: If no matching element is found.
        AXActionError: If pyobjc is unavailable.
    """
    from backend.sensors import screen_sensor

    screen = screen_sensor.capture_screen_state()
    element = screen_sensor.find_element(label, role, screen)

    if element is None:
        raise ValueError(f"Element not found: label='{label}', role='{role}'")

    # Try AX first
    try:
        ax_ref = element.get("ax_ref")
        if ax_ref is None:
            raise MissingAXRefError("No ax_ref on element")

        from ApplicationServices import AXUIElementPerformAction  # type: ignore[import-untyped]

        err = AXUIElementPerformAction(ax_ref, "AXPress")
        if err == 0:
            logger.info("Clicked '%s' via AX", element.get("label"))
            return f"Clicked '{element.get('label')}' via AX"
    except Exception as exc:
        logger.debug("AX click failed, falling back to mouse: %s", exc)

    # Mouse fallback
    from backend.actuators import mouse_actuator

    success = mouse_actuator.click(
        element["x"], element["y"],
        element["width"], element["height"],
        mouse_actuator.ClickType.LEFT,
    )
    if success:
        return f"Clicked '{element.get('label')}' via mouse"
    return f"Failed to click '{element.get('label')}'"


def right_click(label: str, role: str = "") -> str:
    """Find a UI element and open its context menu.

    Strategy:
      1. Capture the live AX tree via screen_sensor.
      2. Try AXShowMenu via ApplicationServices.
      3. Fall back to a physical right mouse click.

    Args:
        label: Text label of the element.
        role:  Optional AX role filter.

    Returns:
        Human-readable result string.

    Raises:
        ValueError: If no matching element is found.
    """
    from backend.sensors import screen_sensor
    from backend.actuators import mouse_actuator

    screen = screen_sensor.capture_screen_state()
    element = screen_sensor.find_element(label, role, screen)

    if element is None:
        raise ValueError(f"Element not found: label='{label}', role='{role}'")

    # Try AX ShowMenu
    try:
        ax_ref = element.get("ax_ref")
        if ax_ref:
            from ApplicationServices import AXUIElementPerformAction  # type: ignore[import-untyped]

            err = AXUIElementPerformAction(ax_ref, "AXShowMenu")
            if err == 0:
                logger.info("Right-clicked '%s' via AX", element.get("label"))
                return f"Opened context menu for '{element.get('label')}' via AX"
    except Exception as exc:
        logger.debug("AX ShowMenu failed, falling back to mouse: %s", exc)

    # Mouse fallback
    success = mouse_actuator.click(
        element["x"], element["y"],
        element["width"], element["height"],
        mouse_actuator.ClickType.RIGHT,
    )
    if success:
        return f"Right-clicked '{element.get('label')}' via mouse"
    return f"Failed to right-click '{element.get('label')}'"


if __name__ == "__main__":
    # ── Exception hierarchy ───────────────────────────────────────────
    try:
        raise AXActionError("AXPress returned error code -25200")
    except AXActionError as e:
        print(f"AXActionError:     {e}")

    try:
        raise MissingAXRefError("element 'OK Button' has no ax_ref")
    except MissingAXRefError as e:
        print(f"MissingAXRefError: {e}")

    # MissingAXRefError IS-A AXActionError
    try:
        raise MissingAXRefError("caught via base class")
    except AXActionError as e:
        print(f"Via base class:    {e}")

    # ── click_element / right_click with a missing element ────────────
    # (No real AX tree available here — demonstrates the ValueError path.)
    class _FakeSensor:  # minimal shim so we don't need a live display
        @staticmethod
        def capture_screen_state():
            return {"app_name": "FakeApp", "elements": []}
        @staticmethod
        def find_element(label, role="", screen_state=None):
            return None

    import backend.sensors.screen_sensor as _ss_orig
    import sys, types
    _fake_mod = types.ModuleType("backend.sensors.screen_sensor")
    _fake_mod.capture_screen_state = _FakeSensor.capture_screen_state
    _fake_mod.find_element = _FakeSensor.find_element
    sys.modules["backend.sensors.screen_sensor"] = _fake_mod

    for fn, name in [(click_element, "click_element"), (right_click, "right_click")]:
        try:
            fn("Save Button")
        except ValueError as e:
            print(f"{name}('Save Button') → ValueError: {e}")

    # Restore real module
    sys.modules["backend.sensors.screen_sensor"] = _ss_orig

    print("ax_actuator smoke test done.")
