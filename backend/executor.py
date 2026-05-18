"""
Task executor — runs a list of tool steps sequentially.

Maps 22 tool names to actuator/sensor functions.
No LLM, no graph, no Pydantic. Just direct function calls.
"""

from __future__ import annotations

import base64
import logging
import time
from typing import Any, Callable

logger = logging.getLogger(__name__)


def _build_registry() -> dict[str, Callable]:
    """Build the tool name → function mapping."""
    from backend.actuators import ax_actuator, mouse_actuator, shell_actuator
    from backend.sensors import screen_sensor, vision_sensor

    return {
        # ── Navigation ────────────────────────────────────────────
        "launch_app": lambda app_name: shell_actuator.launch_app(app_name),
        "activate_app": lambda app_name: shell_actuator.activate_app(app_name),
        "open_url": lambda url: shell_actuator.open_url(url),

        # ── Clicking ──────────────────────────────────────────────
        "click_element": _click_element,
        "right_click": _right_click,
        "double_click": lambda x, y, width=0, height=0: mouse_actuator.double_click(x, y, width, height),
        "click_at": lambda x, y: mouse_actuator.click_at(x, y),

        # ── Typing & Keyboard ────────────────────────────────────
        "type_text": lambda text, interval=0.02: mouse_actuator.type_text(text, interval),
        "key_press": lambda key: mouse_actuator.key_press(key),
        "hotkey": lambda keys: mouse_actuator.hotkey(*keys),

        # ── Mouse Movement ───────────────────────────────────────
        "scroll": lambda direction="down", amount=3, x=None, y=None: mouse_actuator.scroll(x, y, 0, 0, direction, amount),
        "drag": lambda x1, y1, x2, y2, duration=0.5: mouse_actuator.drag(x1, y1, x2, y2, duration),
        "move_mouse": lambda x, y, duration=0.3: mouse_actuator.move_to(x, y, duration),

        # ── Observation & Waiting ────────────────────────────────
        "capture_screen": lambda: screen_sensor.capture_screen_state(),
        "capture_screenshot": _capture_screenshot_b64,
        "find_element": lambda label, role="": screen_sensor.find_element(label, role),
        "wait_for_element": _wait_for_element,
        "get_frontmost_app": lambda: screen_sensor.get_frontmost_app(),
        "get_screen_size": lambda: mouse_actuator.get_screen_size(),

        # ── Clipboard ────────────────────────────────────────────
        "get_clipboard": lambda: shell_actuator.get_clipboard(),
        "set_clipboard": lambda text: shell_actuator.set_clipboard(text),

        # ── System ───────────────────────────────────────────────
        "delay": lambda seconds: time.sleep(seconds) or True,
        "run_shell": lambda command, timeout=30: _run_shell(command, timeout),
        "speak": lambda text: shell_actuator.speak(text),
    }


# ── Tool registry (lazy singleton) ───────────────────────────────────
_registry: dict[str, Callable] | None = None


def get_tool_registry() -> dict[str, Callable]:
    """Return the tool name → function mapping (cached)."""
    global _registry
    if _registry is None:
        _registry = _build_registry()
    return _registry


def get_tool_names() -> list[str]:
    """Return sorted list of all available tool names."""
    return sorted(get_tool_registry().keys())


# ── Internal tool implementations ─────────────────────────────────────

def _click_element(label: str, role: str = "") -> str:
    """Find an element by label/role and click it (AX first, then mouse)."""
    from backend.actuators import ax_actuator
    from backend.actuators.ax_actuator import MissingAXRefError
    from backend.sensors import screen_sensor

    screen = screen_sensor.capture_screen_state()
    element = screen_sensor.find_element(label, role, screen)

    if element is None:
        raise ValueError(f"Element not found: label='{label}', role='{role}'")

    # Try AX first
    try:
        from backend.actuators import ax_actuator
        from backend.actuators.ax_actuator import MissingAXRefError

        ax_ref = element.get("ax_ref")
        if ax_ref is None:
            raise MissingAXRefError("No AX ref")

        # Build a minimal object for ax_actuator (it expects UIElement)
        # We call the AX API directly instead
        from ApplicationServices import AXUIElementPerformAction  # type: ignore[import-untyped]

        err = AXUIElementPerformAction(ax_ref, "AXPress")
        if err == 0:
            logger.info("Clicked '%s' via AX", element.get("label"))
            return f"Clicked '{element.get('label')}' via AX"
    except Exception as exc:
        logger.debug("AX click failed, falling back to mouse: %s", exc)

    # Fall back to mouse
    from backend.actuators import mouse_actuator

    success = mouse_actuator.click(
        element["x"], element["y"],
        element["width"], element["height"],
        mouse_actuator.ClickType.LEFT,
    )
    if success:
        return f"Clicked '{element.get('label')}' via mouse"
    return f"Failed to click '{element.get('label')}'"


