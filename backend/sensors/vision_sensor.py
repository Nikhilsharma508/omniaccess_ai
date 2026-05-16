"""
Vision sensor — screenshot capture + Ollama vision model fallback.

Used when the AX tree returns too few elements (e.g. Canvas-based or
Electron apps).  Captures a screenshot via Quartz (with ``mss`` as a
faster fallback), sends it alongside the ``vision.j2`` prompt to the
multimodal Ollama model, and parses the response into ``UIElement``
objects with estimated bounding boxes.
"""

from __future__ import annotations

import io
import json
import logging
from typing import Any

from backend.config.settings import get_settings
from backend.models import ScreenSource, ScreenState, UIElement

logger = logging.getLogger(__name__)


def _capture_screenshot_quartz() -> bytes | None:
    """Capture a full-desktop screenshot using ``Quartz.CGWindowListCreateImage``.

    Returns:
        JPEG bytes, or ``None`` if Quartz is unavailable or returns an
        empty image.
    """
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
            0,  # all windows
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
    """Capture a screenshot using ``mss`` as a fallback.

    Returns:
        JPEG bytes, or ``None`` on failure.
    """
    try:
        import mss  # type: ignore[import-untyped]
        from PIL import Image  # mss returns raw pixels; convert to JPEG

        with mss.mss() as sct:
            monitor = sct.monitors[0]  # full virtual screen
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
    """Capture a screenshot, preferring Quartz, falling back to ``mss``.

    Returns:
        JPEG bytes of the current screen.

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


def _parse_vision_response(raw: str) -> list[UIElement]:
    """Parse the vision model's JSON response into ``UIElement`` objects.

    Args:
        raw: Raw LLM response text (expected to be a JSON array).

    Returns:
        A list of ``UIElement`` objects (coordinates only, no ``ax_ref``).
    """
    # Strip markdown fences if the model adds them despite instructions
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        lines = [l for l in lines if not l.strip().startswith("```")]
        cleaned = "\n".join(lines)

    try:
        items = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        logger.error("Vision model returned invalid JSON: %s", exc)
        return []

    if not isinstance(items, list):
        logger.error("Vision model did not return a JSON array")
        return []

    elements: list[UIElement] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            elements.append(
                UIElement(
                    label=str(item.get("label", "")),
                    role=str(item.get("role", "unknown")),
                    x=float(item.get("x", 0)),
                    y=float(item.get("y", 0)),
                    width=float(item.get("width", 0)),
                    height=float(item.get("height", 0)),
                    enabled=True,
                    ax_ref=None,
                )
            )
        except (TypeError, ValueError) as exc:
            logger.warning("Skipping malformed vision element: %s", exc)

    return elements


def capture_vision_state(app_name: str = "", window_title: str = "") -> ScreenState:
    """Capture the screen via screenshot + vision model analysis.

    Takes a screenshot, sends it with the ``vision.j2`` prompt to the
    Ollama vision model, and parses the result into a ``ScreenState``.

    Args:
        app_name: Name of the frontmost application (for prompt context).
        window_title: Title of the frontmost window.

    Returns:
        A ``ScreenState`` with ``source=ScreenSource.VISION``.
    """
    import base64

    from jinja2 import Environment, FileSystemLoader
    from langchain_ollama import OllamaLLM  # type: ignore[import-untyped]

    settings = get_settings()

    # ── Capture screenshot ────────────────────────────────────────
    screenshot_bytes = capture_screenshot()

    # ── Render prompt ─────────────────────────────────────────────
    env = Environment(
        loader=FileSystemLoader(str(settings.prompts_dir)),
        autoescape=False,
    )
    template = env.get_template("vision.j2")
    prompt_text = template.render(
        app_name=app_name,
        window_title=window_title,
    )

    # ── Call vision model ─────────────────────────────────────────
    llm = OllamaLLM(
        model=settings.ollama_vision_model,
        base_url=settings.ollama_base_url,
    )

    # Encode screenshot for the multimodal model
    b64_image = base64.b64encode(screenshot_bytes).decode("utf-8")

    logger.debug("Sending screenshot to vision model: %s", settings.ollama_vision_model)
    raw_response = llm.invoke(
        prompt_text,
        images=[b64_image],
    )
    logger.debug("Vision model response length: %d chars", len(raw_response))

    # ── Parse response ────────────────────────────────────────────
    elements = _parse_vision_response(raw_response)
    logger.info(
        "Vision fallback detected %d elements for %s",
        len(elements),
        app_name,
    )

    return ScreenState(
        app_name=app_name,
        window_title=window_title,
        elements=elements,
        screenshot_bytes=screenshot_bytes,
        source=ScreenSource.VISION,
    )
