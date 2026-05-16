"""
Shared Pydantic v2 data contracts for the macOS AI Accessibility Assistant.

Every component in the backend imports models from this single file.
No local model redefinitions are permitted elsewhere.
All inter-component data shapes are defined here to ensure consistency
and enable clean JSON serialisation across WebSocket, REST, and storage layers.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


# ──────────────────────────────────────────────────────────────────────
# 5.1  UI Element
# ──────────────────────────────────────────────────────────────────────

class UIElement(BaseModel):
    """A single interactive element on screen.

    Produced by the screen sensor (AX tree) or the vision fallback.
    The ``ax_ref`` field stores the raw ``AXUIElement`` handle and is
    excluded from JSON serialisation because it is an opaque Objective-C
    object that cannot survive a round-trip.
    """

    id: str = Field(
        default_factory=lambda: uuid.uuid4().hex[:12],
        description="Unique identifier for this element instance.",
    )
    label: str = Field(
        default="",
        description="Human-readable label (AXTitle / AXDescription).",
    )
    role: str = Field(
        default="",
        description="UI role — button, textField, menu, checkbox, etc.",
    )
    x: float = Field(default=0.0, description="Bounding-box origin X.")
    y: float = Field(default=0.0, description="Bounding-box origin Y.")
    width: float = Field(default=0.0, description="Bounding-box width.")
    height: float = Field(default=0.0, description="Bounding-box height.")
    enabled: bool = Field(
        default=True,
        description="Whether the element is currently enabled / interactable.",
    )
    ax_ref: Any = Field(
        default=None,
        exclude=True,
        description="Opaque AXUIElement reference — never serialised.",
    )

    model_config = {"arbitrary_types_allowed": True}


# ──────────────────────────────────────────────────────────────────────
# 5.2  Screen State
# ──────────────────────────────────────────────────────────────────────

class ScreenSource(str, enum.Enum):
    """How the screen state was obtained."""

    AX = "ax"
    VISION = "vision"


class ScreenState(BaseModel):
    """Snapshot of the current screen.

    Produced by ``screen_sensor.py`` (source=ax) or
    ``vision_sensor.py`` (source=vision).
    """

    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="When this snapshot was captured (UTC).",
    )
    app_name: str = Field(
        default="",
        description="Bundle name of the frontmost application.",
    )
    window_title: str = Field(
        default="",
        description="Title of the frontmost window.",
    )
    elements: list[UIElement] = Field(
        default_factory=list,
        description="Interactive UI elements visible on screen.",
    )
    screenshot_bytes: bytes | None = Field(
        default=None,
        exclude=True,
        description="Raw JPEG screenshot bytes (excluded from JSON).",
    )
    source: ScreenSource = Field(
        default=ScreenSource.AX,
        description="Whether the state came from AX parsing or vision.",
    )

    model_config = {"arbitrary_types_allowed": True}


# ──────────────────────────────────────────────────────────────────────
# 5.3  Action
# ──────────────────────────────────────────────────────────────────────

class Action(BaseModel):
    """A single step in an execution plan.

    ``tool`` must match a registered LangGraph tool name.
    ``args`` is the keyword-argument dict passed to that tool.
    """

    tool: str = Field(
        ...,
        description="Name of the tool to call (must match a registered tool).",
    )
    args: dict[str, Any] = Field(
        default_factory=dict,
        description="Arguments to pass to the tool.",
    )
    description: str = Field(
        default="",
        description="Human-readable explanation of this step (shown in progress updates).",
    )


# ──────────────────────────────────────────────────────────────────────
# 5.4  Plan
# ──────────────────────────────────────────────────────────────────────

class Plan(BaseModel):
    """Sequence of ``Action`` objects produced by the planner.

    Also carries debugging metadata and a plain-English summary.
    """

    steps: list[Action] = Field(
        default_factory=list,
        description="Ordered actions to execute.",
    )
    summary: str = Field(
        default="",
        description="Plain-English summary of what this plan will do.",
    )
    raw_llm_response: str = Field(
        default="",
        description="Raw text returned by the LLM (for debugging).",
    )
    session_id: str = Field(
        default="",
        description="Session this plan belongs to.",
    )


# ──────────────────────────────────────────────────────────────────────
# 5.5  Action Result
# ──────────────────────────────────────────────────────────────────────

class ActionResult(BaseModel):
    """Outcome of executing a single ``Action``."""

    success: bool = Field(
        ...,
        description="Whether the action completed successfully.",
    )
    action: Action = Field(
        ...,
        description="The action that was attempted.",
    )
    message: str = Field(
        default="",
        description="Human-readable outcome message.",
    )
    screen_state_after: ScreenState | None = Field(
        default=None,
        description="Screen state captured after the action (optional).",
    )


# ──────────────────────────────────────────────────────────────────────
# 5.6  Agent State  (LangGraph typed dict)
# ──────────────────────────────────────────────────────────────────────

class AgentState(BaseModel):
    """Typed state passed between LangGraph nodes in ``workflow.py``.

    This is converted to/from a ``TypedDict`` at the workflow boundary;
    Pydantic is used here for validation and documentation.
    """

    transcript: str = Field(
        default="",
        description="The original spoken command text.",
    )
    plan: Plan | None = Field(
        default=None,
        description="The current execution plan (None before planning).",
    )
    screen_state: ScreenState | None = Field(
        default=None,
        description="Most recent screen snapshot (None before sensing).",
    )
    current_step_index: int = Field(
        default=0,
        description="Index of the step currently being executed.",
    )
    results: list[ActionResult] = Field(
        default_factory=list,
        description="Accumulated results from executed steps.",
    )
    session_id: str = Field(
        default_factory=lambda: uuid.uuid4().hex,
        description="Unique session identifier.",
    )
    error: str = Field(
        default="",
        description="Error message if something went wrong.",
    )
    stop_requested: bool = Field(
        default=False,
        description="Flag set by /stop endpoint for graceful shutdown.",
    )
    rag_context: dict[str, Any] = Field(
        default_factory=dict,
        description="Retrieved RAG context injected before planning.",
    )
    retry_count: int = Field(
        default=0,
        description="Number of retries for the current step.",
    )


# ──────────────────────────────────────────────────────────────────────
# 5.7  WebSocket Event
# ──────────────────────────────────────────────────────────────────────

class EventType(str, enum.Enum):
    """All possible WebSocket event types."""

    LISTENING = "LISTENING"
    TRANSCRIBED = "TRANSCRIBED"
    PLANNING = "PLANNING"
    STEP_START = "STEP_START"
    STEP_DONE = "STEP_DONE"
    STEP_FAILED = "STEP_FAILED"
    DONE = "DONE"
    ERROR = "ERROR"


class WebSocketEvent(BaseModel):
    """Typed event sent to the frontend over WebSocket.

    The ``type`` discriminator tells the frontend which UI update to perform.
    Additional fields are present depending on the event type.
    """

    type: EventType = Field(
        ...,
        description="Discriminator for the event kind.",
    )
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="When this event was created (ISO 8601 UTC).",
    )
    session_id: str = Field(
        default="",
        description="Session this event belongs to.",
    )
    message: str = Field(
        default="",
        description="Human-readable description of what happened.",
    )

    # ── Optional fields (present on certain event types) ──────────
    step_index: int | None = Field(
        default=None,
        description="Current step index (STEP_START / STEP_DONE / STEP_FAILED).",
    )
    step_total: int | None = Field(
        default=None,
        description="Total number of steps in the plan.",
    )
    tool_name: str | None = Field(
        default=None,
        description="Tool being executed (STEP_START / STEP_DONE / STEP_FAILED).",
    )
    transcript: str | None = Field(
        default=None,
        description="Recognised speech text (TRANSCRIBED).",
    )
    error_detail: str | None = Field(
        default=None,
        description="Stack trace or error info (ERROR).",
    )


# ──────────────────────────────────────────────────────────────────────
# RAG retrieval result
# ──────────────────────────────────────────────────────────────────────

class PastPlan(BaseModel):
    """A previously successful plan retrieved from ChromaDB."""

    transcript: str = Field(default="", description="What the user asked.")
    plan_json: str = Field(default="", description="Serialised plan steps.")
    app_name: str = Field(default="", description="Frontmost app at the time.")
    similarity: float = Field(default=0.0, description="Cosine similarity score.")


class RetrievalResult(BaseModel):
    """Structured result from the RAG retriever.

    Injected into the planner's Jinja2 template context.
    """

    past_plans: list[PastPlan] = Field(
        default_factory=list,
        description="Top-k semantically similar past plans.",
    )
    known_ui_elements: list[UIElement] = Field(
        default_factory=list,
        description="Previously observed UI elements for the current app.",
    )
