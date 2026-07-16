"""Evaluation orchestration: retrieve precedents -> build prompt -> LLM -> validate.

Main entry point: evaluate_offer(offer) -> EvaluationResult.

With DEALDESK_DEMO=1 the whole pipeline runs locally (rule-based, no API calls)
via pipeline.demo -- see that module for details.
"""

from __future__ import annotations

from pipeline import llm_client
from pipeline.demo import evaluate_offer_demo, is_demo_mode
from pipeline.policy import POLICY_TEXT, policy_flags
from pipeline.retriever import find_similar_contracts
from pipeline.schema import EvaluationResult, Offer, RetrievedContract, SimilarContract

SYSTEM_PROMPT_TEMPLATE = """\
Jestes analitykiem polityki cenowej w firmie B2B. Twoje zadanie: ocenic nowa oferte
handlowa wzgledem polityki firmy i historycznych precedensow.

{policy_text}

Zasady oceny:
- Wybierz decyzje: "approve" (zatwierdz), "escalate" (eskaluj) lub "counter_propose" (kontrpropozycja).
- Uzasadnienie MUSI odwolywac sie do konkretnych ID kontraktow z listy precedensow.
- Pole counter_proposal wypelnij TYLKO gdy decision == "counter_propose".
- W similar_contracts wskaz precedensy, ktore realnie wplynely na decyzje, z krotkim wyjasnieniem powiazania.
- Badz zwiezly i konkretny; opieraj sie na danych liczbowych oferty i precedensach.
"""

USER_PROMPT_TEMPLATE = """\
Najbardziej podobne historyczne kontrakty (precedensy):
{retrieved_contracts}

Wstepne flagi polityki (wyliczone regulami, do rozwazenia w ocenie):
{prelim_flags}

Nowa oferta do oceny:
{offer_block}

Ocen oferte i zapisz wynik przez narzedzie zapisz_ocene_oferty.
"""


def _format_contract(c: RetrievedContract) -> str:
    status = "ZATWIERDZONY" if c.approved else "ODRZUCONY/ESKALOWANY"
    return (
        f"[{c.contract_id}] {c.client_name} | {c.product} | "
        f"rabat {c.discount_pct}%, termin {c.payment_terms_days} dni, wolumen {c.volume}, "
        f"wartosc {c.contract_value} PLN | status: {status} | "
        f"podobienstwo: {c.similarity_score}\n"
        f"    Notatka decyzyjna: {c.approval_notes}"
    )


def _format_offer(offer: Offer) -> str:
    return (
        f"Klient: {offer.client_name}\n"
        f"Produkt: {offer.product}\n"
        f"Rabat: {offer.discount_pct}%\n"
        f"Termin platnosci: {offer.payment_terms_days} dni\n"
        f"Wolumen: {offer.volume} jednostek\n"
        f"Wartosc kontraktu: {offer.contract_value} PLN"
    )


def evaluate_offer(offer: Offer, k: int = 5) -> EvaluationResult:
    """Full offer evaluation: retrieve precedents, build prompt, call LLM, validate."""
    if is_demo_mode():
        return evaluate_offer_demo(offer, k=k)

    contracts = find_similar_contracts(offer, k=k)

    retrieved_block = (
        "\n".join(_format_contract(c) for c in contracts)
        if contracts
        else "(brak precedensow w bazie)"
    )
    prelim = policy_flags(offer.discount_pct, offer.payment_terms_days, offer.volume)
    prelim_block = "\n".join(f"- {f}" for f in prelim) if prelim else "(brak)"

    system_prompt = SYSTEM_PROMPT_TEMPLATE.format(policy_text=POLICY_TEXT)
    user_prompt = USER_PROMPT_TEMPLATE.format(
        retrieved_contracts=retrieved_block,
        prelim_flags=prelim_block,
        offer_block=_format_offer(offer),
    )

    result = llm_client.evaluate(system_prompt, user_prompt)

    # Backfill similarity scores from the retriever where the model left them empty.
    score_by_id = {c.contract_id: c.similarity_score for c in contracts}
    for sc in result.similar_contracts:
        if sc.contract_id in score_by_id and not sc.similarity_score:
            sc.similarity_score = score_by_id[sc.contract_id]

    # Guarantee: if the model cited no precedents, fall back to the retriever's top-k.
    if not result.similar_contracts and contracts:
        result.similar_contracts = [
            SimilarContract(
                contract_id=c.contract_id,
                similarity_score=c.similarity_score,
                why_relevant="Precedens najbardziej zblizony wektorowo do oferty.",
            )
            for c in contracts[:3]
        ]

    return result
