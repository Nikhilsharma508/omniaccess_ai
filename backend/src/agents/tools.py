"""
LangChain Tool Definitions for the AI Accessibility Assistant.

Each @tool function wraps an actuator method and provides a clear
docstring that the LLM reads to decide which tool to call.

Tools are grouped by category:
  - Mouse actions (move, click, scroll, drag)
  - Keyboard actions (type, press key, hotkey)
  - macOS system actions (apps, volume, spaces, spotlight)
  - Information queries (screen size, mouse position, active window)
"""

import logging
from langchain_core.tools import tool

# ─── Import actuator singletons ──────────────────────────────────────
from backend.src.actuators.mouse_keyboard import actuator as mouse_kb
from backend.src.actuators.mac_automation import mac_actuator as mac

# ─── Module Logger ────────────────────────────────────────────────────
logger = logging.getLogger(__name__)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  MOUSE TOOLS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


@tool
def move_mouse(x: int, y: int) -> str:
    """
    Move the mouse cursor to the specified screen coordinates.

    Args:
        x: The horizontal pixel coordinate (0 = left edge of screen).
        y: The vertical pixel coordinate (0 = top edge of screen).
    """
    result = mouse_kb.move_to(x, y)
    return f"Mouse moved to ({result[0]}, {result[1]})"


@tool
def click_mouse(button: str = "left", clicks: int = 1) -> str:
    """
    Click the mouse button at the current cursor position.

    Args:
        button: Which button to click — "left", "right", or "middle".
        clicks: Number of clicks to perform (1 for single, 2 for double).
    """
    return mouse_kb.click(button=button, clicks=clicks)


@tool
def double_click() -> str:
    """Double-click the left mouse button at the current position."""
    return mouse_kb.double_click()


@tool
def right_click() -> str:
    """Right-click at the current mouse position (opens context menus)."""
    return mouse_kb.click(button="right")


@tool
def scroll_mouse(direction: str, amount: int = 3) -> str:
    """
    Scroll the mouse wheel up or down.

    Args:
        direction: "up" or "down".
        amount: Number of scroll clicks (higher = more scrolling).
    """
    clicks = amount if direction == "up" else -amount
    return mouse_kb.scroll(clicks)


@tool
def drag_mouse(x: int, y: int) -> str:
    """
    Drag the mouse from the current position to the specified coordinates.
    Useful for moving windows, sliders, or selecting text regions.

    Args:
        x: Target x-coordinate to drag to.
        y: Target y-coordinate to drag to.
    """
    return mouse_kb.drag_to(x, y)


@tool
def get_mouse_position() -> str:
    """Get the current x, y coordinates of the mouse cursor on screen."""
    pos = mouse_kb.get_position()
    return f"Mouse is at ({pos[0]}, {pos[1]})"


@tool
def get_screen_size() -> str:
    """Get the screen resolution (width x height) in pixels."""
    size = mouse_kb.get_screen_size()
    return f"Screen size is {size[0]}x{size[1]} pixels"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  KEYBOARD TOOLS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


@tool
def type_text(text: str) -> str:
    """
    Type out text character by character, as if typed on a physical keyboard.
    Use this to fill in text fields, search bars, or write messages.

    Args:
        text: The string to type out.
    """
    return mouse_kb.type_text(text)


@tool
def press_key(key: str) -> str:
    """
    Press a single keyboard key.
    Examples: 'enter', 'escape', 'tab', 'space', 'backspace', 'delete',
    'up', 'down', 'left', 'right', 'f1' through 'f12'.

    Args:
        key: The key name to press.
    """
    return mouse_kb.press_key(key)


@tool
def hotkey(key1: str, key2: str, key3: str = "") -> str:
    """
    Press a keyboard shortcut (multiple keys simultaneously).
    Examples: hotkey("command", "c") for copy, hotkey("command", "v") for paste.

    Args:
        key1: First key in the combination (e.g., "command", "ctrl", "alt").
        key2: Second key in the combination.
        key3: Optional third key (leave empty if not needed).
    """
    keys = [k for k in [key1, key2, key3] if k]
    return mouse_kb.hotkey(*keys)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  macOS SYSTEM TOOLS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


@tool
def open_application(name: str) -> str:
    """
    Open or bring focus to a macOS application by name.
    Examples: "Safari", "Spotify", "Finder", "Terminal", "Visual Studio Code".

    Args:
        name: The name of the application to open.
    """
    return mac.open_application(name)


@tool
def close_application(name: str) -> str:
    """
    Quit a macOS application by name.

    Args:
        name: The name of the application to close.
    """
    return mac.close_application(name)


@tool
def search_spotlight(query: str) -> str:
    """
    Open macOS Spotlight search, type the query, and press Enter.
    Use this to quickly launch apps, find files, or search the web.

    Args:
        query: The text to search for in Spotlight.
    """
    return mac.search_spotlight(query)


@tool
def switch_space(direction: str) -> str:
    """
    Switch between macOS virtual desktops (Spaces).

    Args:
        direction: "left" or "right".
    """
    return mac.switch_space(direction)


@tool
def set_volume(level: int) -> str:
    """
    Set the system output volume to a specific level.

    Args:
        level: Volume level from 0 (silent) to 100 (maximum).
    """
    return mac.set_volume(level)


@tool
def mute_volume() -> str:
    """Mute the system audio output."""
    return mac.mute_volume()


@tool
def unmute_volume() -> str:
    """Unmute the system audio output."""
    return mac.unmute_volume()


@tool
def get_active_window() -> str:
    """Get the name of the currently active (frontmost) application and window."""
    return mac.get_active_window_title()


@tool
def get_running_apps() -> str:
    """Get a list of all currently visible/running applications."""
    return mac.get_running_applications()


@tool
def take_screenshot() -> str:
    """Take a screenshot of the entire screen and save it."""
    return mouse_kb.screenshot()


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  TOOL REGISTRY — master list used by the LangGraph agent
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

# This list is imported by intent_parser.py and bound to the LLM
ALL_TOOLS = [
    # Mouse
    move_mouse,
    click_mouse,
    double_click,
    right_click,
    scroll_mouse,
    drag_mouse,
    get_mouse_position,
    get_screen_size,
    # Keyboard
    type_text,
    press_key,
    hotkey,
    # macOS System
    open_application,
    close_application,
    search_spotlight,
    switch_space,
    set_volume,
    mute_volume,
    unmute_volume,
    get_active_window,
    get_running_apps,
    take_screenshot,
]
