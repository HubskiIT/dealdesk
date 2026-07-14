"""Wspoldzielone modele danych (Pydantic) dla DealDesk."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class Offer(BaseModel):
    """Nowa oferta handlowa wprowadzana z UI / test_cases."""

    client_name: str
    product: str
    discount_pct: float = Field(ge=0)
    payment_terms_days: int = Field(ge=0)
    volume: int = Field(ge=0)
    contract_value: float = Field(ge=0)

    def to_description(self) -> str:
        """Krotki opis tekstowy oferty uzywany do wyszukiwania wektorowego."""
        return (
            f"Klient: {self.client_name}. Produkt: {self.product}. "
            f"Rabat: {self.discount_pct}%. Termin platnosci: {self.payment_terms_days} dni. "
            f"Wolumen: {self.volume} jednostek. Wartosc kontraktu: {self.contract_value} PLN."
        )


class SimilarContract(BaseModel):
    contract_id: str
    similarity_score: float = 0.0
    why_relevant: str = ""


class CounterProposal(BaseModel):
    discount_pct: float = 0
    payment_terms_days: int = 0
    rationale: str = ""


class EvaluationResult(BaseModel):
    """Ustrukturyzowany wynik oceny oferty (sekcja 4.4 specyfikacji)."""

    decision: Literal["approve", "escalate", "counter_propose"]
    confidence: float = Field(ge=0, le=1)
    reasoning: str
    policy_flags: list[str] = Field(default_factory=list)
    counter_proposal: Optional[CounterProposal] = None
    similar_contracts: list[SimilarContract] = Field(default_factory=list)


class RetrievedContract(BaseModel):
    """Kontrakt zwrocony przez retriever, z pelnym kompletem metadanych i tresci."""

    contract_id: str
    client_name: str
    product: str
    discount_pct: float
    payment_terms_days: int
    volume: int
    contract_value: float
    approved: bool
    approval_notes: str
    date: str
    text: str
    similarity_score: float = 0.0
