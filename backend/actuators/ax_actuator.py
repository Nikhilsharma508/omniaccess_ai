"""
AX Actuator — performs GUI actions via the macOS Accessibility API.

Uses ``AXUIElementPerformAction`` with the appropriate AX action constants
(e.g. ``kAXPressAction``, ``kAXShowMenuAction``).  For text fields,
sets ``AXValue`` directly rather than simulating keypresses.

Never uses coordinate-based clicking. If the ``AXUIElement`` reference is
missing, raises ``MissingAXRefError`` so the caller can fall back to
``mouse_actuator.py``.
"""

from __future__ import annotations

import logging
from typing import Any

from backend.models import UIElement

logger = logging.getLogger(__name__)


class MissingAXRefError(Exception):
    """Raised when a ``UIElement`` has no ``ax_ref`` (AXUIElement handle)."""


class AXActionError(Exception):
    """Raised when an AX action fails to execute."""


def _require_ref(element: UIElement) -> Any:
    """Validate that the element carries a live AX reference.

    Args:
        element: The UI element to check.

    Returns:
        The raw ``AXUIElement`` handle.

    Raises:
        MissingAXRefError: If ``ax_ref`` is ``None``.
    """
    if element.ax_ref is None:
        raise MissingAXRefError(
            f"UIElement '{element.label}' ({element.role}) has no AX reference — "
            "use mouse_actuator as a fallback."
        )
    return element.ax_ref


def press(element: UIElement) -> bool:
    """Perform the ``kAXPressAction`` on an element (click a button, etc.).

    Args:
        element: The element to press.

    Returns:
        ``True`` on success.

    Raises:
        MissingAXRefError: If the element has no AX reference.
        AXActionError: If the AX API reports a failure.
    """
    ax_ref = _require_ref(element)
    try:
        from ApplicationServices import (  # type: ignore[import-untyped]
            AXUIElementPerformAction,
        )

        err = AXUIElementPerformAction(ax_ref, "AXPress")
        if err != 0:
            raise AXActionError(
                f"AXPress failed on '{element.label}' with error code {err}"
            )
        logger.info("AX pressed: '%s' (%s)", element.label, element.role)
        return True

    except ImportError as exc:
        logger.error("ApplicationServices not available: %s", exc)
        raise AXActionError("pyobjc ApplicationServices not installed") from exc


def show_menu(element: UIElement) -> bool:
    """Perform ``kAXShowMenuAction`` on an element (open a context menu).

    Args:
        element: The element whose menu should be shown.

    Returns:
        ``True`` on success.

    Raises:
        MissingAXRefError: If the element has no AX reference.
        AXActionError: If the action fails.
    """
    ax_ref = _require_ref(element)
    try:
        from ApplicationServices import (  # type: ignore[import-untyped]
            AXUIElementPerformAction,
        )

        err = AXUIElementPerformAction(ax_ref, "AXShowMenu")
        if err != 0:
            raise AXActionError(
                f"AXShowMenu failed on '{element.label}' with error code {err}"
            )
        logger.info("AX showed menu: '%s' (%s)", element.label, element.role)
        return True

    except ImportError as exc:
        logger.error("ApplicationServices not available: %s", exc)
        raise AXActionError("pyobjc ApplicationServices not installed") from exc


def set_value(element: UIElement, value: str) -> bool:
    """Set the ``AXValue`` of a text field directly (no keypresses).

    Args:
        element: The text field element.
        value: The string to set.

    Returns:
        ``True`` on success.

    Raises:
        MissingAXRefError: If the element has no AX reference.
        AXActionError: If the value cannot be set.
    """
    ax_ref = _require_ref(element)
    try:
        from ApplicationServices import (  # type: ignore[import-untyped]
            AXUIElementSetAttributeValue,
        )

        err = AXUIElementSetAttributeValue(ax_ref, "AXValue", value)
        if err != 0:
            raise AXActionError(
                f"Set AXValue failed on '{element.label}' with error code {err}"
            )
        logger.info(
            "AX set value on '%s': '%s'",
            element.label,
            value[:50] + ("…" if len(value) > 50 else ""),
        )
        return True

    except ImportError as exc:
        logger.error("ApplicationServices not available: %s", exc)
        raise AXActionError("pyobjc ApplicationServices not installed") from exc


def perform_action(element: UIElement, action_name: str) -> bool:
    """Perform an arbitrary named AX action on an element.

    This is a generic fallback for actions beyond press/showMenu.

    Args:
        element: The target element.
        action_name: The AX action constant (e.g. ``"AXRaise"``).

    Returns:
        ``True`` on success.

    Raises:
        MissingAXRefError: If the element has no AX reference.
        AXActionError: If the action fails.
    """
    ax_ref = _require_ref(element)
    try:
        from ApplicationServices import (  # type: ignore[import-untyped]
            AXUIElementPerformAction,
        )

        err = AXUIElementPerformAction(ax_ref, action_name)
        if err != 0:
            raise AXActionError(
                f"AX action '{action_name}' failed on '{element.label}' "
                f"with error code {err}"
            )
        logger.info(
            "AX action '%s' on '%s' (%s)",
            action_name,
            element.label,
            element.role,
        )
        return True

    except ImportError as exc:
        logger.error("ApplicationServices not available: %s", exc)
        raise AXActionError("pyobjc ApplicationServices not installed") from exc
