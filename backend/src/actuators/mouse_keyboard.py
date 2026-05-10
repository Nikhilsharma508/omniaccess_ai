"""
Executes mouse and keyboard events using the PyAutoGUI library.
Translates agent intents into physical clicks, scrolls, and typing.
Provides the mechanical execution layer for accessibility commands.

This module is the bridge between the AI agent's decisions and physical
screen interactions. Every method includes boundary checks to prevent
the cursor from escaping the visible screen area.
"""

import logging
import pyautogui
from pynput.keyboard import Controller as KeyboardController
from pynput.mouse import Controller as MouseController
from backend.src.config import settings

# ─── Module Logger ────────────────────────────────────────────────────
logger = logging.getLogger(__name__)


class MouseKeyboardActuator:
    """
    Modular, feature-rich controller for mouse and keyboard actions.

    Uses PyAutoGUI for standard OS-level inputs, with coordinate clamping
    to ensure all movements stay within the visible screen boundaries.
    Also exposes pynput controllers for advanced, non-blocking use cases.
    """

    def __init__(self):
        # ─── Apply safety settings from config ────────────────────────
        pyautogui.FAILSAFE = settings.pyautogui_failsafe
        pyautogui.PAUSE = settings.pyautogui_pause

        # ─── Cache screen dimensions ─────────────────────────────────
        self.screen_width, self.screen_height = pyautogui.size()
        logger.info(
            f"MouseKeyboardActuator initialized — "
            f"screen: {self.screen_width}x{self.screen_height}"
        )

        # ─── Pynput controllers (for advanced non-blocking tasks) ─────
        self.kb = KeyboardController()
        self.mouse = MouseController()

    # ─── Screen Information ───────────────────────────────────────────

    def get_screen_size(self) -> tuple[int, int]:
        """Returns the (width, height) of the primary screen in pixels."""
        return self.screen_width, self.screen_height

    def get_position(self) -> tuple[int, int]:
        """Returns the current (x, y) position of the mouse cursor."""
        return pyautogui.position()

    # ─── Coordinate Safety ────────────────────────────────────────────

    def _clamp(self, x: int, y: int) -> tuple[int, int]:
        """
        Ensures coordinates stay within screen boundaries.

        Args:
            x: Target x-coordinate (may be out of bounds)
            y: Target y-coordinate (may be out of bounds)

        Returns:
            Clamped (x, y) tuple guaranteed to be on-screen.
        """
        x = max(0, min(int(x), self.screen_width - 1))
        y = max(0, min(int(y), self.screen_height - 1))
        return x, y

    # ─── Mouse Movement ──────────────────────────────────────────────

    def move_to(self, x: int, y: int, duration: float = 0.5) -> tuple[int, int]:
        """
        Moves the mouse to absolute coordinates (x, y) safely.

        Returns:
            The actual (clamped) coordinates the cursor moved to.
        """
        x, y = self._clamp(x, y)
        pyautogui.moveTo(x, y, duration=duration)
        logger.debug(f"Mouse moved to ({x}, {y})")
        return (x, y)

    def move_rel(self, x_offset: int, y_offset: int, duration: float = 0.5) -> tuple[int, int]:
        """
        Moves the mouse relative to its current position.

        Returns:
            The actual (clamped) coordinates the cursor moved to.
        """
        curr_x, curr_y = pyautogui.position()
        target_x, target_y = self._clamp(curr_x + x_offset, curr_y + y_offset)
        pyautogui.moveTo(target_x, target_y, duration=duration)
        logger.debug(f"Mouse moved relative to ({target_x}, {target_y})")
        return (target_x, target_y)

    # ─── Mouse Clicking ──────────────────────────────────────────────

    def click(self, button: str = "left", clicks: int = 1, interval: float = 0.1) -> str:
        """
        Clicks the specified mouse button at the current position.

        Args:
            button: "left", "middle", or "right"
            clicks: Number of clicks
            interval: Seconds between clicks

        Returns:
            Confirmation message string.
        """
        if button not in ["left", "middle", "right"]:
            button = "left"
        pyautogui.click(button=button, clicks=clicks, interval=interval)
        logger.debug(f"Mouse {button}-clicked {clicks} time(s)")
        return f"Clicked {button} button {clicks} time(s)"

    def double_click(self, button: str = "left") -> str:
        """Double-clicks the specified mouse button."""
        pyautogui.doubleClick(button=button)
        logger.debug(f"Mouse double-{button}-clicked")
        return f"Double-clicked {button} button"

    def triple_click(self, button: str = "left") -> str:
        """Triple-clicks the specified mouse button (useful for selecting text)."""
        pyautogui.tripleClick(button=button)
        logger.debug(f"Mouse triple-{button}-clicked")
        return f"Triple-clicked {button} button"

    # ─── Scrolling ───────────────────────────────────────────────────

    def scroll(self, clicks: int) -> str:
        """
        Scrolls the mouse wheel vertically.

        Args:
            clicks: Positive = scroll up, Negative = scroll down.
        """
        pyautogui.scroll(clicks)
        direction = "up" if clicks > 0 else "down"
        logger.debug(f"Scrolled {direction} by {abs(clicks)}")
        return f"Scrolled {direction} by {abs(clicks)} clicks"

    def hscroll(self, clicks: int) -> str:
        """Scrolls the mouse horizontally (macOS supported)."""
        pyautogui.hscroll(clicks)
        direction = "right" if clicks > 0 else "left"
        logger.debug(f"Horizontal scroll {direction} by {abs(clicks)}")
        return f"Scrolled horizontally {direction} by {abs(clicks)} clicks"

    # ─── Dragging ────────────────────────────────────────────────────

    def drag_to(self, x: int, y: int, duration: float = 1.0, button: str = "left") -> str:
        """Drags the mouse to an absolute position."""
        x, y = self._clamp(x, y)
        pyautogui.dragTo(x, y, duration=duration, button=button)
        logger.debug(f"Dragged to ({x}, {y})")
        return f"Dragged to ({x}, {y})"

    def drag_rel(self, x_offset: int, y_offset: int, duration: float = 1.0, button: str = "left") -> str:
        """Drags the mouse relative to its current position."""
        curr_x, curr_y = pyautogui.position()
        target_x, target_y = self._clamp(curr_x + x_offset, curr_y + y_offset)
        pyautogui.dragTo(target_x, target_y, duration=duration, button=button)
        logger.debug(f"Dragged relative to ({target_x}, {target_y})")
        return f"Dragged to ({target_x}, {target_y})"

    # ─── Keyboard Actions ────────────────────────────────────────────

    def type_text(self, text: str, interval: float = 0.05) -> str:
        """Types out a string of characters one at a time."""
        pyautogui.write(text, interval=interval)
        logger.debug(f"Typed text: '{text[:30]}...'")
        return f"Typed: '{text}'"

    def press_key(self, key_name: str) -> str:
        """Presses a single key (e.g., 'enter', 'esc', 'tab', 'shift')."""
        pyautogui.press(key_name)
        logger.debug(f"Pressed key: {key_name}")
        return f"Pressed key: {key_name}"

    def hotkey(self, *keys) -> str:
        """
        Presses a key combination simultaneously.
        Example: hotkey('command', 'space') → opens Spotlight on macOS.
        """
        pyautogui.hotkey(*keys)
        combo = " + ".join(keys)
        logger.debug(f"Hotkey pressed: {combo}")
        return f"Pressed hotkey: {combo}"

    def key_down(self, key_name: str) -> str:
        """Holds a key down (must call key_up to release)."""
        pyautogui.keyDown(key_name)
        logger.debug(f"Key down: {key_name}")
        return f"Holding key: {key_name}"

    def key_up(self, key_name: str) -> str:
        """Releases a previously held key."""
        pyautogui.keyUp(key_name)
        logger.debug(f"Key up: {key_name}")
        return f"Released key: {key_name}"

    # ─── Screen Capture ──────────────────────────────────────────────

    def screenshot(self, filepath: str | None = None) -> str:
        """
        Takes a screenshot of the entire screen.

        Args:
            filepath: Optional path to save the screenshot. If None,
                      saves to 'screenshot.png' in current directory.

        Returns:
            Path where the screenshot was saved.
        """
        save_path = filepath or "screenshot.png"
        pyautogui.screenshot(save_path)
        logger.info(f"Screenshot saved to: {save_path}")
        return f"Screenshot saved to: {save_path}"


# ─── Singleton instance for use across the application ───────────────
actuator = MouseKeyboardActuator()
