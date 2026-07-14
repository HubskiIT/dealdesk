"""Pricing policy rules for DealDesk. Encodes discount/payment-term thresholds
used both to steer synthetic data generation and to inform the LLM prompt."""

POLICY_TEXT = """\
Polityka cenowa firmy:
- Rabat <= 10%: automatyczna akceptacja, nie wymaga eskalacji.
- Rabat 10-20%: wymaga precedensu z podobnym klientem/wolumenem; w przeciwnym razie eskalacja.
- Rabat > 20%: domyslnie eskalacja do dyrektora sprzedazy, chyba ze wolumen jest wysoki (>500 jednostek)
  i termin platnosci <= 30 dni - wtedy mozliwa akceptacja lub kontrpropozycja.
- Termin platnosci > 60 dni: flaga ryzyka finansowego niezaleznie od wysokosci rabatu, wymaga uzasadnienia.
- Kontrpropozycja jest odpowiednia, gdy oferta jest bliska akceptowalnej, ale jeden parametr
  (rabat lub termin platnosci) przekracza prog - sugerujemy skorygowane warunki zamiast twardej odmowy.
"""

DISCOUNT_AUTO_APPROVE_MAX = 10.0
DISCOUNT_ESCALATE_MIN = 20.0
HIGH_VOLUME_THRESHOLD = 500
FAST_PAYMENT_TERMS_MAX = 30
RISKY_PAYMENT_TERMS_MIN = 60


def policy_flags(discount_pct: float, payment_terms_days: int, volume: int) -> list[str]:
    """Return a list of human-readable policy flags triggered by the offer."""
    flags = []
    if discount_pct > DISCOUNT_ESCALATE_MIN:
        if volume > HIGH_VOLUME_THRESHOLD and payment_terms_days <= FAST_PAYMENT_TERMS_MAX:
            flags.append("Wysoki rabat, ale kompensowany wolumenem i szybkim terminem platnosci.")
        else:
            flags.append(f"Rabat {discount_pct}% przekracza prog {DISCOUNT_ESCALATE_MIN}% - domyslnie eskalacja.")
    elif discount_pct > DISCOUNT_AUTO_APPROVE_MAX:
        flags.append(f"Rabat {discount_pct}% wymaga precedensu z podobnym klientem/wolumenem.")

    if payment_terms_days > RISKY_PAYMENT_TERMS_MIN:
        flags.append(f"Termin platnosci {payment_terms_days} dni > {RISKY_PAYMENT_TERMS_MIN} - ryzyko finansowe.")

    return flags
