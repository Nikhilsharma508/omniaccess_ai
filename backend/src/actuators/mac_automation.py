"""
macOS System Automation Module using AppleScript (osascript).

Controls system-level tasks like opening Spotlight, adjusting volume,
switching spaces, and managing applications. All commands are executed
via subprocess calls to osascript.

This module is macOS-specific and will not work on other operating systems.
"""

import subprocess
import logging

# ─── Module Logger ────────────────────────────────────────────────────
logger = logging.getLogger(__name__)


class MacAutomationActuator:
    """
    Controller for macOS-specific automation tasks using AppleScript.

    Provides high-level methods for common system interactions.
    Each method wraps an osascript call and returns a confirmation string
    that the LLM agent can relay back to the user.
    """

    # ─── Core AppleScript Execution ──────────────────────────────────

    def run_applescript(self, script: str) -> str:
        """
        Executes a raw AppleScript string and returns the output.

        Args:
            script: AppleScript code to execute.

        Returns:
            stdout output from the script execution.

        Raises:
            RuntimeError: If the AppleScript fails to execute.
        """
        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                check=True,
            )
            output = result.stdout.strip()
            logger.debug(f"AppleScript executed successfully: {output[:100]}")
            return output
        except subprocess.CalledProcessError as e:
            error_msg = e.stderr.strip()
            logger.error(f"AppleScript execution failed: {error_msg}")
            raise RuntimeError(f"AppleScript error: {error_msg}")

    # ─── Space / Desktop Switching ───────────────────────────────────

    def switch_space(self, direction: str) -> str:
        """
        Switches macOS virtual desktops (Spaces) left or right.

        Args:
            direction: "left" or "right"

        Returns:
            Confirmation message.
        """
        if direction not in ["left", "right"]:
            raise ValueError("Direction must be 'left' or 'right'")

        # Key code 123 = left arrow, 124 = right arrow
        key_code = "123" if direction == "left" else "124"
        script = f'tell application "System Events" to key code {key_code} using control down'
        self.run_applescript(script)
        logger.info(f"Switched space {direction}")
        return f"Switched to the {direction} space"

    # ─── Spotlight Search ────────────────────────────────────────────

    def open_spotlight(self) -> str:
        """Opens the macOS Spotlight search bar."""
        script = 'tell application "System Events" to keystroke space using command down'
        self.run_applescript(script)
        logger.info("Opened Spotlight")
        return "Opened Spotlight search"

    def search_spotlight(self, query: str) -> str:
        """
        Opens Spotlight, types the search query, and presses Enter.

        Args:
            query: Text to search for in Spotlight.
        """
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
        logger.info(f"Searched Spotlight for: '{query}'")
        return f"Searched Spotlight for: '{query}'"

    # ─── Application Management ──────────────────────────────────────

    def open_application(self, app_name: str) -> str:
        """Opens or brings focus to a specific application by name."""
        script = f'tell application "{app_name}" to activate'
        self.run_applescript(script)
        logger.info(f"Opened application: {app_name}")
        return f"Opened {app_name}"

    def close_application(self, app_name: str) -> str:
        """Quits a specific application by name."""
        script = f'tell application "{app_name}" to quit'
        self.run_applescript(script)
        logger.info(f"Closed application: {app_name}")
        return f"Closed {app_name}"

    def get_running_applications(self) -> str:
        """
        Returns a list of currently running applications.

        Returns:
            Comma-separated string of application names.
        """
        script = '''
        tell application "System Events"
            set appNames to name of every application process whose visible is true
            set AppleScript's text item delimiters to ", "
            return appNames as text
        end tell
        '''
        result = self.run_applescript(script)
        logger.info(f"Running applications: {result[:100]}")
        return f"Running applications: {result}"

    # ─── Volume Control ──────────────────────────────────────────────

    def set_volume(self, level: int) -> str:
        """
        Sets the system output volume.

        Args:
            level: Volume level from 0 (silent) to 100 (max).
        """
        level = max(0, min(100, int(level)))
        script = f"set volume output volume {level}"
        self.run_applescript(script)
        logger.info(f"Volume set to {level}")
        return f"Volume set to {level}%"

    def mute_volume(self) -> str:
        """Mutes the system audio output."""
        script = "set volume with output muted"
        self.run_applescript(script)
        logger.info("Volume muted")
        return "Volume muted"

    def unmute_volume(self) -> str:
        """Unmutes the system audio output."""
        script = "set volume without output muted"
        self.run_applescript(script)
        logger.info("Volume unmuted")
        return "Volume unmuted"

    # ─── System Control ──────────────────────────────────────────────

    def sleep_display(self) -> str:
        """Puts the macOS display to sleep."""
        subprocess.run(["pmset", "displaysleepnow"])
        logger.info("Display put to sleep")
        return "Display is now sleeping"

    def toggle_do_not_disturb(self) -> str:
        """
        Toggles macOS Do Not Disturb / Focus mode.
        Uses the Control Center keyboard shortcut.
        """
        # Option + Click on the clock area or use keyboard shortcut
        script = '''
        tell application "System Events"
            -- Open Control Center
            tell process "ControlCenter"
                click menu bar item "Control Center" of menu bar 1
            end tell
            delay 0.5
            -- Click Focus/DND toggle
            click checkbox 1 of group 1 of window "Control Center" of application process "ControlCenter"
        end tell
        '''
        try:
            self.run_applescript(script)
            logger.info("Toggled Do Not Disturb")
            return "Toggled Do Not Disturb"
        except RuntimeError:
            logger.warning("Could not toggle DND — may require accessibility permissions")
            return "Could not toggle Do Not Disturb (may need permissions)"

    # ─── Window Information ──────────────────────────────────────────

    def get_active_window_title(self) -> str:
        """
        Gets the name of the currently active (frontmost) application and window.

        Returns:
            String in format "AppName - WindowTitle" or "Unknown" on error.
        """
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
        result = self.run_applescript(script)
        logger.info(f"Active window: {result}")
        return f"Active window: {result}"


    # ─── Speech Synthesis ────────────────────────────────────────────

    def speak(self, text: str) -> str:
        """
        Synthesize speech using the macOS native 'say' command.
        Runs synchronously and blocks until speech finishes playing.
        
        Args:
            text: The message text to be spoken aloud.
        """
        try:
            # Using .run() so it blocks until audio generation has ended
            subprocess.run(["say", text], check=True)
            logger.debug(f"Finished speaking response ({len(text)} chars)")
            return "Audio output complete"
        except Exception as e:
            logger.error(f"Failed to synthesize speech output: {e}")
            return "Audio output failed"


# ─── Singleton instance for use across the application ───────────────
mac_actuator = MacAutomationActuator()
