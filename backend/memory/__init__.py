"""
Memory sub-package (DEFERRED).

TODO: Re-add when LLM integration begins:
  - session.py: SQLite session persistence (create, update, mark_complete, mark_failed).
    Fix: create_session() must accept external session_id, not generate its own.
  - cache.py: diskcache for LLM responses (SHA-256 keyed) and screen states.
    Fix: screen cache key must use actual app_name, not "__current__".
"""
