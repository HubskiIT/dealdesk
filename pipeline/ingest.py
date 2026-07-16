"""Load contracts from CSV + text files, embed them, and store in Chroma.

Each contract becomes one document in the collection: content = metadata + full
contract text + approval_notes. Numeric metadata (discount, terms, volume,
approved) is stored in the payload so the retriever can pre-filter on it.
"""

from __future__ import annotations

import csv
import os

import chromadb

from pipeline.embeddings import embed_texts

CHROMA_DIR = os.environ.get("DEALDESK_CHROMA_DIR", ".chroma")
COLLECTION_NAME = "contracts"
CONTRACTS_CSV = "data/contracts.csv"


def _load_rows() -> list[dict]:
    if not os.path.exists(CONTRACTS_CSV):
        raise FileNotFoundError(
            f"Nie znaleziono {CONTRACTS_CSV}. Uruchom najpierw "
            f"scripts/generate_synthetic_data.py."
        )
    with open(CONTRACTS_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _read_contract_text(path: str) -> str:
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    return ""


def _build_document(row: dict, contract_text: str) -> str:
    """Build the document text to embed: metadata + contract text + decision note."""
    return (
        f"Klient: {row['client_name']}\n"
        f"Produkt: {row['product']}\n"
        f"Rabat: {row['discount_pct']}%\n"
        f"Termin platnosci: {row['payment_terms_days']} dni\n"
        f"Wolumen: {row['volume']} jednostek\n"
        f"Wartosc kontraktu: {row['contract_value']} PLN\n"
        f"Zatwierdzony bez eskalacji: {row['approved']}\n"
        f"Notatka decyzyjna: {row['approval_notes']}\n\n"
        f"Tresc kontraktu:\n{contract_text}"
    )


def _to_metadata(row: dict) -> dict:
    def _f(v, default=0.0):
        try:
            return float(v)
        except (TypeError, ValueError):
            return default

    def _i(v, default=0):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return default

    approved = str(row.get("approved", "")).strip().lower() in ("true", "1", "yes", "tak")
    return {
        "contract_id": row["contract_id"],
        "client_name": row["client_name"],
        "product": row["product"],
        "discount_pct": _f(row["discount_pct"]),
        "payment_terms_days": _i(row["payment_terms_days"]),
        "volume": _i(row["volume"]),
        "contract_value": _f(row["contract_value"]),
        "approved": approved,
        "approval_notes": row["approval_notes"],
        "date": row.get("date", ""),
        "text": _read_contract_text(row.get("raw_text_path", "")),
    }


def build_index(reset: bool = True) -> int:
    """Build the Chroma collection from scratch. Returns the document count."""
    rows = _load_rows()

    client = chromadb.PersistentClient(path=CHROMA_DIR)
    if reset:
        try:
            client.delete_collection(COLLECTION_NAME)
        except Exception:
            pass
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME, metadata={"hnsw:space": "cosine"}
    )

    documents, metadatas, ids = [], [], []
    for row in rows:
        meta = _to_metadata(row)
        documents.append(_build_document(row, meta["text"]))
        metadatas.append(meta)
        ids.append(row["contract_id"])

    print(f"Liczenie embeddingow dla {len(documents)} kontraktow...")
    embeddings = embed_texts(documents)

    collection.add(
        ids=ids, documents=documents, embeddings=embeddings, metadatas=metadatas
    )
    print(f"Zaindeksowano {len(ids)} kontraktow w kolekcji '{COLLECTION_NAME}' ({CHROMA_DIR}).")
    return len(ids)


def get_collection():
    """Return the existing Chroma collection (used by the retriever)."""
    client = chromadb.PersistentClient(path=CHROMA_DIR)
    return client.get_collection(COLLECTION_NAME)