def _right_click(label: str, role: str = "") -> str:
    """Find an element and right-click it (AX ShowMenu, then mouse)."""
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
        logger.debug("AX ShowMenu failed: %s", exc)

    # Fall back to mouse right-click
    success = mouse_actuator.click(
        element["x"], element["y"],
        element["width"], element["height"],
        mouse_actuator.ClickType.RIGHT,
    )
    if success:
        return f"Right-clicked '{element.get('label')}' via mouse"
    return f"Failed to right-click '{element.get('label')}'"


def _wait_for_element(
    label: str,
    role: str = "",
    timeout: float = 10.0,
    poll_interval: float = 0.5,
) -> str:
    """Poll the AX tree until an element with the given label appears."""
    from backend.sensors import screen_sensor

    label_lower = label.lower()
    deadline = time.time() + timeout

    while time.time() < deadline:
        try:
            screen = screen_sensor.capture_screen_state()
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


def _capture_screenshot_b64(save_path: str = "") -> str:
    """Take a screenshot and return it as a base64 string, optionally saving to disk."""
    from backend.sensors import vision_sensor
    import os

    data = vision_sensor.capture_screenshot()
    if save_path:
        with open(save_path, "wb") as f:
            f.write(data)
        return f"Saved {len(data)} bytes to {os.path.abspath(save_path)}"
    
    return base64.b64encode(data).decode("utf-8")


def _run_shell(command: str, timeout: int = 30) -> str:
    """Run a shell command and return stdout."""
    from backend.actuators import shell_actuator

    result = shell_actuator.run_shell(command, timeout=timeout)
    return result.stdout.strip()


# ── Execution engine ──────────────────────────────────────────────────

def execute_single(tool_name: str, args: dict | None = None) -> dict:
    """Execute a single tool by name with the given arguments.

    Returns: {"tool": ..., "success": True/False, "message": ...}
    """
    registry = get_tool_registry()
    args = args or {}

    if tool_name not in registry:
        return {
            "tool": tool_name,
            "success": False,
            "message": f"Unknown tool: '{tool_name}'. Available: {get_tool_names()}",
        }

    try:
        result = registry[tool_name](**args)
        return {
            "tool": tool_name,
            "success": True,
            "message": str(result) if result is not None else "OK",
        }
    except Exception as exc:
        logger.error("Tool '%s' failed: %s", tool_name, exc, exc_info=True)
        return {
            "tool": tool_name,
            "success": False,
            "message": str(exc),
        }


def execute_steps(
    steps: list[dict],
    max_retries: int = 0,
    stop_on_failure: bool = True,
) -> list[dict]:
    """Execute a list of tool steps sequentially.

    Each step is: {"tool": "name", "args": {...}, "description": "..."}

    Args:
        steps: List of step dicts.
        max_retries: Retries per failed step (0 = no retry).
        stop_on_failure: If True, stops on the first failure.

    Returns: List of result dicts.
    """
    results: list[dict] = []

    for i, step in enumerate(steps):
        tool_name = step.get("tool", "")
        args = step.get("args", {})
        desc = step.get("description", tool_name)

        logger.info("Step %d/%d: %s", i + 1, len(steps), desc)

        # Retry loop
        attempts = 0
        result = None
        while attempts <= max_retries:
            result = execute_single(tool_name, args)
            if result["success"]:
                break
            attempts += 1
            if attempts <= max_retries:
                logger.warning(
                    "Step %d failed (attempt %d/%d), retrying...",
                    i + 1, attempts, max_retries + 1,
                )

        result["step"] = i + 1
        result["description"] = desc
        results.append(result)

        if not result["success"] and stop_on_failure:
            logger.error("Stopping: step %d failed after %d attempts", i + 1, attempts)
            break

    return results
