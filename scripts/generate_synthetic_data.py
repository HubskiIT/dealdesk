"""Generate a synthetic dataset of historical B2B contracts.

Two modes:
- LLM mode (default when ANTHROPIC_API_KEY is set): Claude generates varied,
  realistic contracts. Best quality, costs a few API calls.
- Offline mode (--offline, or automatic fallback when no API key): deterministic
  template-based generation with a fixed seed. Zero cost, fully reproducible --
  used to produce the sample dataset committed to the repo.

Usage:
    python scripts/generate_synthetic_data.py [--n 45] [--offline] [--seed 42]

Writes:
    data/contracts.csv
    data/raw_contracts/{contract_id}.txt
"""

import argparse
import csv
import json
import os
import random
import sys

from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, ".")

from pipeline.policy import (  # noqa: E402
    DISCOUNT_AUTO_APPROVE_MAX,
    DISCOUNT_ESCALATE_MIN,
    FAST_PAYMENT_TERMS_MAX,
    HIGH_VOLUME_THRESHOLD,
    RISKY_PAYMENT_TERMS_MIN,
)

INDUSTRIES = [
    ("SaaS B2B (narzedzia do zarzadzania projektami)", "TaskFlow", "ProjektHub"),
    ("Cyberbezpieczenstwo (ochrona endpointow)", "SecureNet", "CyberTarcza"),
    ("Logistyka i dostawy", "TransPol", "SzybkaPaczka"),
    ("Uslugi chmurowe / infrastruktura IT", "ChmuraPro", "DataCenter Plus"),
    ("HR-tech (rekrutacja i onboarding)", "KadryTech", "TalentBaza"),
    ("Fintech (platnosci B2B)", "PlatnosciPro", "FakturaPay"),
    ("Marketing automation", "MarketBot", "KampaniaMax"),
    ("Produkcja przemyslowa (czesci zamienne)", "StalMech", "CzesciPol"),
    ("Edukacja korporacyjna / e-learning", "SzkolPro", "WiedzaOnline"),
    ("Analityka danych i BI", "DataWiz", "AnalizaPlus"),
]

COMPANY_SUFFIXES = ["Sp. z o.o.", "S.A.", "Sp.k.", "Group", "Polska"]

PRODUCTS = [
    ("licencja SaaS (subskrypcja roczna)", 400, 900),      # (name, min/max unit price PLN)
    ("wsparcie techniczne premium", 250, 600),
    ("wdrozenie i integracja systemu", 800, 2000),
    ("dostawa sprzetu i serwis", 500, 1500),
    ("platforma szkoleniowa (per uzytkownik)", 150, 450),
    ("abonament API (limit zapytan miesiecznych)", 100, 350),
]

NEGOTIATION_CONTEXTS = [
    "Klient porownywal oferty trzech dostawcow i negocjowal glownie cene jednostkowa.",
    "Przedluzenie wspolpracy po pilotazu zakonczonym pozytywna ocena zespolu klienta.",
    "Nowy klient pozyskany na targach branzowych; zalezalo nam na referencji w tym sektorze.",
    "Klient wracajacy po dwoch latach przerwy, tym razem z wiekszym zespolem.",
    "Negocjacje trwaly szesc tygodni; klient wymagal dodatkowych gwarancji SLA.",
    "Oferta skladana w przetargu ograniczonym, konkurencja agresywnie zeszla z ceny.",
    "Klient strategiczny z potencjalem rozszerzenia na kolejne spolki grupy.",
    "Szybka transakcja pod koniec kwartalu; klientowi zalezalo na terminie wdrozenia.",
]

APPROVE_NOTE_TEMPLATES = [
    "Rabat {discount}% w granicach polityki, standardowe warunki platnosci ({terms} dni) - zatwierdzono bez eskalacji.",
    "Warunki zgodne z cennikiem i polityka rabatowa; wolumen {volume} jednostek uzasadnia udzielony rabat {discount}%.",
    "Zatwierdzono: rabat {discount}% ponizej progu eskalacji, klient o dobrej historii platnosci.",
    "Wysoki wolumen ({volume} jednostek) i termin platnosci {terms} dni kompensuja rabat {discount}% - zatwierdzono zgodnie z polityka.",
    "Precedens z podobnym klientem w tej samej branzy; warunki analogiczne, zatwierdzono na poziomie dyrektora regionu.",
]

