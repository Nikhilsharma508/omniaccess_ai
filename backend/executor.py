"""
Task executor — runs a list of tool steps sequentially.

Maps 31 tool names to actuator/sensor functions.
No LLM, no graph, no Pydantic. Just direct function calls.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Callable

logger = logging.getLogger(__name__)


def _build_registry() -> dict[str, Callable]:
    """Build the tool name → function mapping."""
    from backend.actuators import ax_actuator, mouse_actuator, shell_actuator
    from backend.sensors import screen_sensor, system_sensor, vision_sensor

    return {
        # ── Navigation ────────────────────────────────────────────
        "launch_app": lambda app_name: shell_actuator.launch_app(app_name),
        "activate_app": lambda app_name: shell_actuator.activate_app(app_name),
        "open_url": lambda url: shell_actuator.open_url(url),

        # ── Clicking ──────────────────────────────────────────────
        "click_element": lambda label, role="": ax_actuator.click_element(label, role),
        "right_click":   lambda label, role="": ax_actuator.right_click(label, role),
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
        "capture_screenshot": lambda save_path="": vision_sensor.capture_screenshot_b64(save_path),
        "find_element": lambda label, role="": screen_sensor.find_element(label, role),
        "wait_for_element": lambda label, role="", timeout=10.0: screen_sensor.wait_for_element(label, role, timeout),
        "get_frontmost_app": lambda: screen_sensor.get_frontmost_app(),
        "get_screen_size": lambda: mouse_actuator.get_screen_size(),

        # ── Clipboard ────────────────────────────────────────────────
        "get_clipboard": lambda: shell_actuator.get_clipboard(),
        "set_clipboard": lambda text: shell_actuator.set_clipboard(text),

        # ── System actions ─────────────────────────────────────────
        "delay":          lambda seconds: time.sleep(seconds) or True,
        "run_shell":      lambda command, timeout=30: _run_shell(command, timeout),
        "speak":          lambda text: shell_actuator.speak(text),
        "quit_app":       lambda app_name, force=False: shell_actuator.quit_app(app_name, force),
        "set_volume":     lambda level: shell_actuator.set_volume(level),
        "set_brightness": lambda level: shell_actuator.set_brightness(level),
        "set_dark_mode":  lambda enable: shell_actuator.set_dark_mode(enable),
        "send_keystroke": lambda key, modifiers=None: shell_actuator.send_keystroke(key, modifiers),

        # ── System sensing ─────────────────────────────────────────
        "get_running_apps":  lambda: system_sensor.get_running_apps(),
        "is_app_installed":  lambda app_name: system_sensor.is_app_installed(app_name),
        "get_system_stats":  lambda: system_sensor.get_system_stats(),
        "is_dark_mode":      lambda: system_sensor.is_dark_mode(),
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
# Only thin wrappers remain here. All complex logic lives in the
# respective actuator/sensor module.

def _run_shell(command: str, timeout: int = 30) -> str:
    """Run a shell command and return stdout as a plain string."""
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
