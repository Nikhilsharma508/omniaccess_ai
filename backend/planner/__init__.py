"""
Planner sub-package (DEFERRED).

TODO: Re-add when LLM integration begins:
  - planner.py: Renders Jinja2 prompts, calls Ollama LLM, parses structured JSON plans.
  - Singleton LLM client (OllamaLLM) with connection pooling.
  - Singleton embeddings client (OllamaEmbeddings).
  - call_and_parse() with retry logic for invalid JSON.
  - Prompt templates in config/prompts/ (understand.j2, verify.j2, vision.j2).
"""
