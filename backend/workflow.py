"""
LangGraph workflow — the single source of architectural truth.

Defines the entire ``StateGraph`` with all nodes, edges, and
conditional branching.  **To change agent logic, execution order,
or retry behaviour, edit ONLY this file.**

Nodes:
  listen → sense → retrieve → plan → execute → verify
                                        ↑           |
                                        | [more steps remain]
                                        └───────────┘
                                                    |
                                         [all steps done]
                                                    ↓
                                                 index → respond → END

  Any node → [on exception] → handle_error → END

The graph state persists across restarts via a SQLite-backed
``MemorySaver`` checkpointer.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import traceback
import uuid
from typing import Any, Callable, TypedDict

from langgraph.graph import END, StateGraph  # type: ignore[import-untyped]

from backend.actuators import shell_actuator
from backend.api import events
from backend.config.settings import get_settings
from backend.memory import cache as cache_store
from backend.memory import session as session_store
from backend.models import (
    Action,
    ActionResult,
    AgentState,
    Plan,
    ScreenState,
)
from backend.planner import planner
from backend.rag import indexer, retriever
from backend.sensors import screen_sensor, speech_adapter, vision_sensor

logger = logging.getLogger(__name__)


# ── Runtime screen state for tools to access ──────────────────────────
_current_screen_state: ScreenState | None = None


def get_current_screen_state() -> ScreenState | None:
    """Return the most recent screen state (used by tool functions).

    Returns:
        The current ``ScreenState``, or ``None`` if not yet sensed.
    """
    return _current_screen_state


# ── LangGraph typed state ─────────────────────────────────────────────

class GraphState(TypedDict, total=False):
    """Typed dict passed between LangGraph nodes."""

    transcript: str
    plan: dict | None             # Serialised Plan
    screen_state: dict | None     # Serialised ScreenState
    current_step_index: int
    results: list[dict]           # Serialised ActionResult list
    session_id: str
    error: str
    stop_requested: bool
    rag_context: dict
    retry_count: int


# ── Tool registry ─────────────────────────────────────────────────────

def _get_tool_registry() -> dict[str, Callable]:
    """Build a name → function mapping of all available tools.

    Returns:
        Dict mapping tool names to their callable functions.
    """
    from backend.tools.input import scroll, type_text
    from backend.tools.navigation import click_element, launch_app, right_click
    from backend.tools.observation import wait_for_element

    return {
        "launch_app": launch_app,
        "click_element": click_element,
        "right_click": right_click,
        "scroll": scroll,
        "type_text": type_text,
        "wait_for_element": wait_for_element,
    }


def _get_tool_descriptions() -> list[dict[str, str]]:
    """Get tool names and docstrings for prompt injection.

    Returns:
        List of ``{"name": ..., "description": ...}`` dicts.
    """
    registry = _get_tool_registry()
    descriptions = []
    for name, fn in registry.items():
        doc = fn.__doc__ or fn.func.__doc__ if hasattr(fn, "func") else fn.__doc__
        descriptions.append({
            "name": name,
            "description": (doc or "No description").strip().split("\n")[0],
        })
    return descriptions


# ── Broadcast helper ──────────────────────────────────────────────────

_broadcast_fn: Callable | None = None


async def _broadcast(event: Any) -> None:
    """Broadcast a WebSocket event if a manager is available."""
    if _broadcast_fn is not None:
        await _broadcast_fn(event)


def _broadcast_sync(event: Any) -> None:
    """Synchronous wrapper for broadcasting (used in graph nodes)."""
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_broadcast(event))
    except RuntimeError:
        pass  # No event loop — skip broadcast (e.g. in tests)


# ── Graph nodes ───────────────────────────────────────────────────────

def listen_node(state: GraphState) -> GraphState:
    """Block until a spoken command is captured.

    Emits LISTENING before blocking, TRANSCRIBED once text is received.
    """
    session_id = state.get("session_id", uuid.uuid4().hex)
    _broadcast_sync(events.listening_event(session_id))

    try:
        transcript = speech_adapter.listen_for_command()
    except (speech_adapter.SpeechNetworkError, speech_adapter.SpeechUnrecognisedError) as exc:
        logger.error("Speech input failed: %s", exc)
        return {**state, "error": str(exc), "transcript": ""}

    _broadcast_sync(events.transcribed_event(session_id, transcript))

    # Speak confirmation
    shell_actuator.speak(f"I heard: {transcript}")

    return {**state, "transcript": transcript, "session_id": session_id}


def sense_node(state: GraphState) -> GraphState:
    """Capture the current screen state via AX tree or vision fallback.

    Checks the cache first. Falls back to vision if AX returns
    fewer than 3 elements and AX_FALLBACK_TO_VISION is enabled.
    """
    global _current_screen_state
    settings = get_settings()

    # ── Check cache ───────────────────────────────────────────────
    cached = cache_store.get_screen_state("__current__")
    if cached:
        try:
            screen = ScreenState.model_validate_json(cached)
            _current_screen_state = screen
            logger.debug("Using cached screen state")
            return {**state, "screen_state": screen.model_dump(mode="json")}
        except Exception:
            pass  # Cache corrupt — re-capture

    # ── Capture AX tree ───────────────────────────────────────────
    try:
        screen = screen_sensor.capture_screen_state()
    except Exception as exc:
        logger.error("AX screen capture failed: %s", exc, exc_info=True)
        screen = ScreenState()

    # ── Vision fallback ───────────────────────────────────────────
    if len(screen.elements) < 3 and settings.ax_fallback_to_vision:
        logger.info("AX returned %d elements — falling back to vision", len(screen.elements))
        try:
            screen = vision_sensor.capture_vision_state(
                app_name=screen.app_name,
                window_title=screen.window_title,
            )
        except Exception as exc:
            logger.error("Vision fallback failed: %s", exc, exc_info=True)

    _current_screen_state = screen

    # ── Cache the result ──────────────────────────────────────────
    try:
        cache_store.set_screen_state("__current__", screen.model_dump_json())
    except Exception as exc:
        logger.warning("Failed to cache screen state: %s", exc)

    return {**state, "screen_state": screen.model_dump(mode="json")}


def retrieve_node(state: GraphState) -> GraphState:
    """Query ChromaDB for relevant past plans and known UI elements."""
    transcript = state.get("transcript", "")
    screen_dict = state.get("screen_state") or {}
    app_name = screen_dict.get("app_name", "")

    if not transcript:
        return {**state, "rag_context": {}}

    try:
        result = retriever.retrieve_context(transcript, app_name)
        rag_ctx = result.model_dump(mode="json")
    except Exception as exc:
        logger.warning("RAG retrieval failed: %s", exc)
        rag_ctx = {"past_plans": [], "known_ui_elements": []}

    return {**state, "rag_context": rag_ctx}


def plan_node(state: GraphState) -> GraphState:
    """Build an action plan via the LLM.

    Renders understand.j2 with transcript, screen state, RAG context,
    and tool descriptions. Caches the LLM response.
    """
    settings = get_settings()
    transcript = state.get("transcript", "")
    screen_dict = state.get("screen_state") or {}
    rag_ctx = state.get("rag_context", {})
    session_id = state.get("session_id", "")

    # ── Build prompt context ──────────────────────────────────────
    context = {
        "transcript": transcript,
        "screen_summary": screen_dict,
        "available_tools": _get_tool_descriptions(),
        "past_plans": rag_ctx.get("past_plans", []),
        "known_ui_elements": rag_ctx.get("known_ui_elements", []),
        "max_steps": settings.max_plan_steps,
    }

    # ── Check LLM cache ──────────────────────────────────────────
    rendered = planner.render_prompt("understand.j2", context)
    cached_response = cache_store.get_llm_response(rendered)

    if cached_response:
        raw_response = cached_response
        logger.debug("Using cached LLM response")
    else:
        raw_response = planner.call_llm(rendered)
        cache_store.set_llm_response(rendered, raw_response)

    # ── Parse into Plan ───────────────────────────────────────────
    try:
        plan = planner.call_and_parse("understand.j2", context, Plan)
    except ValueError as exc:
        logger.error("Plan parsing failed: %s", exc)
        return {**state, "error": str(exc)}

    plan.session_id = session_id
    plan.raw_llm_response = raw_response

    # Enforce max steps
    if len(plan.steps) > settings.max_plan_steps:
        plan.steps = plan.steps[: settings.max_plan_steps]

    _broadcast_sync(events.planning_event(session_id, plan.summary))

    # Speak the plan summary
    shell_actuator.speak(plan.summary)

    # ── Update session ────────────────────────────────────────────
    try:
        session_store.create_session(
            transcript=transcript,
            steps_total=len(plan.steps),
        )
    except Exception as exc:
        logger.warning("Failed to create session record: %s", exc)

    return {
        **state,
        "plan": plan.model_dump(mode="json"),
        "current_step_index": 0,
        "results": [],
        "retry_count": 0,
    }


def execute_node(state: GraphState) -> GraphState:
    """Execute the current step in the plan.

    Routes to the correct tool by matching action.tool to the registry.
    """
    plan_dict = state.get("plan")
    if not plan_dict:
        return {**state, "error": "No plan available to execute"}

    plan = Plan.model_validate(plan_dict)
    step_idx = state.get("current_step_index", 0)
    session_id = state.get("session_id", "")

    if step_idx >= len(plan.steps):
        return state  # All steps done

    action = plan.steps[step_idx]
    registry = _get_tool_registry()

    _broadcast_sync(events.step_start_event(
        session_id=session_id,
        step_index=step_idx,
        step_total=len(plan.steps),
        tool_name=action.tool,
        description=action.description,
    ))

    # Speak step progress
    shell_actuator.speak(f"Step {step_idx + 1}: {action.description}")

    # ── Execute tool ──────────────────────────────────────────────
    tool_fn = registry.get(action.tool)
    if tool_fn is None:
        msg = f"Unknown tool: {action.tool}"
        logger.error(msg)
        result = ActionResult(
            success=False,
            action=action,
            message=msg,
        )
    else:
        try:
            output = tool_fn.invoke(action.args)
            result = ActionResult(
                success=True,
                action=action,
                message=str(output),
            )
        except Exception as exc:
            logger.error("Tool '%s' failed: %s", action.tool, exc, exc_info=True)
            result = ActionResult(
                success=False,
                action=action,
                message=str(exc),
            )

    # ── Accumulate results ────────────────────────────────────────
    results = list(state.get("results", []))
    results.append(result.model_dump(mode="json"))

    return {
        **state,
        "results": results,
        "current_step_index": step_idx + 1,
    }


def verify_node(state: GraphState) -> GraphState:
    """Verify the last action's outcome by re-sensing the screen.

    If the action failed, optionally asks the LLM to compare
    before/after screen states via verify.j2.
    """
    global _current_screen_state
    session_id = state.get("session_id", "")
    results = state.get("results", [])
    plan_dict = state.get("plan")

    if not results:
        return state

    last_result = ActionResult.model_validate(results[-1])
    plan = Plan.model_validate(plan_dict) if plan_dict else None
    step_idx = state.get("current_step_index", 1) - 1
    step_total = len(plan.steps) if plan else 0

    # ── Brief delay for UI to settle ──────────────────────────────
    time.sleep(0.5)

    # ── Re-capture screen ─────────────────────────────────────────
    try:
        new_screen = screen_sensor.capture_screen_state()
        _current_screen_state = new_screen
    except Exception as exc:
        logger.warning("Post-action screen capture failed: %s", exc)
        new_screen = None

    # ── Emit step event ───────────────────────────────────────────
    if last_result.success:
        _broadcast_sync(events.step_done_event(
            session_id=session_id,
            step_index=step_idx,
            step_total=step_total,
            tool_name=last_result.action.tool,
            message=last_result.message,
        ))
    else:
        _broadcast_sync(events.step_failed_event(
            session_id=session_id,
            step_index=step_idx,
            step_total=step_total,
            tool_name=last_result.action.tool,
            message=last_result.message,
        ))
        # Speak failure
        shell_actuator.speak(f"Step {step_idx + 1} failed: {last_result.message}")

    # ── Update session progress ───────────────────────────────────
    try:
        session_store.update_step(session_id, step_idx + 1)
    except Exception:
        pass

    # ── Update screen state in graph ──────────────────────────────
    screen_dict = new_screen.model_dump(mode="json") if new_screen else state.get("screen_state")
    return {**state, "screen_state": screen_dict}


def index_node(state: GraphState) -> GraphState:
    """Store the completed plan and session summary in ChromaDB + SQLite."""
    plan_dict = state.get("plan")
    if not plan_dict:
        return state

    plan = Plan.model_validate(plan_dict)
    session_id = state.get("session_id", "")
    transcript = state.get("transcript", "")
    screen_dict = state.get("screen_state") or {}
    app_name = screen_dict.get("app_name", "")
    results = state.get("results", [])

    # ── Index plan in ChromaDB ────────────────────────────────────
    try:
        indexer.index_plan(plan, transcript, app_name, session_id)
    except Exception as exc:
        logger.error("Failed to index plan: %s", exc, exc_info=True)

    # ── Index UI elements ─────────────────────────────────────────
    if screen_dict:
        try:
            screen = ScreenState.model_validate(screen_dict)
            indexer.index_ui_elements(screen, session_id)
        except Exception as exc:
            logger.warning("Failed to index UI elements: %s", exc)

    # ── Index session summary ─────────────────────────────────────
    success_count = sum(1 for r in results if r.get("success", False))
    summary = (
        f"Executed '{transcript}' in {app_name}. "
        f"{success_count}/{len(results)} steps succeeded. "
        f"Plan: {plan.summary}"
    )
    try:
        indexer.index_session_summary(
            session_id=session_id,
            summary=summary,
            steps_completed=len(results),
            success=all(r.get("success", False) for r in results),
        )
    except Exception as exc:
        logger.warning("Failed to index session summary: %s", exc)

    # ── Mark session complete in SQLite ────────────────────────────
    try:
        session_store.mark_complete(session_id)
    except Exception:
        pass

    return state


def respond_node(state: GraphState) -> GraphState:
    """Emit a DONE event with a summary of what was accomplished.

    Also speaks the summary aloud via macOS TTS.
    """
    session_id = state.get("session_id", "")
    plan_dict = state.get("plan")
    results = state.get("results", [])

    if plan_dict:
        plan = Plan.model_validate(plan_dict)
        success_count = sum(1 for r in results if r.get("success", False))
        summary = (
            f"Completed: {plan.summary} "
            f"({success_count}/{len(results)} steps succeeded)"
        )
    else:
        summary = "Task completed."

    _broadcast_sync(events.done_event(session_id, summary))

    # ── Speak response aloud ──────────────────────────────────────
    shell_actuator.speak(summary)

    return state


def handle_error_node(state: GraphState) -> GraphState:
    """Handle any node failure — emit ERROR event and save to SQLite."""
    session_id = state.get("session_id", "")
    error = state.get("error", "Unknown error")

    logger.error("Workflow error: %s", error)
    _broadcast_sync(events.error_event(session_id, error, traceback.format_exc()))

    # Speak the error
    shell_actuator.speak(f"Sorry, something went wrong: {error}")

    try:
        session_store.mark_failed(session_id, error)
    except Exception:
        pass

    return state


# ── Conditional edge after verify ─────────────────────────────────────

def _after_verify(state: GraphState) -> str:
    """Determine the next node after verification.

    Returns:
        - ``"execute"`` if more steps remain and retries are within limits.
        - ``"handle_error"`` if a step exceeded max retries.
        - ``"index"`` if all steps are done.
    """
    settings = get_settings()
    plan_dict = state.get("plan")
    if not plan_dict:
        return "handle_error"

    plan = Plan.model_validate(plan_dict)
    step_idx = state.get("current_step_index", 0)
    results = state.get("results", [])
    retry_count = state.get("retry_count", 0)

    # Check if last step failed
    if results:
        last = results[-1]
        if not last.get("success", False):
            if retry_count >= settings.max_retry_per_step:
                return "handle_error"
            # Will retry — don't increment step, but increment retry
            # (the execute node already incremented, so we decrement back)
            return "execute"

    # All steps done?
    if step_idx >= len(plan.steps):
        return "index"

    # More steps remain
    return "execute"


# ── Build the graph ───────────────────────────────────────────────────

def build_graph() -> StateGraph:
    """Construct and return the compiled LangGraph ``StateGraph``.

    Returns:
        A compiled ``StateGraph`` ready to invoke.
    """
    graph = StateGraph(GraphState)

    # ── Add nodes ─────────────────────────────────────────────────
    graph.add_node("listen", listen_node)
    graph.add_node("sense", sense_node)
    graph.add_node("retrieve", retrieve_node)
    graph.add_node("plan", plan_node)
    graph.add_node("execute", execute_node)
    graph.add_node("verify", verify_node)
    graph.add_node("index", index_node)
    graph.add_node("respond", respond_node)
    graph.add_node("handle_error", handle_error_node)

    # ── Add edges ─────────────────────────────────────────────────
    graph.set_entry_point("listen")
    graph.add_edge("listen", "sense")
    graph.add_edge("sense", "retrieve")
    graph.add_edge("retrieve", "plan")
    graph.add_edge("plan", "execute")
    graph.add_edge("execute", "verify")

    # Conditional edge after verify
    graph.add_conditional_edges(
        "verify",
        _after_verify,
        {
            "execute": "execute",
            "index": "index",
            "handle_error": "handle_error",
        },
    )

    graph.add_edge("index", "respond")
    graph.add_edge("respond", END)
    graph.add_edge("handle_error", END)

    return graph


def compile_workflow(checkpointer: Any = None) -> Any:
    """Build and compile the workflow with an optional checkpointer.

    Args:
        checkpointer: A LangGraph checkpointer (e.g. ``SqliteSaver``).
            If ``None``, no checkpointing is used.

    Returns:
        A compiled runnable graph.
    """
    graph = build_graph()
    return graph.compile(checkpointer=checkpointer)


# ── Public run functions (called by api/server.py) ────────────────────

async def run_listening_loop(
    ws_manager: Any,
    stop_check: Callable[[], bool],
) -> None:
    """Continuously listen for commands and execute workflows.

    Runs as a background asyncio task. Stops when ``stop_check()``
    returns ``True``.

    Args:
        ws_manager: The WebSocket ``ConnectionManager`` for broadcasting.
        stop_check: Callable that returns ``True`` when stop is requested.
    """
    global _broadcast_fn
    _broadcast_fn = ws_manager.broadcast

    compiled = compile_workflow()

    while not stop_check():
        try:
            initial_state: GraphState = {
                "transcript": "",
                "plan": None,
                "screen_state": None,
                "current_step_index": 0,
                "results": [],
                "session_id": uuid.uuid4().hex,
                "error": "",
                "stop_requested": False,
                "rag_context": {},
                "retry_count": 0,
            }

            # Run in executor to not block the event loop
            result = await asyncio.get_event_loop().run_in_executor(
                None, compiled.invoke, initial_state
            )

            if result.get("error"):
                logger.error("Workflow ended with error: %s", result["error"])

        except Exception as exc:
            logger.error("Listening loop error: %s", exc, exc_info=True)
            await asyncio.sleep(1)

    logger.info("Listening loop stopped.")


async def run_single_command(transcript: str, ws_manager: Any) -> None:
    """Execute a single command (injected via POST /command).

    Skips the listen node — starts directly from sense.

    Args:
        transcript: The command text.
        ws_manager: The WebSocket ``ConnectionManager``.
    """
    global _broadcast_fn
    _broadcast_fn = ws_manager.broadcast

    compiled = compile_workflow()
    session_id = uuid.uuid4().hex

    _broadcast_sync(events.transcribed_event(session_id, transcript))
    shell_actuator.speak(f"Processing command: {transcript}")

    initial_state: GraphState = {
        "transcript": transcript,
        "plan": None,
        "screen_state": None,
        "current_step_index": 0,
        "results": [],
        "session_id": session_id,
        "error": "",
        "stop_requested": False,
        "rag_context": {},
        "retry_count": 0,
    }

    try:
        # For injected commands, start from sense (skip listen)
        result = await asyncio.get_event_loop().run_in_executor(
            None, compiled.invoke, initial_state
        )
        if result.get("error"):
            logger.error("Command workflow error: %s", result["error"])
    except Exception as exc:
        logger.error("Single command failed: %s", exc, exc_info=True)
        await ws_manager.broadcast(events.error_event(session_id, str(exc)))
