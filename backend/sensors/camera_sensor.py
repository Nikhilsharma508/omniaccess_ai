"""
Camera sensor — captures images and video from the Mac webcam.

⚠️  PLACEHOLDER MODULE — functions are not yet implemented.

Planned capabilities:
  - capture_photo:  Take a still image from the default camera.
  - record_video:   Record a video clip of a given duration.
  - list_cameras:   Enumerate available camera devices.

Dependencies (to install when implementing):
  - OpenCV (``pip install opencv-python``) for webcam access, or
  - AVFoundation via pyobjc-framework-AVFoundation for native macOS capture.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def capture_photo(output_path: str | None = None) -> bytes:
    """Capture a still image from the default camera.

    Args:
        output_path: If provided, also write the JPEG to this file path.

    Returns:
        JPEG image data as bytes.

    Raises:
        NotImplementedError: Always — this function is not yet implemented.
    """
    raise NotImplementedError("camera_sensor.capture_photo is not yet implemented")


def record_video(duration: float, output_path: str) -> str:
    """Record a video clip from the default camera.

    Args:
        duration:    Recording length in seconds.
        output_path: Destination file path (e.g. ``"/tmp/clip.mp4"``).

    Returns:
        Absolute path to the saved video file.

    Raises:
        NotImplementedError: Always — this function is not yet implemented.
    """
    raise NotImplementedError("camera_sensor.record_video is not yet implemented")


def list_cameras() -> list[str]:
    """List available camera device names on this machine.

    Returns:
        List of device name strings.

    Raises:
        NotImplementedError: Always — this function is not yet implemented.
    """
    raise NotImplementedError("camera_sensor.list_cameras is not yet implemented")


if __name__ == "__main__":
    print("camera_sensor — PLACEHOLDER")
    print("Functions defined (not yet implemented):")
    for fn in [capture_photo, record_video, list_cameras]:
        try:
            fn() if fn is list_cameras else fn(0.0, "") if fn is record_video else fn()
        except NotImplementedError as e:
            print(f"  {fn.__name__}: {e}")
        except TypeError:
            try:
                fn(0.0, "")
            except NotImplementedError as e:
                print(f"  {fn.__name__}: {e}")
    print("camera_sensor placeholder check done.")
