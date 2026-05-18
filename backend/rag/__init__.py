"""
RAG sub-package (DEFERRED).

TODO: Re-add when LLM integration begins:
  - store.py: ChromaDB persistent client, 3 collections
    (action_plans, ui_elements, session_summaries).
  - indexer.py: Writes completed plans + UI elements to ChromaDB.
  - retriever.py: Queries ChromaDB for similar past plans + known UI elements.
  - Depends on OllamaEmbeddings from planner package.
"""
