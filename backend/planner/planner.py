"""
Planner — renders Jinja2 prompts, calls Ollama LLM, parses structured responses.

This module is the interface between the LangGraph workflow and the
Ollama LLM.  It:
1. Loads and renders ``.j2`` templates from ``config/prompts/``.
2. Calls ``langchain_ollama.OllamaLLM`` with the rendered prompt.
3. Parses the LLM's JSON response into the requested Pydantic model.
4. Retries up to 2 times on invalid JSON with a clarification note.

Also exposes an embedding function via ``OllamaEmbeddings`` used by
the RAG layer (not the planning loop).
"""

from __future__ import annotations

import json
import logging
from typing import TypeVar

from jinja2 import Environment, FileSystemLoader
from langchain_ollama import OllamaEmbeddings, OllamaLLM  # type: ignore[import-untyped]
from pydantic import BaseModel, ValidationError

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# ── Max retries on parse failure ──────────────────────────────────────
_MAX_PARSE_RETRIES: int = 2

# ── Clarification appended on retry ───────────────────────────────────
_CLARIFICATION = (
    "\n\nYour previous response was not valid JSON. "
    "Please output ONLY a valid JSON object with no markdown fences, "
    "no explanation, and no text before or after the JSON."
)


def _get_jinja_env() -> Environment:
    """Create a Jinja2 environment pointing at the prompts directory."""
    settings = get_settings()
    return Environment(
        loader=FileSystemLoader(str(settings.prompts_dir)),
        autoescape=False,
        keep_trailing_newline=True,
    )


def _get_llm() -> OllamaLLM:
    """Create an ``OllamaLLM`` instance from settings."""
    settings = get_settings()
    return OllamaLLM(
        model=settings.ollama_model,
        base_url=settings.ollama_base_url,
    )


def render_prompt(template_name: str, context: dict) -> str:
    """Render a Jinja2 template with the given context dict.

    Args:
        template_name: Filename inside ``config/prompts/`` (e.g. ``"understand.j2"``).
        context: Variables to inject into the template.

    Returns:
        The fully rendered prompt string.
    """
    env = _get_jinja_env()
    template = env.get_template(template_name)
    rendered = template.render(**context)
    logger.debug("Rendered prompt [%s] (%d chars)", template_name, len(rendered))
    return rendered


def call_llm(prompt: str) -> str:
    """Send a rendered prompt to the Ollama LLM and return the raw response.

    Args:
        prompt: The fully rendered prompt string.

    Returns:
        Raw text response from the LLM.
    """
    llm = _get_llm()
    logger.debug("Calling LLM with prompt (%d chars)…", len(prompt))
    response = llm.invoke(prompt)
    logger.debug("LLM response (%d chars): %s", len(response), response[:200])
    return response


def call_and_parse(
    template_name: str,
    context: dict,
    output_model: type[T],
) -> T:
    """Render a prompt, call the LLM, and parse the response into a Pydantic model.

    Retries up to ``_MAX_PARSE_RETRIES`` times on invalid JSON, appending
    a clarification note to the prompt on each retry.

    Args:
        template_name: Jinja2 template filename.
        context: Template variables.
        output_model: The Pydantic model class to parse the response into.

    Returns:
        An instance of ``output_model`` populated from the LLM response.

    Raises:
        ValueError: If the response cannot be parsed after all retries.
    """
    prompt = render_prompt(template_name, context)
    last_error: Exception | None = None

    for attempt in range(_MAX_PARSE_RETRIES + 1):
        if attempt > 0:
            prompt += _CLARIFICATION
            logger.warning(
                "Retry %d/%d for template '%s'",
                attempt,
                _MAX_PARSE_RETRIES,
                template_name,
            )

        raw = call_llm(prompt)

        # ── Strip markdown fences if present ──────────────────────
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            lines = [l for l in lines if not l.strip().startswith("```")]
            cleaned = "\n".join(lines).strip()

        try:
            data = json.loads(cleaned)
            result = output_model.model_validate(data)
            logger.info(
                "Parsed %s from template '%s' on attempt %d",
                output_model.__name__,
                template_name,
                attempt + 1,
            )
            return result
        except (json.JSONDecodeError, ValidationError) as exc:
            last_error = exc
            logger.warning(
                "Parse attempt %d failed for '%s': %s",
                attempt + 1,
                template_name,
                exc,
            )

    raise ValueError(
        f"Failed to parse LLM response into {output_model.__name__} "
        f"after {_MAX_PARSE_RETRIES + 1} attempts. "
        f"Last error: {last_error}"
    )


def get_embeddings() -> OllamaEmbeddings:
    """Return an ``OllamaEmbeddings`` instance for the RAG layer.

    Uses ``OLLAMA_EMBEDDING_MODEL`` from settings.

    Returns:
        A configured ``OllamaEmbeddings`` object.
    """
    settings = get_settings()
    return OllamaEmbeddings(
        model=settings.ollama_embedding_model,
        base_url=settings.ollama_base_url,
    )
