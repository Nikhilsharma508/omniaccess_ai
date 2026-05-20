"""
Interactive manual testing — select a task by number, observe the result, or enter 0 to exit.

Run: uv run python manual_test.py
"""

from __future__ import annotations

import sys
import time

# Ensure the project root is on the Python path
sys.path.insert(0, ".")

# ─────────────────────────────────────────────────────────────────────


# ── Task definitions ──────────────────────────────────────────────────

TASKS = [
    # ── EASY (single action) ──────────────────────────────────────
    {
        "id": 1,
        "tier": "EASY",
        "name": "Launch Safari",
        "steps": [
            {"tool": "launch_app", "args": {"app_name": "Safari"}, "description": "Open Safari"},
        ],
    },
    {
        "id": 2,
        "tier": "EASY",
        "name": "Capture screen AX tree + print elements",
        "steps": [
            {"tool": "capture_screen", "args": {}, "description": "Capture AX tree"},
        ],
    },
    {
        "id": 3,
        "tier": "EASY",
        "name": "Speak 'Hello world' (TTS)",
        "steps": [
            {"tool": "speak", "args": {"text": "Hello world, I am your accessibility assistant"}, "description": "Speak via TTS"},
        ],
    },
    {
        "id": 4,
        "tier": "EASY",
        "name": "Click at coordinates (400, 300)",
        "steps": [
            {"tool": "click_at", "args": {"x": 400, "y": 300}, "description": "Click at (400,300)"},
        ],
    },
    {
        "id": 5,
        "tier": "EASY",
        "name": "Scroll down 5 steps at screen centre",
        "steps": [
            {"tool": "scroll", "args": {"direction": "down", "amount": 5}, "description": "Scroll down"},
        ],
    },
    {
        "id": 6,
        "tier": "EASY",
        "name": "Press Enter key",
        "steps": [
            {"tool": "key_press", "args": {"key": "enter"}, "description": "Press Enter"},
        ],
    },
    {
        "id": 7,
        "tier": "EASY",
        "name": "Hotkey Cmd+Space (open Spotlight)",
        "steps": [
            {"tool": "hotkey", "args": {"keys": ["command", "space"]}, "description": "Open Spotlight"},
        ],
    },
    {
        "id": 8,
        "tier": "EASY",
        "name": "Check accessibility permissions",
        "steps": [],  # Special case — handled inline
    },
    {
        "id": 9,
        "tier": "EASY",
        "name": "Capture screenshot + report size",
        "steps": [
            {"tool": "capture_screenshot", "args": {"save_path": "screenshot_test.jpg"}, "description": "Take screenshot"},
        ],
    },
    {
        "id": 10,
        "tier": "EASY",
        "name": "Get clipboard contents",
        "steps": [
            {"tool": "get_clipboard", "args": {}, "description": "Read clipboard"},
        ],
    },

    # ── MEDIUM (two actions chained) ─────────────────────────────
    {
        "id": 11,
        "tier": "MEDIUM",
        "name": "Launch Safari + capture its AX tree",
        "steps": [
            {"tool": "launch_app", "args": {"app_name": "Safari"}, "description": "Open Safari"},
            {"tool": "delay", "args": {"seconds": 2}, "description": "Wait for Safari to load"},
            {"tool": "capture_screen", "args": {}, "description": "Capture AX tree"},
        ],
    },
    {
        "id": 12,
        "tier": "MEDIUM",
        "name": "Find element by label + click it",
        "steps": [
            {"tool": "find_element", "args": {"label": "File"}, "description": "Find 'File' menu"},
            {"tool": "click_element", "args": {"label": "File"}, "description": "Click 'File' menu"},
        ],
    },
    {
        "id": 13,
        "tier": "MEDIUM",
        "name": "Copy text to clipboard + read it back",
        "steps": [
            {"tool": "set_clipboard", "args": {"text": "Hello from manual_test!"}, "description": "Write to clipboard"},
            {"tool": "get_clipboard", "args": {}, "description": "Read clipboard back"},
        ],
    },
    {
        "id": 14,
        "tier": "MEDIUM",
        "name": "Get frontmost app + activate Finder",
        "steps": [
            {"tool": "get_frontmost_app", "args": {}, "description": "Get current frontmost app"},
            {"tool": "activate_app", "args": {"app_name": "Finder"}, "description": "Activate Finder"},
        ],
    },
    {
        "id": 15,
        "tier": "MEDIUM",
        "name": "Get screen size + move mouse to centre",
        "steps": [],  # Special case — handled inline
    },

    # ── HARD (multi-step pipeline) ───────────────────────────────
    {
        "id": 16,
        "tier": "HARD",
        "name": "Launch Safari → wait for URL bar → type URL",
        "steps": [
            {"tool": "launch_app", "args": {"app_name": "Safari"}, "description": "Open Safari"},
            {"tool": "delay", "args": {"seconds": 2}, "description": "Wait for Safari"},
            {"tool": "hotkey", "args": {"keys": ["command", "l"]}, "description": "Focus URL bar (Cmd+L)"},
            {"tool": "delay", "args": {"seconds": 0.5}, "description": "Brief pause"},
            {"tool": "type_text", "args": {"text": "https://www.google.com"}, "description": "Type URL"},
            {"tool": "key_press", "args": {"key": "enter"}, "description": "Press Enter to navigate"},
        ],
    },
    {
        "id": 17,
        "tier": "HARD",
        "name": "Launch Notes → create new note → type text",
        "steps": [
            {"tool": "launch_app", "args": {"app_name": "Notes"}, "description": "Open Notes"},
            {"tool": "delay", "args": {"seconds": 2}, "description": "Wait for Notes"},
            {"tool": "hotkey", "args": {"keys": ["command", "n"]}, "description": "Create new note (Cmd+N)"},
            {"tool": "delay", "args": {"seconds": 1}, "description": "Wait for new note"},
            {"tool": "type_text", "args": {"text": "This is an automated test note from manual_test.py"}, "description": "Type note content"},
        ],
    },
    {
        "id": 18,
        "tier": "HARD",
        "name": "Open Finder → navigate to Desktop → right-click",
        "steps": [
            {"tool": "launch_app", "args": {"app_name": "Finder"}, "description": "Open Finder"},
            {"tool": "delay", "args": {"seconds": 1}, "description": "Wait for Finder"},
            {"tool": "hotkey", "args": {"keys": ["command", "shift", "d"]}, "description": "Go to Desktop (Cmd+Shift+D)"},
            {"tool": "delay", "args": {"seconds": 1}, "description": "Wait for navigation"},
            {"tool": "click_at", "args": {"x": 600, "y": 400}, "description": "Click in empty area"},
            {"tool": "delay", "args": {"seconds": 0.3}, "description": "Brief pause"},
        ],
    },

    # ── COMPLEX (edge cases) ─────────────────────────────────────
    {
        "id": 19,
        "tier": "COMPLEX",
        "name": "Launch already-running app → verify it activates",
        "steps": [
            {"tool": "launch_app", "args": {"app_name": "Finder"}, "description": "Launch Finder (always running)"},
            {"tool": "get_frontmost_app", "args": {}, "description": "Verify Finder is frontmost"},
        ],
    },
    {
        "id": 20,
        "tier": "COMPLEX",
        "name": "Multi-step with deliberate failure + recovery",
        "steps": [
            {"tool": "launch_app", "args": {"app_name": "Safari"}, "description": "Open Safari"},
            {"tool": "click_element", "args": {"label": "NonExistentButton12345"}, "description": "Click nonexistent (will fail)"},
            {"tool": "speak", "args": {"text": "The previous step failed as expected"}, "description": "Speak about failure"},
        ],
    },
    {
        "id": 21,
        "tier": "COMPLEX",
        "name": "Open URL directly",
        "steps": [
            {"tool": "open_url", "args": {"url": "https://www.wikipedia.org"}, "description": "Open Wikipedia"},
            {"tool": "delay", "args": {"seconds": 3}, "description": "Wait for page load"},
            {"tool": "capture_screenshot", "args": {"save_path": "wikipedia_test.jpg"}, "description": "Screenshot the result"},
        ],
    },
    {
        "id": 23,
        "tier": "COMPLEX",
        "name": "System Stats, Dark Mode & App installs check",
        "steps": [
            {"tool": "get_system_stats", "args": {}, "description": "Fetch battery/CPU/memory info"},
            {"tool": "is_dark_mode", "args": {}, "description": "Check if Dark Mode is active"},
            {"tool": "get_running_apps", "args": {}, "description": "List currently running GUI apps"},
            {"tool": "is_app_installed", "args": {"app_name": "Safari"}, "description": "Check if Safari is installed"},
            {"tool": "is_app_installed", "args": {"app_name": "NonExistentApp"}, "description": "Check nonexistent app"},
        ],
    },
    {
        "id": 24,
        "tier": "COMPLEX",
        "name": "Toggle system settings (Volume, Brightness) & speak",
        "steps": [
            {"tool": "set_volume", "args": {"level": 25}, "description": "Set output volume to 25%"},
            {"tool": "set_brightness", "args": {"level": 0.6}, "description": "Set display brightness to 60%"},
            {"tool": "speak", "args": {"text": "Audio volume set to twenty five percent, display brightness set to sixty percent"}, "description": "Speak changes"},
        ],
    },
    {
        "id": 25,
        "tier": "COMPLEX",
        "name": "Dark Mode Toggle round-trip (Toggle -> Speak -> Restore)",
        "steps": [
            {"tool": "is_dark_mode", "args": {}, "description": "Get current Dark Mode state"},
            {"tool": "set_dark_mode", "args": {"enable": True}, "description": "Activate Dark Mode"},
            {"tool": "delay", "args": {"seconds": 1.5}, "description": "Pause"},
            {"tool": "set_dark_mode", "args": {"enable": False}, "description": "Activate Light Mode"},
            {"tool": "delay", "args": {"seconds": 1.5}, "description": "Pause"},
            {"tool": "set_dark_mode", "args": {"enable": True}, "description": "Restore original state"},
        ],
    },
    {
        "id": 26,
        "tier": "COMPLEX",
        "name": "Calculator: Launch → Simulate typing (5 + 7) → Graceful quit",
        "steps": [
            {"tool": "launch_app", "args": {"app_name": "Calculator"}, "description": "Open Calculator"},
            {"tool": "delay", "args": {"seconds": 2}, "description": "Wait for Calculator to load"},
            {"tool": "send_keystroke", "args": {"key": "5"}, "description": "Type '5'"},
            {"tool": "delay", "args": {"seconds": 0.5}, "description": "Pause"},
            {"tool": "send_keystroke", "args": {"key": "+"}, "description": "Type '+'"},
            {"tool": "delay", "args": {"seconds": 0.5}, "description": "Pause"},
            {"tool": "send_keystroke", "args": {"key": "7"}, "description": "Type '7'"},
            {"tool": "delay", "args": {"seconds": 0.5}, "description": "Pause"},
            {"tool": "send_keystroke", "args": {"key": "="}, "description": "Type '='"},
            {"tool": "delay", "args": {"seconds": 2}, "description": "Observe result"},
            {"tool": "quit_app", "args": {"app_name": "Calculator"}, "description": "Quit Calculator"},
        ],
    },
    {
        "id": 27,
        "tier": "COMPLEX",
        "name": "Calculator: Launch → Find close button via AX tree → Click to close",
        "steps": [
            {"tool": "launch_app", "args": {"app_name": "Calculator"}, "description": "Open Calculator"},
            {"tool": "delay", "args": {"seconds": 2}, "description": "Wait for Calculator to load"},
            {"tool": "find_element", "args": {"label": "AXCloseButton", "role": "AXButton"}, "description": "Locate close button"},
            {"tool": "click_element", "args": {"label": "AXCloseButton", "role": "AXButton"}, "description": "Click close button"},
            {"tool": "delay", "args": {"seconds": 1.5}, "description": "Observe close"},
        ],
    },
]


