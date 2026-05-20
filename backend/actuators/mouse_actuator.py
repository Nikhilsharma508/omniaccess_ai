"""
Mouse/keyboard actuator — coordinate-based GUI interaction.

Capabilities:
  - Left, right, and double click.
  - Click at exact coordinates.
  - Scroll up/down.
  - Drag from one point to another.
  - Move mouse without clicking.
  - Press single keys and keyboard shortcuts.
"""

from __future__ import annotations

import enum
import logging
import time

import pyautogui  # type: ignore[import-untyped]

logger = logging.getLogger(__name__)

# ── Safety ────────────────────────────────────────────────────────────
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.05

# ── Post-action delay (seconds) ──────────────────────────────────────
_POST_ACTION_DELAY: float = 0.3


class ClickType(str, enum.Enum):
    """Supported click action types."""
    LEFT = "left"
    RIGHT = "right"
    DOUBLE = "double"


def _centre(x: float, y: float, width: float, height: float) -> tuple[int, int]:
    """Compute the centre pixel of a bounding box."""
    return int(x + width / 2), int(y + height / 2)


def click(
    x: float,
    y: float,
    width: float = 0,
    height: float = 0,
    click_type: ClickType = ClickType.LEFT,
) -> bool:
    """Click at the centre of a bounding box. Falls back to Quartz if needed."""
    cx, cy = _centre(x, y, width, height) if (width or height) else (int(x), int(y))

    try:
        if click_type == ClickType.LEFT:
            pyautogui.click(cx, cy)
        elif click_type == ClickType.RIGHT:
            pyautogui.rightClick(cx, cy)
        elif click_type == ClickType.DOUBLE:
            pyautogui.doubleClick(cx, cy)

        logger.info("Mouse %s click at (%d, %d)", click_type.value, cx, cy)
        time.sleep(_POST_ACTION_DELAY)
        return True

    except pyautogui.FailSafeException:
        logger.warning("pyautogui failsafe triggered — mouse moved to corner")
        return False
    except Exception as exc:
        logger.warning("pyautogui click failed, trying Quartz: %s", exc)
        return _quartz_click(cx, cy, click_type)


def click_at(x: float, y: float) -> bool:
    """Left-click at exact x,y coordinates."""
    return click(x, y, 0, 0, ClickType.LEFT)


def double_click(
    x: float,
    y: float,
    width: float = 0,
    height: float = 0,
) -> bool:
    """Double-click at the centre of a bounding box."""
    return click(x, y, width, height, ClickType.DOUBLE)


def scroll(
    x: float | None = None,
    y: float | None = None,
    width: float = 0,
    height: float = 0,
    direction: str = "down",
    amount: int = 3,
) -> bool:
    """Scroll at a screen position (or current position if x, y are None)."""
    if x is not None and y is not None:
        cx, cy = _centre(x, y, width, height) if (width or height) else (int(x), int(y))
        pyautogui.moveTo(cx, cy)
    else:
        cx, cy = pyautogui.position()

    clicks = amount if direction == "up" else -amount

    try:
        pyautogui.scroll(clicks)
        logger.info("Scrolled %s by %d at (%d, %d)", direction, amount, cx, cy)
        time.sleep(_POST_ACTION_DELAY)
        return True
    except Exception as exc:
        logger.error("Scroll failed: %s", exc, exc_info=True)
        return False


def move_to(x: float, y: float, duration: float = 0.3) -> bool:
    """Move the mouse cursor with human-like motion."""
    try:
        pyautogui.moveTo(int(x), int(y), duration=duration)
        logger.debug("Mouse moved to (%d, %d)", int(x), int(y))
        return True
    except Exception as exc:
        logger.error("Mouse move failed: %s", exc, exc_info=True)
        return False


