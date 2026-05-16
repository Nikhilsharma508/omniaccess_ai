"""
RAG retriever — queries ChromaDB for relevant context before planning.

Accepts a query string (the transcript) and the current frontmost app name.
Returns a ``RetrievalResult`` containing:
- Up to 3 past plans above a similarity threshold.
- Up to 10 known UI elements for the current app.

The planner uses this result to populate the ``understand.j2`` template context.
"""

from __future__ import annotations

import logging

from backend.config.settings import get_settings
from backend.models import PastPlan, RetrievalResult, UIElement
from backend.planner.planner import get_embeddings
from backend.rag.store import get_collection

logger = logging.getLogger(__name__)

# ── Defaults ──────────────────────────────────────────────────────────
_MAX_PLANS: int = 3
_MAX_UI_ELEMENTS: int = 10
_SIMILARITY_THRESHOLD: float = 0.5  # minimum cosine similarity to include


def retrieve_context(
    transcript: str,
    app_name: str,
    max_plans: int = _MAX_PLANS,
    max_ui: int = _MAX_UI_ELEMENTS,
) -> RetrievalResult:
    """Query ChromaDB for relevant prior context.

    Args:
        transcript: The user's spoken command.
        app_name: The frontmost application name.
        max_plans: Maximum number of past plans to return.
        max_ui: Maximum number of known UI elements to return.

    Returns:
        A ``RetrievalResult`` with past plans and known UI elements.
        If nothing relevant is found, returns empty lists.
    """
    settings = get_settings()
    embeddings = get_embeddings()

    past_plans: list[PastPlan] = []
    known_ui: list[UIElement] = []

    # ── Query action_plans ────────────────────────────────────────
    try:
        query_embedding = embeddings.embed_query(transcript)
        plans_collection = get_collection(settings.chroma_collection_plans)
        results = plans_collection.query(
            query_embeddings=[query_embedding],
            n_results=max_plans,
            include=["documents", "metadatas", "distances"],
        )

        if results and results.get("documents"):
            docs = results["documents"][0]
            metas = results["metadatas"][0]
            distances = results["distances"][0]

            for doc, meta, dist in zip(docs, metas, distances):
                # ChromaDB returns L2 distances; convert to similarity
                # (lower distance = more similar)
                similarity = max(0.0, 1.0 - dist)
                if similarity < _SIMILARITY_THRESHOLD:
                    continue
                past_plans.append(
                    PastPlan(
                        transcript=doc or "",
                        plan_json=meta.get("plan_json", ""),
                        app_name=meta.get("app_name", ""),
                        similarity=similarity,
                    )
                )

        logger.debug("Retrieved %d past plans above threshold", len(past_plans))

    except Exception as exc:
        logger.warning("Failed to query action_plans: %s", exc)

    # ── Query ui_elements for current app ─────────────────────────
    try:
        ui_collection = get_collection(settings.chroma_collection_ui)
        ui_results = ui_collection.get(
            where={"app_name": app_name},
            limit=max_ui,
            include=["documents", "metadatas"],
        )

        if ui_results and ui_results.get("documents"):
            for doc, meta in zip(ui_results["documents"], ui_results["metadatas"]):
                known_ui.append(
                    UIElement(
                        label=doc or "",
                        role=meta.get("role", "unknown"),
                        x=float(meta.get("x", 0)),
                        y=float(meta.get("y", 0)),
                        width=float(meta.get("width", 0)),
                        height=float(meta.get("height", 0)),
                    )
                )

        logger.debug(
            "Retrieved %d known UI elements for '%s'",
            len(known_ui),
            app_name,
        )

    except Exception as exc:
        logger.warning("Failed to query ui_elements: %s", exc)

    return RetrievalResult(
        past_plans=past_plans,
        known_ui_elements=known_ui,
    )
