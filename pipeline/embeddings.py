"""Klient embeddingow (OpenAI text-embedding-3-small).

Wydzielony do osobnego modulu, zeby latwo bylo podmienic providera (np. Voyage AI)
bez dotykania ingest/retriever.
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
    """Zwroc embeddingi dla listy tekstow."""
    if not texts:
        return []
    resp = _get_client().embeddings.create(model=EMBEDDING_MODEL, input=texts)
    return [item.embedding for item in resp.data]


def embed_text(text: str) -> list[float]:
    """Zwroc embedding dla pojedynczego tekstu."""
    return embed_texts([text])[0]
