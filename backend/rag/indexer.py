"""
RAG indexer — writes completed plans and UI elements to ChromaDB.

Called by the ``index`` workflow node after a plan completes successfully.
Deduplicates on session ID to avoid double-indexing on retry.

Three collection targets:
- ``action_plans`` — the full plan + transcript for similar-task retrieval.
- ``ui_elements`` — individual UI element descriptions for app-level recall.
- ``session_summaries`` — a 2–3 sentence session summary for long-term memory.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from backend.config.settings import get_settings
from backend.models import Plan, ScreenState
from backend.planner.planner import get_embeddings
from backend.rag.store import get_collection

logger = logging.getLogger(__name__)


def index_plan(
    plan: Plan,
    transcript: str,
    app_name: str,
    session_id: str,
) -> None:
    """Store a completed plan in the ``action_plans`` collection.

    Deduplicates on ``session_id`` so re-indexing the same session
    is a safe no-op (upsert).

    Args:
        plan: The completed plan.
        transcript: The original user transcript.
        app_name: The frontmost application at the time.
        session_id: The session UUID.
    """
    settings = get_settings()
    collection = get_collection(settings.chroma_collection_plans)

    # Embed the transcript
    embeddings = get_embeddings()
    try:
        embedding = embeddings.embed_query(transcript)
    except Exception as exc:
        logger.error("Failed to embed transcript for indexing: %s", exc, exc_info=True)
        return

    plan_json = plan.model_dump_json()
    now = datetime.now(timezone.utc).isoformat()

    try:
        collection.upsert(
            ids=[session_id],
            documents=[transcript],
            embeddings=[embedding],
            metadatas=[{
                "plan_json": plan_json,
                "app_name": app_name,
                "timestamp": now,
                "session_id": session_id,
            }],
        )
        logger.info("Indexed plan for session %s into action_plans", session_id)
    except Exception as exc:
        logger.error("ChromaDB upsert failed (action_plans): %s", exc, exc_info=True)


def index_ui_elements(screen_state: ScreenState, session_id: str) -> None:
    """Store UI element descriptions in the ``ui_elements`` collection.

    Each element gets a document combining its label and role.
    Keyed by ``{session_id}:{element.id}`` for deduplication.

    Args:
        screen_state: The screen snapshot whose elements to index.
        session_id: The session UUID.
    """
    settings = get_settings()
    collection = get_collection(settings.chroma_collection_ui)

    embeddings = get_embeddings()
    now = datetime.now(timezone.utc).isoformat()

    ids: list[str] = []
    documents: list[str] = []
    metadatas: list[dict] = []

    for el in screen_state.elements:
        if not el.label:
            continue
        doc = f"{el.label} ({el.role})"
        ids.append(f"{session_id}:{el.id}")
        documents.append(doc)
        metadatas.append({
            "app_name": screen_state.app_name,
            "window_title": screen_state.window_title,
            "last_seen": now,
            "x": el.x,
            "y": el.y,
            "width": el.width,
            "height": el.height,
        })

    if not ids:
        logger.debug("No labelled elements to index.")
        return

    try:
        vectors = embeddings.embed_documents(documents)
        collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=vectors,
            metadatas=metadatas,
        )
        logger.info(
            "Indexed %d UI elements for %s",
            len(ids),
            screen_state.app_name,
        )
    except Exception as exc:
        logger.error("ChromaDB upsert failed (ui_elements): %s", exc, exc_info=True)


def index_session_summary(
    session_id: str,
    summary: str,
    steps_completed: int,
    success: bool,
    start_time: str = "",
) -> None:
    """Store a session summary in the ``session_summaries`` collection.

    Args:
        session_id: The session UUID.
        summary: A 2–3 sentence summary of what the session accomplished.
        steps_completed: Number of steps executed.
        success: Whether the session completed successfully.
        start_time: ISO 8601 timestamp of session start.
    """
    settings = get_settings()
    collection = get_collection(settings.chroma_collection_sessions)

    embeddings = get_embeddings()
    now = datetime.now(timezone.utc).isoformat()

    try:
        embedding = embeddings.embed_query(summary)
        collection.upsert(
            ids=[session_id],
            documents=[summary],
            embeddings=[embedding],
            metadatas=[{
                "session_id": session_id,
                "start_time": start_time or now,
                "end_time": now,
                "steps_completed": steps_completed,
                "success": success,
            }],
        )
        logger.info("Indexed session summary for %s", session_id)
    except Exception as exc:
        logger.error("ChromaDB upsert failed (session_summaries): %s", exc, exc_info=True)
