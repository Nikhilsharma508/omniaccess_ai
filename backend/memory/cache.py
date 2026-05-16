"""
Disk cache for LLM responses and screen states.

Uses ``diskcache.Cache`` with two logical namespaces:
- **LLM responses**: keyed by SHA-256 hash of the fully rendered prompt,
  TTL from ``CACHE_LLM_TTL_SECONDS``.
- **Screen states**: keyed by ``screen:{app_name}:{epoch_bucket}``,
  TTL from ``CACHE_SCREEN_TTL_SECONDS``.

On cache read failure or corruption, logs a warning and returns ``None``
(never raises to the caller).
"""

from __future__ import annotations

import hashlib
import logging
import time
from typing import Any

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)

# ── Lazy singleton ────────────────────────────────────────────────────
_cache: Any = None  # diskcache.Cache instance


def _get_cache() -> Any:
    """Return the singleton ``diskcache.Cache`` instance.

    Creates the cache directory and opens the cache on first call.

    Returns:
        A ``diskcache.Cache`` object.
    """
    global _cache
    if _cache is None:
        import diskcache  # type: ignore[import-untyped]

        settings = get_settings()
        cache_dir = settings.abs_cache_dir
        cache_dir.mkdir(parents=True, exist_ok=True)
        _cache = diskcache.Cache(str(cache_dir))
        logger.info("Diskcache opened at %s", cache_dir)
    return _cache


# ── LLM response cache ───────────────────────────────────────────────

def _llm_key(prompt: str) -> str:
    """Compute the cache key for an LLM prompt.

    Args:
        prompt: The fully rendered prompt string.

    Returns:
        ``"llm:<sha256_hex>"``
    """
    digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    return f"llm:{digest}"


def get_llm_response(prompt: str) -> str | None:
    """Look up a cached LLM response for the given prompt.

    Args:
        prompt: The fully rendered prompt string.

    Returns:
        The cached response string, or ``None`` on miss / error.
    """
    try:
        cache = _get_cache()
        key = _llm_key(prompt)
        value = cache.get(key)
        if value is not None:
            logger.debug("LLM cache HIT for key %s", key[:30])
        return value
    except Exception as exc:
        logger.warning("LLM cache read failed: %s", exc)
        return None


def set_llm_response(prompt: str, response: str) -> None:
    """Store an LLM response in the cache.

    Args:
        prompt: The fully rendered prompt string (used to derive the key).
        response: The LLM's text response to cache.
    """
    try:
        settings = get_settings()
        cache = _get_cache()
        key = _llm_key(prompt)
        cache.set(key, response, expire=settings.cache_llm_ttl_seconds)
        logger.debug("LLM cache SET for key %s (TTL=%ds)", key[:30], settings.cache_llm_ttl_seconds)
    except Exception as exc:
        logger.warning("LLM cache write failed: %s", exc)


# ── Screen state cache ───────────────────────────────────────────────

def _screen_key(app_name: str) -> str:
    """Compute the cache key for a screen state.

    The key includes a time bucket so states auto-expire by TTL
    and nearby reads within the same bucket return the same entry.

    Args:
        app_name: Frontmost application name.

    Returns:
        ``"screen:<app>:<epoch_bucket>"``
    """
    settings = get_settings()
    ttl = max(settings.cache_screen_ttl_seconds, 1)
    bucket = int(time.time()) // ttl
    return f"screen:{app_name}:{bucket}"


def get_screen_state(app_name: str) -> Any | None:
    """Look up a cached screen state for the given app.

    Args:
        app_name: Frontmost application name.

    Returns:
        The cached ``ScreenState`` dict/object, or ``None`` on miss.
    """
    try:
        cache = _get_cache()
        key = _screen_key(app_name)
        value = cache.get(key)
        if value is not None:
            logger.debug("Screen cache HIT for %s", key)
        return value
    except Exception as exc:
        logger.warning("Screen cache read failed: %s", exc)
        return None


def set_screen_state(app_name: str, state_json: str) -> None:
    """Store a screen state in the cache.

    Args:
        app_name: Frontmost application name.
        state_json: JSON-serialised ``ScreenState``.
    """
    try:
        settings = get_settings()
        cache = _get_cache()
        key = _screen_key(app_name)
        cache.set(key, state_json, expire=settings.cache_screen_ttl_seconds)
        logger.debug("Screen cache SET for %s (TTL=%ds)", key, settings.cache_screen_ttl_seconds)
    except Exception as exc:
        logger.warning("Screen cache write failed: %s", exc)


def close() -> None:
    """Close the diskcache (for clean shutdown)."""
    global _cache
    if _cache is not None:
        _cache.close()
        _cache = None
        logger.info("Diskcache closed.")
