"""
ChromaDB persistent store — collection setup and access.

Initialises the ChromaDB persistent client using ``CHROMA_PERSIST_DIR``
from ``.env``.  Creates or gets the three collections:
- ``action_plans`` — completed, successful plans.
- ``ui_elements`` — UI element descriptions per application.
- ``session_summaries`` — per-session summaries for long-term memory.

Uses ``OllamaEmbeddings`` as the embedding function via the
``langchain-chroma`` integration.

This module is importable without side effects — call ``init_store()``
explicitly to connect. After that, use ``get_collection()`` to access
a named collection.
"""

from __future__ import annotations

import logging
from typing import Any

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)

# ── Module-level state (initialised by init_store) ────────────────────
_client: Any = None
_collections: dict[str, Any] = {}


def init_store() -> None:
    """Connect to ChromaDB and create/get all collections.

    Must be called once at startup (from ``main.py``). Safe to call
    multiple times (idempotent).

    Raises:
        RuntimeError: If ChromaDB cannot be initialised.
    """
    global _client, _collections

    if _client is not None:
        logger.debug("ChromaDB store already initialised — skipping.")
        return

    try:
        import chromadb  # type: ignore[import-untyped]
    except ImportError as exc:
        raise RuntimeError("chromadb is not installed") from exc

    settings = get_settings()
    persist_dir = settings.abs_chroma_dir
    persist_dir.mkdir(parents=True, exist_ok=True)

    _client = chromadb.PersistentClient(path=str(persist_dir))
    logger.info("ChromaDB client opened at %s", persist_dir)

    # ── Create / get collections ──────────────────────────────────
    collection_names = [
        settings.chroma_collection_plans,
        settings.chroma_collection_ui,
        settings.chroma_collection_sessions,
    ]
    for name in collection_names:
        _collections[name] = _client.get_or_create_collection(name=name)
        logger.info("ChromaDB collection ready: %s", name)


def get_collection(name: str) -> Any:
    """Return a ChromaDB collection by name.

    Args:
        name: Collection name (must match one of the configured names).

    Returns:
        The ChromaDB ``Collection`` object.

    Raises:
        KeyError: If the collection has not been initialised.
        RuntimeError: If ``init_store()`` has not been called.
    """
    if _client is None:
        raise RuntimeError(
            "ChromaDB store not initialised — call init_store() first."
        )
    if name not in _collections:
        raise KeyError(
            f"Unknown collection '{name}'. "
            f"Available: {list(_collections.keys())}"
        )
    return _collections[name]


def get_client() -> Any:
    """Return the raw ChromaDB client (for advanced queries).

    Returns:
        The ``chromadb.PersistentClient`` instance.

    Raises:
        RuntimeError: If ``init_store()`` has not been called.
    """
    if _client is None:
        raise RuntimeError(
            "ChromaDB store not initialised — call init_store() first."
        )
    return _client