REJECT_NOTE_TEMPLATES = [
    "Rabat {discount}% przekracza prog {esc_min}% bez odpowiadajacego wolumenu ({volume} jednostek) - eskalowano do dyrektora sprzedazy, oferta odrzucona.",
    "Termin platnosci {terms} dni powyzej limitu {risky_terms} dni bez uzasadnienia biznesowego - odrzucono po analizie ryzyka finansowego.",
    "Polaczenie rabatu {discount}% i terminu {terms} dni daje marze ponizej minimum; dyrektor sprzedazy nie zatwierdzil.",
    "Brak precedensu dla rabatu {discount}% w tym segmencie przy wolumenie {volume}; eskalacja zakonczona odmowa.",
]

CONTRACT_TEXT_TEMPLATE = """\
NOTATKA HANDLOWA - KONTRAKT {contract_id}

Klient: {client_name}, branza: {industry}.
Przedmiot umowy: {product}, wolumen {volume} jednostek, wartosc kontraktu {value:,.0f} PLN.

Warunki handlowe: rabat {discount}% od ceny cennikowej, termin platnosci {terms} dni
od daty wystawienia faktury. Umowa zawarta na okres 12 miesiecy z opcja przedluzenia.

Kontekst negocjacji: {context}

Decyzja: {decision_note}
Data podpisania / decyzji: {date}.
"""


# ---------------------------------------------------------------------------
# Offline (deterministic) generation
# ---------------------------------------------------------------------------

def generate_offline(n: int, seed: int) -> list[dict]:
    """Generate n contracts deterministically from templates (no API calls)."""
    rng = random.Random(seed)
    rows = []

    n_rejected = max(1, round(n * 0.15))
    rejected_flags = [True] * n_rejected + [False] * (n - n_rejected)
    rng.shuffle(rejected_flags)

    for i in range(n):
        contract_id = f"C{i+1:03d}"
        industry, brand_a, brand_b = rng.choice(INDUSTRIES)
        client_name = f"{rng.choice([brand_a, brand_b])} {rng.choice(COMPANY_SUFFIXES)}"
        product, price_lo, price_hi = rng.choice(PRODUCTS)
        volume = rng.choice([25, 50, 80, 120, 150, 200, 250, 300, 400, 500, 600, 800, 1000])
        unit_price = rng.uniform(price_lo, price_hi)
        force_rejected = rejected_flags[i]

        if force_rejected:
            # Rejected cases must plausibly violate policy: either an excessive
            # discount without volume, or risky payment terms.
            if rng.random() < 0.6:
                discount = round(rng.uniform(DISCOUNT_ESCALATE_MIN + 2, 35), 1)
                volume = rng.choice([25, 50, 80, 120, 150, 200])  # too low to compensate
                terms = rng.choice([30, 45, 60, 75])
            else:
                discount = round(rng.uniform(3, 18), 1)
                terms = rng.choice([70, 80, 90])
            note = rng.choice(REJECT_NOTE_TEMPLATES)
        else:
            # Approved cases: sample until conditions are consistent with policy.
            roll = rng.random()
            if roll < 0.45:
                discount = round(rng.uniform(0, DISCOUNT_AUTO_APPROVE_MAX), 1)
                terms = rng.choice([15, 21, 30, 45, 60])
            elif roll < 0.8:
                discount = round(rng.uniform(DISCOUNT_AUTO_APPROVE_MAX, DISCOUNT_ESCALATE_MIN), 1)
                terms = rng.choice([15, 30, 45, 60])
            else:
                # High discount justified by high volume + fast payment.
                discount = round(rng.uniform(DISCOUNT_ESCALATE_MIN, 32), 1)
                volume = rng.choice([600, 800, 1000])
                terms = rng.choice([15, 21, 30])
            note = rng.choice(APPROVE_NOTE_TEMPLATES)

        value = round(volume * unit_price * (1 - discount / 100), 2)
        date = f"{rng.randint(2023, 2025)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"

        approval_notes = note.format(
            discount=discount, terms=terms, volume=volume,
            esc_min=int(DISCOUNT_ESCALATE_MIN), risky_terms=RISKY_PAYMENT_TERMS_MIN,
            high_vol=HIGH_VOLUME_THRESHOLD, fast_terms=FAST_PAYMENT_TERMS_MAX,
        )
        contract_text = CONTRACT_TEXT_TEMPLATE.format(
            contract_id=contract_id, client_name=client_name, industry=industry,
            product=product, volume=volume, value=value, discount=discount,
            terms=terms, context=rng.choice(NEGOTIATION_CONTEXTS),
            decision_note=approval_notes, date=date,
        )

        rows.append({
            "contract_id": contract_id,
            "client_name": client_name,
            "product": product,
            "discount_pct": discount,
            "payment_terms_days": terms,
            "volume": volume,
            "contract_value": value,
            "approved": not force_rejected,
            "approval_notes": approval_notes,
            "date": date,
            "contract_text": contract_text,
        })

    return rows