# ── Display & run ─────────────────────────────────────────────────────

def display_menu():
    """Print the task menu."""
    print("\n" + "=" * 60)
    print("  macOS Accessibility Assistant — Manual Testing")
    print("=" * 60)

    current_tier = ""
    for task in TASKS:
        if task["tier"] != current_tier:
            current_tier = task["tier"]
            print(f"\n  {current_tier}:")
        print(f"    {task['id']:>2}. {task['name']}")

    print(f"\n  Type a number (1-{len(TASKS)}) or 'q' to quit.")
    print("-" * 60)


def run_task(task: dict):
    """Execute a single task and print results."""
    print(f"\n▶ Running: {task['name']}")
    print("-" * 40)

    # Special cases
    if task["id"] == 8:
        _run_permission_check()
        return

    if task["id"] == 15:
        _run_screen_size_centre()
        return

    from backend.executor import execute_steps

    # For task 20 (deliberate failure), don't stop on failure
    stop_on_fail = task["id"] != 20

    results = execute_steps(task["steps"], stop_on_failure=stop_on_fail)

    for r in results:
        status = "✅" if r["success"] else "❌"
        desc = r.get("description", r["tool"])
        msg = r["message"]

        # Truncate long messages (like AX tree or base64 screenshot)
        if len(msg) > 300:
            msg = msg[:300] + f"... ({len(msg)} chars total)"

        print(f"  {status} Step {r['step']}: {desc}")
        print(f"     → {msg}")

    success_count = sum(1 for r in results if r["success"])
    print(f"\n  Result: {success_count}/{len(results)} steps succeeded.")


