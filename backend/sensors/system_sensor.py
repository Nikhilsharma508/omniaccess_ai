"""
System sensor — reads macOS system state.

Capabilities:
  - get_running_apps:  Names of all currently running GUI applications.
  - is_app_installed:  Whether a .app bundle exists in standard locations.
  - get_system_stats:  Battery level, memory pressure, and CPU load.
  - is_dark_mode:      Whether macOS Dark Mode is currently active.
"""

from __future__ import annotations

import logging
import subprocess

logger = logging.getLogger(__name__)

_APP_DIRS = (
    "/Applications",
    "/System/Applications",
    "/System/Applications/Utilities",
)


def get_running_apps() -> list[str]:
    """Return the names of all currently running GUI applications.

    Attempts to use ``AppKit.NSWorkspace`` for accurate localized application
    names (e.g. returning "Antigravity" instead of "Electron"). Falls back to
    AppleScript if AppKit is unavailable.

    Returns:
        Sorted list of application names (e.g. ``["Finder", "Safari"]``).
    """
    try:
        from AppKit import NSWorkspace  # type: ignore[import-untyped]
        workspace = NSWorkspace.sharedWorkspace()
        apps = []
        for app in workspace.runningApplications():
            # NSApplicationActivationPolicyRegular = 0
            if app.activationPolicy() == 0:
                name = app.localizedName()
                if name:
                    apps.append(name)
        logger.debug("Running apps via AppKit: %d found", len(apps))
        return sorted(list(set(apps)))
    except Exception as exc:
        logger.debug("AppKit get_running_apps failed, falling back to AppleScript: %s", exc)

    script = (
        'tell application "System Events" '
        'to get name of every application process whose background only is false'
    )
    try:
        out = subprocess.check_output(
            ["osascript", "-e", script],
            text=True,
            timeout=10,
        )
        apps = [a.strip() for a in out.strip().split(",") if a.strip()]
        logger.debug("Running apps via AppleScript: %d found", len(apps))
        return sorted(list(set(apps)))
    except subprocess.TimeoutExpired:
        logger.error("get_running_apps timed out")
        return []
    except Exception as exc:
        logger.error("get_running_apps failed: %s", exc)
        return []


def is_app_installed(app_name: str) -> bool:
    """Check whether a macOS application is installed.

    Scans ``/Applications``, ``/System/Applications``, and
    ``/System/Applications/Utilities`` for ``<app_name>.app``.

    Args:
        app_name: Name without the ``.app`` suffix (e.g. ``"Safari"``).

    Returns:
        ``True`` if the bundle is found in any standard location.
    """
    import os

    target = f"{app_name}.app"
    for directory in _APP_DIRS:
        try:
            if target in os.listdir(directory):
                logger.debug("'%s' found in %s", app_name, directory)
                return True
        except FileNotFoundError:
            pass
        except Exception as exc:
            logger.warning("Could not scan %s: %s", directory, exc)

    logger.debug("'%s' not found in standard app dirs", app_name)
    return False


def get_system_stats() -> dict:
    """Return a snapshot of key system metrics.

    Gathers:
      - ``battery_percent`` (int | None) — current battery charge; ``None`` if
        running on AC-only hardware or if ``pmset`` fails.
      - ``battery_charging`` (bool | None) — whether the battery is charging.
      - ``cpu_load_1m`` (float | None) — 1-minute load average.
      - ``memory_free_mb`` (float | None) — free memory in megabytes (from
        ``vm_stat``).

    Returns:
        dict with the above keys (values may be ``None`` on parse failure).
    """
    stats: dict = {
        "battery_percent": None,
        "battery_charging": None,
        "cpu_load_1m": None,
        "memory_free_mb": None,
    }

    # ── Battery ──────────────────────────────────────────────────────────
    try:
        batt = subprocess.check_output(["pmset", "-g", "batt"], text=True, timeout=5)
        for line in batt.splitlines():
            if "%" in line:
                pct_str = line.split("%")[0].split()[-1]
                stats["battery_percent"] = int(pct_str)
                stats["battery_charging"] = "charging" in line.lower()
                break
    except Exception as exc:
        logger.debug("Battery read failed: %s", exc)

    # ── CPU load ─────────────────────────────────────────────────────────
    try:
        import os
        load = os.getloadavg()
        stats["cpu_load_1m"] = round(load[0], 2)
    except Exception as exc:
        logger.debug("CPU load read failed: %s", exc)

    # ── Memory (vm_stat) ─────────────────────────────────────────────────
    try:
        vm = subprocess.check_output(["vm_stat"], text=True, timeout=5)
        page_size = 4096  # macOS default
        free_pages = 0
        for line in vm.splitlines():
            if "Pages free" in line:
                free_pages = int(line.split(":")[1].strip().rstrip("."))
                break
        stats["memory_free_mb"] = round(free_pages * page_size / (1024 ** 2), 1)
    except Exception as exc:
        logger.debug("Memory read failed: %s", exc)

    return stats


def is_dark_mode() -> bool:
    """Return ``True`` if macOS Dark Mode is currently enabled.

    Reads the ``AppleInterfaceStyle`` key from the global defaults domain.
    A value of ``"Dark"`` means Dark Mode is on; any other result (including
    a missing key) means Light Mode.

    Returns:
        ``True`` if Dark Mode is active, ``False`` otherwise.
    """
    try:
        out = subprocess.check_output(
            ["defaults", "read", "-g", "AppleInterfaceStyle"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        ).strip()
        return out.lower() == "dark"
    except subprocess.CalledProcessError:
        # Key doesn't exist → Light Mode
        return False
    except Exception as exc:
        logger.error("is_dark_mode failed: %s", exc)
        return False


if __name__ == "__main__":
    print("── Running apps ────────────────────────────────")
    apps = get_running_apps()
    print(f"  {len(apps)} apps: {apps[:6]}{'...' if len(apps) > 6 else ''}")

    print("\n── is_app_installed ────────────────────────────")
    for name in ("Safari", "Calculator", "NonExistentApp123"):
        print(f"  {name}: {is_app_installed(name)}")

    print("\n── System stats ────────────────────────────────")
    stats = get_system_stats()
    for k, v in stats.items():
        print(f"  {k}: {v}")

    print("\n── Dark Mode ───────────────────────────────────")
    print(f"  Dark Mode active: {is_dark_mode()}")

    print("\nsystem_sensor smoke test done.")
