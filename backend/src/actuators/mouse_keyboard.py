"""
Executes mouse and keyboard events using the PyAutoGUI library.
Translates agent intents into physical clicks, scrolls, and typing.
Provides the mechanical execution layer for accessibility commands.
"""

import pyautogui
from pynput.keyboard import Controller as KeyboardController
from pynput.mouse import Controller as MouseController
from backend.src.config import settings

class MouseKeyboardActuator:
    """
    Modular, feature-rich controller for mouse and keyboard actions.
    Uses pyautogui for standard OS-level inputs, and ensures boundary safety.
    """
    def __init__(self):
        # Apply safety settings from config
        pyautogui.FAILSAFE = settings.pyautogui_failsafe
        pyautogui.PAUSE = settings.pyautogui_pause
        
        self.screen_width, self.screen_height = pyautogui.size()
        
        # Pynput controllers for more advanced, non-blocking or specific tasks if needed
        self.kb = KeyboardController()
        self.mouse = MouseController()

    def get_screen_size(self) -> tuple[int, int]:
        """Returns the width and height of the primary screen."""
        return self.screen_width, self.screen_height

    def get_position(self) -> tuple[int, int]:
        """Returns the current (x, y) position of the mouse cursor."""
        return pyautogui.position()

    def _clamp(self, x: int, y: int) -> tuple[int, int]:
        """Ensures coordinates stay within screen boundaries."""
        x = max(0, min(int(x), self.screen_width - 1))
        y = max(0, min(int(y), self.screen_height - 1))
        return x, y

    def move_to(self, x: int, y: int, duration: float = 0.5) -> tuple[int, int]:
        """Moves the mouse to the absolute coordinates (x, y) safely."""
        x, y = self._clamp(x, y)
        pyautogui.moveTo(x, y, duration=duration)
        return (x, y)

    def move_rel(self, x_offset: int, y_offset: int, duration: float = 0.5) -> tuple[int, int]:
        """Moves the mouse relative to its current position."""
        curr_x, curr_y = pyautogui.position()
        target_x, target_y = self._clamp(curr_x + x_offset, curr_y + y_offset)
        pyautogui.moveTo(target_x, target_y, duration=duration)
        return (target_x, target_y)

    def click(self, button: str = "left", clicks: int = 1, interval: float = 0.1):
        """Clicks the specified mouse button."""
        if button not in ["left", "middle", "right"]:
            button = "left"
        pyautogui.click(button=button, clicks=clicks, interval=interval)

    def double_click(self, button: str = "left"):
        """Double clicks the specified mouse button."""
        pyautogui.doubleClick(button=button)

    def triple_click(self, button: str = "left"):
        """Triple clicks the specified mouse button."""
        pyautogui.tripleClick(button=button)

    def scroll(self, clicks: int):
        """Scrolls the mouse wheel vertically. Positive for up, negative for down."""
        # Note: on macOS, scroll directions might be reversed naturally depending on settings.
        pyautogui.scroll(clicks)

    def hscroll(self, clicks: int):
        """Scrolls the mouse horizontally."""
        pyautogui.hscroll(clicks)
        
    def drag_to(self, x: int, y: int, duration: float = 1.0, button: str = "left"):
        """Drags the mouse to an absolute position."""
        x, y = self._clamp(x, y)
        pyautogui.dragTo(x, y, duration=duration, button=button)

    def drag_rel(self, x_offset: int, y_offset: int, duration: float = 1.0, button: str = "left"):
        """Drags the mouse relative to its current position."""
        curr_x, curr_y = pyautogui.position()
        target_x, target_y = self._clamp(curr_x + x_offset, curr_y + y_offset)
        pyautogui.dragTo(target_x, target_y, duration=duration, button=button)

    def type_text(self, text: str, interval: float = 0.05):
        """Types out a string of characters."""
        pyautogui.write(text, interval=interval)

    def press_key(self, key_name: str):
        """Presses a single key (e.g., 'enter', 'esc', 'shift')."""
        pyautogui.press(key_name)

    def hotkey(self, *keys):
        """Presses a combination of keys (e.g., 'command', 'space')."""
        pyautogui.hotkey(*keys)

    def key_down(self, key_name: str):
        """Holds a key down."""
        pyautogui.keyDown(key_name)

    def key_up(self, key_name: str):
        """Releases a held key."""
        pyautogui.keyUp(key_name)

# Expose a default instance for convenience
actuator = MouseKeyboardActuator()
