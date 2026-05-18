"""
Vision sensor — screenshot capture only.

Captures full-desktop screenshots via Quartz (preferred) or mss (fallback).
Returns JPEG bytes. No LLM analysis.
"""

from __future__ import annotations

import io
import logging

logger = logging.getLogger(__name__)


def _capture_screenshot_quartz() -> bytes | None:
    """Capture a full-desktop screenshot using Quartz."""
    try:
        from Quartz import (  # type: ignore[import-untyped]
            CGRectInfinite,
            CGWindowListCreateImage,
            kCGWindowImageDefault,
            kCGWindowListOptionOnScreenOnly,
        )
        from AppKit import (  # type: ignore[import-untyped]
            NSBitmapImageRep,
            NSJPEGFileType,
        )

        cg_image = CGWindowListCreateImage(
            CGRectInfinite,
            kCGWindowListOptionOnScreenOnly,
            0,
            kCGWindowImageDefault,
        )
        if cg_image is None:
            logger.warning("Quartz returned None for screenshot")
            return None

        bitmap = NSBitmapImageRep.alloc().initWithCGImage_(cg_image)
        jpeg_data = bitmap.representationUsingType_properties_(
            NSJPEGFileType,
            {b"NSImageCompressionFactor": 0.7},
        )
        if jpeg_data is None:
            return None

        return bytes(jpeg_data)

    except ImportError:
        logger.debug("Quartz not available for screenshot capture")
        return None
    except Exception as exc:
        logger.warning("Quartz screenshot failed: %s", exc)
        return None


def _capture_screenshot_mss() -> bytes | None:
    """Capture a screenshot using mss as a fallback."""
    try:
        import mss  # type: ignore[import-untyped]
        from PIL import Image

        with mss.mss() as sct:
            monitor = sct.monitors[0]
            raw = sct.grab(monitor)

            img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=70)
            return buf.getvalue()

    except ImportError:
        logger.debug("mss or Pillow not available for screenshot capture")
        return None
    except Exception as exc:
        logger.warning("mss screenshot failed: %s", exc)
        return None


def capture_screenshot() -> bytes:
    """Capture a screenshot. Tries Quartz first, then mss.

    Returns JPEG bytes.

    Raises:
        RuntimeError: If both capture methods fail.
    """
    data = _capture_screenshot_quartz()
    if data:
        logger.debug("Screenshot captured via Quartz (%d bytes)", len(data))
        return data

    data = _capture_screenshot_mss()
    if data:
        logger.debug("Screenshot captured via mss (%d bytes)", len(data))
        return data

    raise RuntimeError(
        "Failed to capture screenshot — both Quartz and mss are unavailable."
    )
