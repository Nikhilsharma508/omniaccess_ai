"""
API sub-package (DEFERRED).

TODO: Re-add when LLM integration begins:
  - server.py: FastAPI + WebSocket manager.
    Endpoints: POST /start, /stop, /command, /execute, /tool/{name}
               GET /tools, /status, /sessions, /sessions/{id}
               WebSocket /ws for real-time event streaming.
    Fix: /command must skip listen_node (was blocking on microphone).
    Fix: lifespan must close both session_store and cache_store.
  - events.py: Typed WebSocket event factories.
    Fix: all factories must return list[dict] consistently.
    Fix: _pending_actions must be scoped per session, not global.
"""
