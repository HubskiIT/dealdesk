"""Demo mode: full evaluation pipeline with zero API calls.

Activated with DEALDESK_DEMO=1. Replaces the two external dependencies:
- retrieval: numeric-parameter similarity over data/contracts.csv
  (instead of vector search over embeddings),
- evaluation: deterministic rule-based decision from pipeline.policy
  (instead of a Claude call).

Purpose: let anyone (e.g. a reviewer cloning the repo) run the UI and the
eval harness end-to-end without API keys, and serve as a transparent
rule baseline to compare the LLM against.
"""

from __future__ import annotations

import csv
import math
import os

from pipeline.policy import (
    DISCOUNT_AUTO_APPROVE_MAX,
    DISCOUNT_ESCALATE_MIN,
    FAST_PAYMENT_TERMS_MAX,
    HIGH_VOLUME_THRESHOLD,
    RISKY_PAYMENT_TERMS_MIN,
    policy_flags,
)
from pipeline.schema import (
    CounterProposal,
    EvaluationResult,
    Offer,
    RetrievedContract,
    SimilarContract,
)

CONTRACTS_CSV = "data/contracts.csv"


def is_demo_mode() -> bool:
    return os.environ.get("DEALDESK_DEMO", "").strip() in ("1", "true", "yes")


def _load_contracts() -> list[RetrievedContract]:
    if not os.path.exists(CONTRACTS_CSV):
        raise FileNotFoundError(
            f"Nie znaleziono {CONTRACTS_CSV}. Uruchom: python scripts/generate_synthetic_data.py --offline"
        )
    contracts = []
    with open(CONTRACTS_CSV, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            text = ""
            path = row.get("raw_text_path", "")
            if path and os.path.exists(path):
                with open(path, encoding="utf-8") as tf:
                    text = tf.read()
            contracts.append(RetrievedContract(
                contract_id=row["contract_id"],
                client_name=row["client_name"],
                product=row["product"],
                discount_pct=float(row["discount_pct"]),
                payment_terms_days=int(float(row["payment_terms_days"])),
                volume=int(float(row["volume"])),
                contract_value=float(row["contract_value"]),
                approved=str(row["approved"]).strip().lower() in ("true", "1", "tak"),
                approval_notes=row["approval_notes"],
                date=row.get("date", ""),
                text=text,
            ))
    return contracts


def _similarity(offer: Offer, c: RetrievedContract) -> float:
    """Similarity in [0, 1] over numeric parameters + product-name overlap."""
    d_discount = abs(offer.discount_pct - c.discount_pct) / 35.0
    d_terms = abs(offer.payment_terms_days - c.payment_terms_days) / 90.0
    # Log scale for volume: 100 vs 200 is closer than 100 vs 1000.
    d_volume = abs(math.log1p(offer.volume) - math.log1p(c.volume)) / math.log1p(1000)
    score = 1.0 - (0.4 * d_discount + 0.25 * d_terms + 0.35 * min(d_volume, 1.0))
    score = max(0.0, min(1.0, score))
    # A matching product interpolates the score toward 1 instead of exceeding it.
    if offer.product.strip().lower() == c.product.strip().lower():
        score += 0.3 * (1.0 - score)
    return round(score, 4)


def find_similar_contracts_demo(offer: Offer, k: int = 5) -> list[RetrievedContract]:
    contracts = _load_contracts()
    for c in contracts:
        c.similarity_score = _similarity(offer, c)
    contracts.sort(key=lambda c: c.similarity_score, reverse=True)
    return contracts[:k]


def _has_approved_precedent(offer: Offer, precedents: list[RetrievedContract]) -> RetrievedContract | None:
    """An approved contract with a discount at least as deep and comparable volume.

    Volume must be in the [0.5x, 2x] band: a precedent with a much larger volume
    does not justify the same discount at a small volume.
    """
    for c in precedents:
        if (
            c.approved
            and c.discount_pct >= offer.discount_pct - 2
            and offer.volume * 0.5 <= c.volume <= offer.volume * 2
        ):
            return c
    return None


def evaluate_offer_demo(offer: Offer, k: int = 5) -> EvaluationResult:
    """Rule-based decision mirroring pipeline.policy, with precedent citations."""
    precedents = find_similar_contracts_demo(offer, k=k)
    flags = policy_flags(offer.discount_pct, offer.payment_terms_days, offer.volume)
    precedent = _has_approved_precedent(offer, precedents)
    top_ids = ", ".join(c.contract_id for c in precedents[:3]) or "(brak)"

    counter = None

    if offer.payment_terms_days > RISKY_PAYMENT_TERMS_MIN:
        decision, confidence = "escalate", 0.85
        reasoning = (
            f"Termin platnosci {offer.payment_terms_days} dni przekracza limit "
            f"{RISKY_PAYMENT_TERMS_MIN} dni - flaga ryzyka finansowego wymaga eskalacji "
            f"niezaleznie od rabatu. Najblizsze precedensy: {top_ids}."
        )
    elif offer.discount_pct <= DISCOUNT_AUTO_APPROVE_MAX:
        decision, confidence = "approve", 0.95
        reasoning = (
            f"Rabat {offer.discount_pct}% miesci sie w progu automatycznej akceptacji "
            f"(<= {DISCOUNT_AUTO_APPROVE_MAX}%). Warunki spójne z precedensami: {top_ids}."
        )
    elif offer.discount_pct <= DISCOUNT_ESCALATE_MIN:
        if precedent is not None:
            decision, confidence = "approve", 0.8
            reasoning = (
                f"Rabat {offer.discount_pct}% w widelkach {DISCOUNT_AUTO_APPROVE_MAX}-"
                f"{DISCOUNT_ESCALATE_MIN}% z precedensem: kontrakt {precedent.contract_id} "
                f"(rabat {precedent.discount_pct}%, wolumen {precedent.volume}) zatwierdzony - "
                f"'{precedent.approval_notes[:120]}'."
            )
        elif offer.payment_terms_days <= FAST_PAYMENT_TERMS_MAX:
            decision, confidence = "counter_propose", 0.7
            counter = CounterProposal(
                discount_pct=DISCOUNT_AUTO_APPROVE_MAX,
                payment_terms_days=min(offer.payment_terms_days, FAST_PAYMENT_TERMS_MAX),
                rationale=(
                    f"Brak precedensu dla rabatu {offer.discount_pct}% przy tym wolumenie; "
                    f"proponujemy rabat {DISCOUNT_AUTO_APPROVE_MAX}% zgodny z progiem "
                    f"automatycznej akceptacji."
                ),
            )
            reasoning = (
                f"Rabat {offer.discount_pct}% wymaga precedensu, ktorego brak w bazie "
                f"(najblizsze: {top_ids}). Szybki termin platnosci pozwala na kontrpropozycje "
                f"zamiast eskalacji."
            )
        else:
            decision, confidence = "escalate", 0.75
            reasoning = (
                f"Rabat {offer.discount_pct}% w widelkach wymagajacych precedensu - brak "
                f"odpowiedniego w bazie (najblizsze: {top_ids}), a termin "
                f"{offer.payment_terms_days} dni nie kompensuje ryzyka."
            )
    else:  # discount > DISCOUNT_ESCALATE_MIN
        if offer.volume > HIGH_VOLUME_THRESHOLD and offer.payment_terms_days <= FAST_PAYMENT_TERMS_MAX:
            decision, confidence = "approve", 0.75
            reasoning = (
                f"Rabat {offer.discount_pct}% powyzej progu {DISCOUNT_ESCALATE_MIN}%, ale "
                f"wolumen {offer.volume} > {HIGH_VOLUME_THRESHOLD} i termin "
                f"{offer.payment_terms_days} dni <= {FAST_PAYMENT_TERMS_MAX} kompensuja ryzyko "
                f"zgodnie z polityka. Precedensy: {top_ids}."
            )
        elif offer.discount_pct <= DISCOUNT_ESCALATE_MIN + 4 and offer.volume >= 250:
            decision, confidence = "counter_propose", 0.65
            counter = CounterProposal(
                discount_pct=DISCOUNT_ESCALATE_MIN,
                payment_terms_days=min(offer.payment_terms_days, FAST_PAYMENT_TERMS_MAX),
                rationale=(
                    f"Oferta blisko akceptowalnych warunkow - rabat {DISCOUNT_ESCALATE_MIN}% "
                    f"i termin {min(offer.payment_terms_days, FAST_PAYMENT_TERMS_MAX)} dni "
                    f"miesci sie w polityce przy tym wolumenie."
                ),
            )
            reasoning = (
                f"Rabat {offer.discount_pct}% nieznacznie przekracza prog "
                f"{DISCOUNT_ESCALATE_MIN}% przy srednim wolumenie {offer.volume} - zamiast "
                f"eskalacji proponujemy korekte warunkow. Precedensy: {top_ids}."
            )
        else:
            decision, confidence = "escalate", 0.85
            reasoning = (
                f"Rabat {offer.discount_pct}% znaczaco przekracza prog "
                f"{DISCOUNT_ESCALATE_MIN}%, a wolumen {offer.volume} nie spelnia warunku "
                f"kompensacji (> {HIGH_VOLUME_THRESHOLD} jednostek przy terminie <= "
                f"{FAST_PAYMENT_TERMS_MAX} dni). Wymagana eskalacja. Precedensy: {top_ids}."
            )

    return EvaluationResult(
        decision=decision,
        confidence=confidence,
        reasoning=reasoning + " [Tryb demo: ocena regulowa bez LLM]",
        policy_flags=flags,
        counter_proposal=counter,
        similar_contracts=[
            SimilarContract(
                contract_id=c.contract_id,
                similarity_score=c.similarity_score,
                why_relevant=(
                    f"Zblizone parametry: rabat {c.discount_pct}%, termin "
                    f"{c.payment_terms_days} dni, wolumen {c.volume}; status: "
                    f"{'zatwierdzony' if c.approved else 'odrzucony/eskalowany'}."
                ),
            )
            for c in precedents[:3]
        ],
    )