# ---------------------------------------------------------------------------
# LLM generation (Claude API)
# ---------------------------------------------------------------------------

LLM_SYSTEM_PROMPT = """Jestes generatorem realistycznych, syntetycznych danych do demo systemu \
DealDesk oceniajacego oferty B2B. Tworzysz fikcyjne, ale realistyczne kontrakty handlowe \
w jezyku polskim, w stylu krotkiej notatki/umowy wewnetrznej dzialu sprzedazy.

Zwracasz WYLACZNIE poprawny JSON (bez markdown, bez dodatkowego tekstu) o schemacie:
{
  "client_name": "string - fikcyjna nazwa firmy klienta",
  "product": "string - jeden z podanych produktow",
  "discount_pct": liczba (0-35),
  "payment_terms_days": liczba calkowita (15-90),
  "volume": liczba calkowita (jednostki/licencje),
  "contract_value": liczba (PLN, realistyczna wzgledem wolumenu i produktu),
  "approved": true/false,
  "approval_notes": "string - 1-2 zdania uzasadnienia decyzji, konkretne i realistyczne.",
  "date": "YYYY-MM-DD w zakresie 2023-01-01 do 2025-12-31",
  "contract_text": "string - 2-4 akapity w stylu wewnetrznej notatki/umowy B2B."
}

Zasady:
- Dla approved=false zawsze podaj konkretny powod zwiazany z polityka cenowa firmy.
- Unikaj szablonowych sformulowan - kazdy kontrakt ma miec inny kontekst i niuans.
- Nie dodawaj zadnego tekstu poza pojedynczym obiektem JSON."""


def generate_llm(n: int, seed: int) -> list[dict]:
    """Generate n contracts via the Claude API (higher variety than templates)."""
    import anthropic

    rng = random.Random(seed)
    client = anthropic.Anthropic()

    n_rejected = max(1, round(n * 0.15))
    rejected_flags = [True] * n_rejected + [False] * (n - n_rejected)
    rng.shuffle(rejected_flags)

    rows = []
    for i in range(n):
        contract_id = f"C{i+1:03d}"
        industry = rng.choice(INDUSTRIES)[0]
        product = rng.choice(PRODUCTS)[0]
        print(f"[{i+1}/{n}] Generating {contract_id} ({industry}, rejected={rejected_flags[i]})...")

        user_prompt = (
            f"Wygeneruj jeden syntetyczny kontrakt B2B dla branzy: {industry}.\n"
            f"Produkt/usluga: {product}.\n"
            + ("Ten przypadek MUSI miec approved=false, z konkretnym powodem odrzucenia/eskalacji.\n"
               if rejected_flags[i]
               else "Ten przypadek powinien miec approved=true (typowa, zaakceptowana oferta).\n")
        )
        try:
            resp = client.messages.create(
                model="claude-sonnet-4-5-20250929",
                max_tokens=1024,
                system=LLM_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_prompt}],
            )
            text = resp.content[0].text.strip()
            if text.startswith("```"):
                text = text.strip("`")
                if text.startswith("json"):
                    text = text[4:]
            data = json.loads(text)
        except Exception as e:  # noqa: BLE001
            print(f"  FAILED: {e} -- skipping", file=sys.stderr)
            continue

        data["contract_id"] = contract_id
        rows.append(data)

    return rows


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def write_dataset(rows: list[dict]) -> None:
    os.makedirs("data/raw_contracts", exist_ok=True)

    fieldnames = [
        "contract_id", "client_name", "product", "discount_pct", "payment_terms_days",
        "volume", "contract_value", "approved", "approval_notes", "date", "raw_text_path",
    ]
    with open("data/contracts.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            raw_text_path = f"data/raw_contracts/{row['contract_id']}.txt"
            with open(raw_text_path, "w", encoding="utf-8") as tf:
                tf.write(row.get("contract_text", ""))
            writer.writerow({k: row.get(k, "") for k in fieldnames} | {"raw_text_path": raw_text_path})

    print(f"\nDone. Wrote {len(rows)} contracts to data/contracts.csv and data/raw_contracts/.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=45, help="Number of contracts to generate")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--offline", action="store_true",
                        help="Deterministic template-based generation (no API calls)")
    args = parser.parse_args()

    offline = args.offline or not os.environ.get("ANTHROPIC_API_KEY")
    if offline and not args.offline:
        print("ANTHROPIC_API_KEY not set -- falling back to offline template mode.")

    rows = generate_offline(args.n, args.seed) if offline else generate_llm(args.n, args.seed)
    write_dataset(rows)


if __name__ == "__main__":
    main()
