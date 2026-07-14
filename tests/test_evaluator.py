"""Testy jednostkowe nie wymagajace wywolan API (policy + schema + formatowanie)."""

import sys

sys.path.insert(0, ".")

from pipeline.policy import (  # noqa: E402
    DISCOUNT_AUTO_APPROVE_MAX,
    policy_flags,
)
from pipeline.schema import CounterProposal, EvaluationResult, Offer  # noqa: E402


def test_low_discount_no_flags():
    assert policy_flags(DISCOUNT_AUTO_APPROVE_MAX, 30, 100) == []


def test_mid_discount_requires_precedent():
    flags = policy_flags(15, 30, 100)
    assert any("precedens" in f.lower() for f in flags)


def test_high_discount_escalates_without_volume():
    flags = policy_flags(25, 45, 100)
    assert any("eskalacja" in f.lower() for f in flags)


def test_high_discount_compensated_by_volume_and_terms():
    flags = policy_flags(25, 30, 800)
    assert any("kompensowany" in f.lower() for f in flags)


def test_long_payment_terms_flag():
    flags = policy_flags(5, 75, 100)
    assert any("ryzyko finansowe" in f.lower() for f in flags)


def test_offer_description_contains_key_fields():
    offer = Offer(
        client_name="Acme",
        product="SaaS",
        discount_pct=15,
        payment_terms_days=45,
        volume=300,
        contract_value=180000,
    )
    desc = offer.to_description()
    assert "15" in desc and "45" in desc and "300" in desc


def test_evaluation_result_validates():
    res = EvaluationResult(
        decision="counter_propose",
        confidence=0.8,
        reasoning="Odwolanie do C001.",
        policy_flags=["flaga"],
        counter_proposal=CounterProposal(discount_pct=12, payment_terms_days=30, rationale="ok"),
    )
    assert res.decision == "counter_propose"
    assert res.counter_proposal.discount_pct == 12
