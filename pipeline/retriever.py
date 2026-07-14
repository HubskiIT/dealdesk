"""Wyszukiwanie podobnych kontraktow w bazie wektorowej (Chroma).

Podejscie hybrydowe: opcjonalny pre-filtr metadanych (zblizony zakres wolumenu),
a nastepnie wektorowy similarity search po opisie oferty. Jesli pre-filtr zwroci
za malo wynikow, degradujemy sie do czystego similarity search bez filtra.
"""

from __future__ import annotations

from pipeline.embeddings import embed_text
from pipeline.ingest import get_collection
from pipeline.schema import Offer, RetrievedContract

# Szerokosc okna wolumenu przy pre-filtrze (np. 0.5 => wolumen w zakresie [0.5x, 2x]).
VOLUME_WINDOW_FACTOR = 0.5


def _volume_filter(volume: int) -> dict | None:
    if volume <= 0:
        return None
    low = int(volume * VOLUME_WINDOW_FACTOR)
    high = int(volume / VOLUME_WINDOW_FACTOR) if VOLUME_WINDOW_FACTOR else volume
    return {"$and": [{"volume": {"$gte": low}}, {"volume": {"$lte": high}}]}


def _rows_to_contracts(result: dict) -> list[RetrievedContract]:
    contracts = []
    metadatas = (result.get("metadatas") or [[]])[0]
    distances = (result.get("distances") or [[]])[0]
    for meta, dist in zip(metadatas, distances):
        # Chroma zwraca dystans cosinusowy (0 = identyczne). similarity = 1 - dist.
        similarity = 1.0 - float(dist) if dist is not None else 0.0
        contracts.append(
            RetrievedContract(
                contract_id=meta.get("contract_id", ""),
                client_name=meta.get("client_name", ""),
                product=meta.get("product", ""),
                discount_pct=float(meta.get("discount_pct", 0)),
                payment_terms_days=int(meta.get("payment_terms_days", 0)),
                volume=int(meta.get("volume", 0)),
                contract_value=float(meta.get("contract_value", 0)),
                approved=bool(meta.get("approved", False)),
                approval_notes=meta.get("approval_notes", ""),
                date=meta.get("date", ""),
                text=meta.get("text", ""),
                similarity_score=round(similarity, 4),
            )
        )
    return contracts


def find_similar_contracts(offer: Offer, k: int = 5, use_prefilter: bool = True) -> list[RetrievedContract]:
    """Znajdz k najbardziej podobnych kontraktow do podanej oferty."""
    collection = get_collection()
    query_embedding = embed_text(offer.to_description())

    where = _volume_filter(offer.volume) if use_prefilter else None

    if where is not None:
        result = collection.query(query_embeddings=[query_embedding], n_results=k, where=where)
        contracts = _rows_to_contracts(result)
        # Jesli pre-filtr zwrocil zbyt malo, dopelnij czystym wyszukiwaniem.
        if len(contracts) < min(k, 2):
            result = collection.query(query_embeddings=[query_embedding], n_results=k)
            contracts = _rows_to_contracts(result)
    else:
        result = collection.query(query_embeddings=[query_embedding], n_results=k)
        contracts = _rows_to_contracts(result)

    return contracts
