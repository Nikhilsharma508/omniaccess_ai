"""
Mouse / keyboard actuator — coordinate-based GUI interaction.

Uses three layers in priority order:
1. ``pyautogui`` — high-level convenience (click, scroll, move with
   human-like motion, failsafe enabled).
2. ``pynput`` — keyboard/mouse event listening (used by
   ``wait_for_element`` tool to detect user interruption).
3. ``Quartz CGEvent`` — low-level mouse events for system-owned UI
   (dock, menu bar) where ``pyautogui`` sometimes fails.

A small configurable delay follows each action so the UI can respond.
"""

from __future__ import annotations

import enum
import logging
import time

import pyautogui  # type: ignore[import-untyped]

logger = logging.getLogger(__name__)

# ── Safety ────────────────────────────────────────────────────────────
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.1  # small pause after each pyautogui call

# ── Post-action delay (seconds) ──────────────────────────────────────
_POST_ACTION_DELAY: float = 0.3


class ClickType(str, enum.Enum):
    """Supported click action types."""

    LEFT = "left"
    RIGHT = "right"
    DOUBLE = "double"


def _centre(x: float, y: float, width: float, height: float) -> tuple[int, int]:
    """Compute the centre pixel of a bounding box.

    Args:
        x: Origin X.
        y: Origin Y.
        width: Box width.
        height: Box height.

    Returns:
        ``(cx, cy)`` integer pixel coordinates.
    """
    cx = int(x + width / 2)
    cy = int(y + height / 2)
    return cx, cy


def click(
    x: float,
    y: float,
    width: float = 0,
    height: float = 0,
    click_type: ClickType = ClickType.LEFT,
) -> bool:
    """Click at the centre of a bounding box.

    Falls back to ``Quartz CGEvent`` if ``pyautogui`` fails.

    Args:
        x: Bounding-box origin X.
        y: Bounding-box origin Y.
        width: Bounding-box width (0 = treat x/y as exact point).
        height: Bounding-box height.
        click_type: LEFT, RIGHT, or DOUBLE.

    Returns:
        ``True`` on success, ``False`` on failure.
    """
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


def scroll(
    x: float,
    y: float,
    width: float = 0,
    height: float = 0,
    direction: str = "down",
    amount: int = 3,
) -> bool:
    """Scroll at a screen position.

    Args:
        x: Region origin X.
        y: Region origin Y.
        width: Region width.
        height: Region height.
        direction: ``"up"`` or ``"down"``.
        amount: Number of scroll steps.

    Returns:
        ``True`` on success.
    """
    cx, cy = _centre(x, y, width, height) if (width or height) else (int(x), int(y))
    clicks = amount if direction == "up" else -amount

    try:
        pyautogui.moveTo(cx, cy)
        pyautogui.scroll(clicks)
        logger.info("Scrolled %s by %d at (%d, %d)", direction, amount, cx, cy)
        time.sleep(_POST_ACTION_DELAY)
        return True
    except Exception as exc:
        logger.error("Scroll failed: %s", exc, exc_info=True)
        return False


def move_to(x: float, y: float, duration: float = 0.3) -> bool:
    """Move the mouse cursor with human-like motion.

    Args:
        x: Target X coordinate.
        y: Target Y coordinate.
        duration: Animation duration in seconds.

    Returns:
        ``True`` on success.
    """
    try:
        pyautogui.moveTo(int(x), int(y), duration=duration)
        logger.debug("Mouse moved to (%d, %d)", int(x), int(y))
        return True
    except Exception as exc:
        logger.error("Mouse move failed: %s", exc, exc_info=True)
        return False


def _quartz_click(cx: int, cy: int, click_type: ClickType) -> bool:
    """Low-level click using Quartz CGEvent.

    Used as fallback for system-owned UI (dock, menu bar) where
    ``pyautogui`` sometimes fails.

    Args:
        cx: Centre X pixel.
        cy: Centre Y pixel.
        click_type: LEFT, RIGHT, or DOUBLE.

    Returns:
        ``True`` on success, ``False`` on failure.
    """
    try:
        from Quartz import (  # type: ignore[import-untyped]
            CGEventCreate,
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
