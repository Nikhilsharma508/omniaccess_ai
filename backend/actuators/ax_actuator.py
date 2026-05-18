"""
AX actuator — interacts with UI elements via macOS Accessibility APIs.

Capabilities:
  - Press (click) an AX element.
  - Set the value of an AX text field.
  - Show the context menu for an AX element.

Requires an AX reference (ax_ref) obtained from the screen sensor.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class AXActionError(Exception):
    """Raised when an AX action fails."""


class MissingAXRefError(AXActionError):
    """Raised when the element has no AX reference."""


def _ensure_ax_ref(element: dict) -> Any:
    """Extract and validate the AX reference from an element dict.

    Raises MissingAXRefError if no ax_ref is present.
    """
    ax_ref = element.get("ax_ref") if isinstance(element, dict) else getattr(element, "ax_ref", None)
    if ax_ref is None:
        raise MissingAXRefError(
            f"Element '{element.get('label', '?')}' has no AX reference — "
            f"cannot perform AX action."
        )
    return ax_ref


def press(element: dict) -> None:
    """Perform the AXPress action on an element (equivalent to a click).

    Raises:
        MissingAXRefError: If the element has no ax_ref.
        AXActionError: If the AXPress action fails.
    """
    ax_ref = _ensure_ax_ref(element)

    try:
        from ApplicationServices import (  # type: ignore[import-untyped]
            AXUIElementPerformAction,
        )
    except ImportError as exc:
        raise AXActionError("pyobjc not available") from exc

    err = AXUIElementPerformAction(ax_ref, "AXPress")
    if err != 0:
        raise AXActionError(
            f"AXPress failed for '{element.get('label', '?')}' (error code {err})"
        )

    logger.info("AX pressed: '%s'", element.get("label", "?"))


def set_value(element: dict, value: str) -> None:
    """Set the AXValue attribute (for text fields / text areas).

    Raises:
        MissingAXRefError: If the element has no ax_ref.
        AXActionError: If setting the value fails.
    """
    ax_ref = _ensure_ax_ref(element)

    try:
        from ApplicationServices import (  # type: ignore[import-untyped]
            AXUIElementSetAttributeValue,
        )
    except ImportError as exc:
        raise AXActionError("pyobjc not available") from exc

    err = AXUIElementSetAttributeValue(ax_ref, "AXValue", value)
    if err != 0:
        raise AXActionError(
            f"AXSetValue failed for '{element.get('label', '?')}' (error code {err})"
        )

    logger.info("AX setValue: '%s' → '%s'", element.get("label", "?"), value[:50])


def show_menu(element: dict) -> None:
    """Perform AXShowMenu action (right-click context menu).

    Raises:
        MissingAXRefError: If the element has no ax_ref.
        AXActionError: If the action fails.
    """
    ax_ref = _ensure_ax_ref(element)

    try:
        from ApplicationServices import (  # type: ignore[import-untyped]
            AXUIElementPerformAction,
        )
    except ImportError as exc:
        raise AXActionError("pyobjc not available") from exc

    err = AXUIElementPerformAction(ax_ref, "AXShowMenu")
    if err != 0:
        raise AXActionError(
            f"AXShowMenu failed for '{element.get('label', '?')}' (error code {err})"
        )

    logger.info("AX showMenu: '%s'", element.get("label", "?"))