def drag(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    duration: float = 0.5,
) -> bool:
    """Drag from (x1, y1) to (x2, y2)."""
    try:
        pyautogui.moveTo(int(x1), int(y1), duration=0.1)
        pyautogui.drag(
            int(x2 - x1),
            int(y2 - y1),
            duration=duration,
            button="left",
        )
        logger.info("Dragged from (%d,%d) to (%d,%d)", int(x1), int(y1), int(x2), int(y2))
        time.sleep(_POST_ACTION_DELAY)
        return True
    except Exception as exc:
        logger.error("Drag failed: %s", exc, exc_info=True)
        return False


def key_press(key: str) -> bool:
    """Press a single key (e.g. 'enter', 'tab', 'escape', 'backspace', 'left')."""
    try:
        pyautogui.press(key)
        logger.info("Key pressed: %s", key)
        return True
    except Exception as exc:
        logger.error("key_press failed: %s", exc, exc_info=True)
        return False


def hotkey(*keys: str) -> bool:
    """Press a keyboard shortcut (e.g. hotkey('command', 'c') for Cmd+C)."""
    try:
        pyautogui.hotkey(*keys)
        logger.info("Hotkey pressed: %s", "+".join(keys))
        return True
    except Exception as exc:
        logger.error("hotkey failed: %s", exc, exc_info=True)
        return False


def type_text(text: str, interval: float = 0.02) -> bool:
    """Type a string character by character via keyboard simulation."""
    try:
        pyautogui.write(text, interval=interval)
        logger.info("Typed: '%s'", text[:50])
        return True
    except Exception as exc:
        logger.error("type_text failed: %s", exc, exc_info=True)
        return False


def get_screen_size() -> tuple[int, int]:
    """Return screen dimensions as (width, height)."""
    size = pyautogui.size()
    return size.width, size.height


def _quartz_click(cx: int, cy: int, click_type: ClickType) -> bool:
    """Low-level click using Quartz CGEvent (fallback)., when high level fails (pyautogui)."""
    try:
        from Quartz import (  # type: ignore[import-untyped]
            CGEventCreateMouseEvent,
            CGEventPost,
            CGEventSetIntegerValueField,
            CGPoint,
            kCGEventLeftMouseDown,
            kCGEventLeftMouseUp,
            kCGEventRightMouseDown,
            kCGEventRightMouseUp,
            kCGHIDEventTap,
            kCGMouseButtonLeft,
            kCGMouseButtonRight,
            kCGMouseEventClickState,
        )

        point = CGPoint(cx, cy)

        if click_type == ClickType.RIGHT:
            down_type = kCGEventRightMouseDown
            up_type = kCGEventRightMouseUp
            button = kCGMouseButtonRight
        else:
            down_type = kCGEventLeftMouseDown
            up_type = kCGEventLeftMouseUp
            button = kCGMouseButtonLeft

        down = CGEventCreateMouseEvent(None, down_type, point, button)
        up = CGEventCreateMouseEvent(None, up_type, point, button)

        if click_type == ClickType.DOUBLE:
            CGEventSetIntegerValueField(down, kCGMouseEventClickState, 2)
            CGEventSetIntegerValueField(up, kCGMouseEventClickState, 2)

        CGEventPost(kCGHIDEventTap, down)
        CGEventPost(kCGHIDEventTap, up)

        logger.info("Quartz %s click at (%d, %d)", click_type.value, cx, cy)
        time.sleep(_POST_ACTION_DELAY)
        return True

    except ImportError:
        logger.error("Quartz not available for fallback click")
        return False
    except Exception as exc:
        logger.error("Quartz click failed: %s", exc, exc_info=True)
        return False

# writing main
if __name__ == "__main__":
    # Test functions
    print("Testing mouse_actuator...")
    print("Screen size:", get_screen_size())
    # click(100, 100)
    # double_click(100, 100)
    scroll(100, 100, direction="down", amount=5)
    move_to(100, 100)
    drag(100, 100, 200, 200)
    key_press("enter")
    # hotkey("command", "a")
    # type_text("Hello, World!")
    print("Mouse_actuator tests completed.")
