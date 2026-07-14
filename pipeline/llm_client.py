"""Wrapper na Claude API wymuszajacy ustrukturyzowany output przez tool use.

Uzywamy natywnego tool use Claude (tool_choice wymuszony), zeby model zwrocil
argumenty zgodne ze schematem EvaluationResult, ktore nastepnie walidujemy Pydantic.
"""

from __future__ import annotations

import json
import os

import anthropic
from pydantic import ValidationError

from pipeline.schema import EvaluationResult

MODEL = os.environ.get("DEALDESK_MODEL", "claude-sonnet-4-5-20250929")

# Schemat narzedzia = schemat EvaluationResult (sekcja 4.4).
EVALUATION_TOOL = {
    "name": "zapisz_ocene_oferty",
    "description": "Zapisz ustrukturyzowana ocene oferty handlowej wraz z uzasadnieniem i precedensami.",
    "input_schema": {
        "type": "object",
        "properties": {
            "decision": {
                "type": "string",
                "enum": ["approve", "escalate", "counter_propose"],
                "description": "Decyzja: approve (zatwierdz), escalate (eskaluj), counter_propose (kontrpropozycja).",
            },
            "confidence": {
                "type": "number",
                "minimum": 0,
                "maximum": 1,
                "description": "Pewnosc decyzji w zakresie 0-1.",
            },
            "reasoning": {
                "type": "string",
                "description": "Uzasadnienie decyzji. MUSI odwolywac sie do konkretnych ID kontraktow-precedensow.",
            },
            "policy_flags": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Lista flag polityki cenowej uruchomionych przez oferte.",
            },
            "counter_proposal": {
                "type": "object",
                "description": "Wypelnij TYLKO gdy decision == 'counter_propose'.",
                "properties": {
                    "discount_pct": {"type": "number"},
                    "payment_terms_days": {"type": "integer"},
                    "rationale": {"type": "string"},
                },
                "required": ["discount_pct", "payment_terms_days", "rationale"],
            },
            "similar_contracts": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "contract_id": {"type": "string"},
                        "similarity_score": {"type": "number"},
                        "why_relevant": {"type": "string"},
                    },
                    "required": ["contract_id", "why_relevant"],
                },
                "description": "Precedensy uzyte w ocenie, z wyjasnieniem powiazania.",
            },
        },
        "required": ["decision", "confidence", "reasoning", "policy_flags", "similar_contracts"],
    },
}

_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError("ANTHROPIC_API_KEY nie jest ustawiony (sprawdz plik .env).")
        _client = anthropic.Anthropic()
    return _client


def evaluate(system_prompt: str, user_prompt: str, max_retries: int = 1) -> EvaluationResult:
    """Wywolaj Claude z wymuszonym tool use i zwaliduj wynik jako EvaluationResult."""
    last_err: Exception | None = None
    for attempt in range(max_retries + 1):
        resp = _get_client().messages.create(
            model=MODEL,
            max_tokens=1500,
            system=system_prompt,
            tools=[EVALUATION_TOOL],
            tool_choice={"type": "tool", "name": EVALUATION_TOOL["name"]},
            messages=[{"role": "user", "content": user_prompt}],
        )
        tool_use = next((b for b in resp.content if b.type == "tool_use"), None)
        if tool_use is None:
            last_err = ValueError("Model nie zwrocil wywolania narzedzia.")
            continue
        try:
            return EvaluationResult.model_validate(tool_use.input)
        except ValidationError as e:
            last_err = e
            # Przy ponowieniu dolaczamy komunikat bledu do promptu.
            user_prompt = (
                f"{user_prompt}\n\nUWAGA: poprzednia odpowiedz nie przeszla walidacji: "
                f"{json.dumps(json.loads(e.json()), ensure_ascii=False)}. Popraw i zwroc ponownie."
            )

    raise RuntimeError(f"Nie udalo sie uzyskac poprawnego outputu po ponowieniach: {last_err}")
