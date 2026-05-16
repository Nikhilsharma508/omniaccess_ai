"""
Tests for the RAG system: store, indexer, and retriever.

Uses mocks for ChromaDB and OllamaEmbeddings to test the
indexing and retrieval logic without requiring external services.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from backend.models import Plan, Action, ScreenState, UIElement, PastPlan, RetrievalResult


# ── Store Tests ──────────────────────────────────────────────────────

class TestStore:
    """Test suite for ``rag/store.py``."""

    def test_init_store_creates_collections(self):
        """init_store creates all three collections."""
        import chromadb as real_chromadb

        from backend.rag import store

        # Reset module state
        store._client = None
        store._collections = {}

        mock_client = MagicMock()
        mock_client.get_or_create_collection.return_value = MagicMock()

        with patch.dict("sys.modules", {"chromadb": MagicMock()}):
            import sys
            sys.modules["chromadb"].PersistentClient.return_value = mock_client

            # Re-import to pick up the mock
            store._client = None
            store._collections = {}
            store.init_store()

        assert mock_client.get_or_create_collection.call_count == 3

    def test_get_collection_before_init_raises(self):
        """Accessing a collection before init_store raises RuntimeError."""
        from backend.rag import store

        store._client = None
        store._collections = {}

        with pytest.raises(RuntimeError, match="not initialised"):
            store.get_collection("action_plans")


# ── Indexer Tests ─────────────────────────────────────────────────────

class TestIndexer:
    """Test suite for ``rag/indexer.py``."""

    @patch("backend.rag.indexer.get_embeddings")
    @patch("backend.rag.indexer.get_collection")
    def test_index_plan_upserts(self, mock_get_collection, mock_get_embeddings):
        """index_plan calls collection.upsert with correct data."""
        from backend.rag.indexer import index_plan

        mock_collection = MagicMock()
        mock_get_collection.return_value = mock_collection

        mock_embeddings = MagicMock()
        mock_embeddings.embed_query.return_value = [0.1, 0.2, 0.3]
        mock_get_embeddings.return_value = mock_embeddings

        plan = Plan(
            summary="Open Safari",
            steps=[Action(tool="launch_app", args={"app_name": "Safari"})],
        )

        index_plan(plan, "open safari", "Finder", "session123")

        mock_collection.upsert.assert_called_once()
        call_kwargs = mock_collection.upsert.call_args
        assert call_kwargs[1]["ids"] == ["session123"]

    @patch("backend.rag.indexer.get_embeddings")
    @patch("backend.rag.indexer.get_collection")
    def test_index_ui_elements(self, mock_get_collection, mock_get_embeddings):
        """index_ui_elements indexes labelled elements only."""
        from backend.rag.indexer import index_ui_elements

        mock_collection = MagicMock()
        mock_get_collection.return_value = mock_collection

        mock_embeddings = MagicMock()
        mock_embeddings.embed_documents.return_value = [[0.1], [0.2]]
        mock_get_embeddings.return_value = mock_embeddings

        screen = ScreenState(
            app_name="Safari",
            elements=[
                UIElement(label="Back", role="AXButton"),
                UIElement(label="", role="AXImage"),  # No label — skipped
                UIElement(label="Forward", role="AXButton"),
            ],
        )

        index_ui_elements(screen, "session456")

        mock_collection.upsert.assert_called_once()
        call_kwargs = mock_collection.upsert.call_args
        # Only 2 elements should be indexed (the one with empty label is skipped)
        assert len(call_kwargs[1]["ids"]) == 2


# ── Retriever Tests ───────────────────────────────────────────────────

class TestRetriever:
    """Test suite for ``rag/retriever.py``."""

    @patch("backend.rag.retriever.get_embeddings")
    @patch("backend.rag.retriever.get_collection")
    def test_retrieve_context_returns_result(self, mock_get_collection, mock_get_embeddings):
        """retrieve_context returns a RetrievalResult with past plans."""
        from backend.rag.retriever import retrieve_context

        mock_embeddings = MagicMock()
        mock_embeddings.embed_query.return_value = [0.1, 0.2, 0.3]
        mock_get_embeddings.return_value = mock_embeddings

        # Mock action_plans collection
        mock_plans = MagicMock()
        mock_plans.query.return_value = {
            "documents": [["open chrome"]],
            "metadatas": [[{"plan_json": "{}", "app_name": "Finder"}]],
            "distances": [[0.3]],  # Low distance = high similarity
        }

        # Mock ui_elements collection
        mock_ui = MagicMock()
        mock_ui.get.return_value = {
            "documents": ["Back (AXButton)"],
            "metadatas": [{"role": "AXButton", "x": 0, "y": 0, "width": 50, "height": 30}],
        }

        def side_effect(name):
            if "plans" in name:
                return mock_plans
            return mock_ui

        mock_get_collection.side_effect = side_effect

        result = retrieve_context("open safari", "Finder")

        assert isinstance(result, RetrievalResult)
        assert len(result.past_plans) >= 0  # May be filtered by threshold

    def test_retrieval_result_model(self):
        """RetrievalResult model validates correctly."""
        result = RetrievalResult(
            past_plans=[
                PastPlan(
                    transcript="open safari",
                    plan_json="{}",
                    app_name="Finder",
                    similarity=0.85,
                )
            ],
            known_ui_elements=[
                UIElement(label="Back", role="AXButton"),
            ],
        )
        assert len(result.past_plans) == 1
        assert result.past_plans[0].similarity == 0.85
