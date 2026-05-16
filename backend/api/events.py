"""
WebSocket event models — typed events sent to the frontend.

All events share a common base shape (``type``, ``timestamp``,
``session_id``, ``message``) and some event types carry extra fields.
The frontend can rely on these shapes being stable.

Event types are discriminated by the ``type`` enum, which maps to:
``LISTENING``, ``TRANSCRIBED``, ``PLANNING``, ``STEP_START``,
``STEP_DONE``, ``STEP_FAILED``, ``DONE``, ``ERROR``.
"""

from __future__ import annotations

from backend.models import EventType, WebSocketEvent


def listening_event(session_id: str) -> WebSocketEvent:
    """Create a ``LISTENING`` event — assistant is waiting for voice input.

    Args:
        session_id: Current session ID.

    Returns:
        A ``WebSocketEvent`` ready to broadcast.
    """
    return WebSocketEvent(
        type=EventType.LISTENING,
        session_id=session_id,
        message="Listening for voice command…",
    )


def transcribed_event(session_id: str, transcript: str) -> WebSocketEvent:
    """Create a ``TRANSCRIBED`` event — speech has been recognised.

    Args:
        session_id: Current session ID.
        transcript: The recognised text.

    Returns:
        A ``WebSocketEvent`` with the transcript attached.
    """
    return WebSocketEvent(
        type=EventType.TRANSCRIBED,
        session_id=session_id,
        message=f"Heard: \"{transcript}\"",
        transcript=transcript,
    )


def planning_event(session_id: str, summary: str) -> WebSocketEvent:
    """Create a ``PLANNING`` event — LLM is building an action plan.

    Args:
        session_id: Current session ID.
        summary: Plain-English summary of the plan.

    Returns:
        A ``WebSocketEvent``.
    """
    return WebSocketEvent(
        type=EventType.PLANNING,
        session_id=session_id,
        message=summary,
    )


def step_start_event(
    session_id: str,
    step_index: int,
    step_total: int,
    tool_name: str,
    description: str,
) -> WebSocketEvent:
    """Create a ``STEP_START`` event — a step is about to execute.

    Args:
        session_id: Current session ID.
        step_index: Zero-based step index.
        step_total: Total steps in the plan.
        tool_name: Name of the tool being called.
        description: Human-readable step description.

    Returns:
        A ``WebSocketEvent`` with step metadata.
    """
    return WebSocketEvent(
        type=EventType.STEP_START,
        session_id=session_id,
        message=description or f"Executing {tool_name}…",
        step_index=step_index,
        step_total=step_total,
        tool_name=tool_name,
    )


def step_done_event(
    session_id: str,
    step_index: int,
    step_total: int,
    tool_name: str,
    message: str,
) -> WebSocketEvent:
    """Create a ``STEP_DONE`` event — a step completed successfully.

    Args:
        session_id: Current session ID.
        step_index: Zero-based step index.
        step_total: Total steps in the plan.
        tool_name: Name of the tool that ran.
        message: Outcome message.

    Returns:
        A ``WebSocketEvent``.
    """
    return WebSocketEvent(
        type=EventType.STEP_DONE,
        session_id=session_id,
        message=message,
        step_index=step_index,
        step_total=step_total,
        tool_name=tool_name,
    )


def step_failed_event(
    session_id: str,
    step_index: int,
    step_total: int,
    tool_name: str,
    message: str,
) -> WebSocketEvent:
    """Create a ``STEP_FAILED`` event — a step failed to execute.

    Args:
        session_id: Current session ID.
        step_index: Zero-based step index.
        step_total: Total steps in the plan.
        tool_name: Name of the tool that failed.
        message: Failure description.

    Returns:
        A ``WebSocketEvent``.
    """
    return WebSocketEvent(
        type=EventType.STEP_FAILED,
        session_id=session_id,
        message=message,
        step_index=step_index,
        step_total=step_total,
        tool_name=tool_name,
    )


def done_event(session_id: str, summary: str) -> WebSocketEvent:
    """Create a ``DONE`` event — the entire plan completed.

    Args:
        session_id: Current session ID.
        summary: Plain-English summary of what was accomplished.

    Returns:
        A ``WebSocketEvent``.
    """
    return WebSocketEvent(
        type=EventType.DONE,
        session_id=session_id,
        message=summary,
    )


def error_event(
    session_id: str,
    message: str,
    error_detail: str = "",
) -> WebSocketEvent:
    """Create an ``ERROR`` event — something went wrong.

    Args:
        session_id: Current session ID.
        message: User-facing error message.
        error_detail: Stack trace or detailed info (redacted at INFO level).

    Returns:
        A ``WebSocketEvent`` with optional error detail.
    """
    return WebSocketEvent(
        type=EventType.ERROR,
        session_id=session_id,
        message=message,
        error_detail=error_detail or None,
    )
