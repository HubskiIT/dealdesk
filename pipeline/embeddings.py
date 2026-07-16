"""Embedding client (OpenAI text-embedding-3-small).

Isolated in its own module so the provider can be swapped (e.g. for Voyage AI)
without touching ingest/retriever.
"""

from __future__ import annotations

import os

from openai import OpenAI

EMBEDDING_MODEL = "text-embedding-3-small"

_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        if not os.environ.get("OPENAI_API_KEY"):
            raise RuntimeError("OPENAI_API_KEY nie jest ustawiony (sprawdz plik .env).")
        _client = OpenAI()
    return _client


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Return embeddings for a list of texts."""
    if not texts:
        return []
    resp = _get_client().embeddings.create(model=EMBEDDING_MODEL, input=texts)
    return [item.embedding for item in resp.data]


def embed_text(text: str) -> list[float]:
    """Return the embedding for a single text."""
    return embed_texts([text])[0]
