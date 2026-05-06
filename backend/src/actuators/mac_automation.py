"""
Handles macOS-specific system automation using osascript (AppleScript).
Controls system-level tasks like opening Spotlight, adjusting volume, or switching apps.
Optimizes the assistant for the macOS environment.
"""

import subprocess
import logging

logger = logging.getLogger(__name__)

class MacAutomationActuator:
    """
    Controller for macOS specific automation tasks using AppleScript (osascript).
    Provides high-level methods for common system interactions.
    """

    def run_applescript(self, script: str) -> str:
        """Executes a raw AppleScript string and returns the output."""
        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                check=True
            )
            return result.stdout.strip()
        except subprocess.CalledProcessError as e:
            logger.error(f"AppleScript execution failed: {e.stderr}")
            raise RuntimeError(f"AppleScript error: {e.stderr}")

    def switch_space(self, direction: str):
        """Switches macOS spaces left or right."""
        if direction not in ["left", "right"]:
            raise ValueError("Direction must be 'left' or 'right'")
        
        key_code = "123" if direction == "left" else "124"
        script = f'tell application "System Events" to key code {key_code} using control down'
        self.run_applescript(script)

    def open_spotlight(self):
        """Opens the macOS Spotlight search."""
        script = 'tell application "System Events" to keystroke space using command down'
        self.run_applescript(script)

    def search_spotlight(self, query: str):
        """Opens Spotlight, types the query, and presses Enter (key code 36)."""
        script = f'''
        tell application "System Events"
            keystroke space using command down
            delay 0.5
            keystroke "{query}"
            delay 0.5
            key code 36
        end tell
        '''
        self.run_applescript(script)

    def open_application(self, app_name: str):
        """Opens or focuses a specific application by name."""
        script = f'tell application "{app_name}" to activate'
        self.run_applescript(script)

    def close_application(self, app_name: str):
        """Closes a specific application by name."""
        script = f'tell application "{app_name}" to quit'
        self.run_applescript(script)

    def set_volume(self, level: int):
        """Sets the system volume (0 to 100)."""
        level = max(0, min(100, int(level)))
        script = f'set volume output volume {level}'
        self.run_applescript(script)

    def mute_volume(self):
        """Mutes the system volume."""
        script = 'set volume with output muted'
        self.run_applescript(script)

    def unmute_volume(self):
        """Unmutes the system volume."""
        script = 'set volume without output muted'
        self.run_applescript(script)

    def sleep_display(self):
        """Puts the macOS display to sleep."""
        subprocess.run(["pmset", "displaysleepnow"])

    def get_active_window_title(self) -> str:
        """Gets the title of the currently active window."""
        script = '''
        try
            tell application "System Events"
                set frontApp to name of first application process whose frontmost is true
                tell process frontApp
                    set windowTitle to name of front window
                end tell
            end tell
            return frontApp & " - " & windowTitle
        on error
            return "Unknown"
        end try
        '''
        import time
        time.sleep(1)
        return self.run_applescript(script)

# Expose a default instance
mac_actuator = MacAutomationActuator()