def _run_permission_check():
    """Special handler for accessibility permission check."""
    from backend.utils.permissions import (
        AccessibilityPermissionError,
        check_accessibility,
    )

    try:
        check_accessibility(open_settings=False)
        print("  ✅ Accessibility permission is granted!")
    except AccessibilityPermissionError as e:
        print(f"  ❌ {e}")


def _run_screen_size_centre():
    """Special handler: get screen size and move mouse to centre."""
    from backend.actuators.mouse_actuator import get_screen_size, move_to

    w, h = get_screen_size()
    print(f"  Screen size: {w} x {h}")
    cx, cy = w // 2, h // 2
    move_to(cx, cy)
    print(f"  ✅ Mouse moved to centre ({cx}, {cy})")


# ── Main loop ─────────────────────────────────────────────────────────

def main():
    """Interactive loop — display menu, run selected task, repeat until 0 is entered."""
    # Init backend (logging, settings, permissions)
    from backend.main import main as init_backend
    init_backend()

    display_menu()

    while True:
        try:
            choice = input("\nEnter task ID to run (0 to exit, m to show menu): ").strip()
            if not choice:
                continue
            if choice.lower() == 'm':
                display_menu()
                continue
            
            task_id = int(choice)
            if task_id == 0:
                print("\nExiting manual test. Goodbye!\n")
                break
                
            task = next((t for t in TASKS if t["id"] == task_id), None)
            if task is None:
                print(f"⚠ No task #{task_id}. Valid IDs: 1–{len(TASKS)}.")
                continue

            run_task(task)
        except ValueError:
            print("⚠ Please enter a valid integer task ID, '0' to exit, or 'm' to show the menu.")
        except KeyboardInterrupt:
            print("\n⚠ Interrupted. Enter 0 to exit.")
        except Exception as exc:
            print(f"❌ Error: {exc}")


if __name__ == "__main__":
    main()
