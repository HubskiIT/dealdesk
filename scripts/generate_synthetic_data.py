"""Generate a synthetic dataset of historical B2B contracts using the Claude API.

Usage:
    python scripts/generate_synthetic_data.py [--n 45]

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

import anthropic
from dotenv import load_dotenv

load_dotenv()

INDUSTRIES = [
    "SaaS B2B (narzedzia do zarzadzania projektami)",
    "Cyberbezpieczenstwo (ochrona endpointow)",
    "Logistyka i dostawy",
    "Uslugi chmurowe / infrastruktura IT",
    "HR-tech (rekrutacja i onboarding)",
    "Fintech (platnosci B2B)",
    "Marketing automation",
    "Produkcja przemyslowa (czesci zamienne)",
    "Edukacja korporacyjna / e-learning",
    "Analityka danych i BI",
]

PRODUCTS = [
    "licencja SaaS (subskrypcja roczna)",
    "wsparcie techniczne premium",
    "wdrozenie i integracja systemu",
    "dostawa sprzetu i serwis",
    "platforma szkoleniowa (per uzytkownik)",
    "abonament API (limit zapytan miesiecznych)",
]

SYSTEM_PROMPT = """Jestes generatorem realistycznych, syntetycznych danych do demo systemu \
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
  "approval_notes": "string - 1-2 zdania uzasadnienia decyzji, konkretne i realistyczne. \
Jesli approved=false, wyjasnij dlaczego odrzucono/eskalowano (np. zbyt wysoki rabat bez \
odpowiadajacego wolumenu, zbyt dlugi termin platnosci, brak precedensu).",
  "date": "YYYY-MM-DD w zakresie 2023-01-01 do 2025-12-31",
  "contract_text": "string - 2-4 akapity w stylu wewnetrznej notatki/umowy B2B, opisujace \
klienta, zakres uslug, warunki (rabat, termin platnosci, wolumen) i kontekst negocjacji. \
Pisz naturalnie, jakby to byl fragment prawdziwego dokumentu handlowego."
}

Zasady:
- Rozklad rabatow (discount_pct) powinien pokrywac cala przestrzen 0-35%, w tym przypadki brzegowe.
- Okolo 15% przypadkow powinno miec approved=false.
- Dla approved=false zawsze podaj konkretny powod zwiazany z polityka cenowa firmy (np. rabat >20% \
bez wystarczajacego wolumenu, termin platnosci >60 dni bez uzasadnienia biznesowego).
- Unikaj oczywistych, szablonowych sformulowan - kazdy kontrakt ma miec inny kontekst i niuans, \
zeby dane nie byly "zbyt latwe" do oceny.
- Nie dodawaj zadnego tekstu poza pojedynczym obiektem JSON."""


def generate_one(client: anthropic.Anthropic, industry: str, product: str, force_rejected: bool) -> dict:
    user_prompt = (
        f"Wygeneruj jeden syntetyczny kontrakt B2B dla branzy: {industry}.\n"
        f"Produkt/usluga: {product}.\n"
    )
    if force_rejected:
        user_prompt += "Ten przypadek MUSI miec approved=false, z konkretnym powodem odrzucenia/eskalacji.\n"
    else:
        user_prompt += "Ten przypadek powinien miec approved=true (typowa, zaakceptowana oferta).\n"

    resp = client.messages.create(
        model="claude-sonnet-4-5-20250929",
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )
    text = resp.content[0].text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
    return json.loads(text)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=45, help="Number of contracts to generate")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ERROR: ANTHROPIC_API_KEY not set (check your .env file).", file=sys.stderr)
        sys.exit(1)

    random.seed(args.seed)
    client = anthropic.Anthropic()

    os.makedirs("data/raw_contracts", exist_ok=True)

    n_rejected = max(1, round(args.n * 0.15))
    rejected_flags = [True] * n_rejected + [False] * (args.n - n_rejected)
    random.shuffle(rejected_flags)

    rows = []
    for i in range(args.n):
        industry = random.choice(INDUSTRIES)
        product = random.choice(PRODUCTS)
        contract_id = f"C{i+1:03d}"
        print(f"[{i+1}/{args.n}] Generating {contract_id} ({industry}, rejected={rejected_flags[i]})...")

        try:
            data = generate_one(client, industry, product, rejected_flags[i])
        except Exception as e:
            print(f"  FAILED: {e} -- skipping", file=sys.stderr)
            continue

        raw_text_path = f"data/raw_contracts/{contract_id}.txt"
        with open(raw_text_path, "w", encoding="utf-8") as f:
            f.write(data.get("contract_text", ""))

        rows.append({
            "contract_id": contract_id,
            "client_name": data.get("client_name", ""),
            "product": data.get("product", product),
            "discount_pct": data.get("discount_pct", 0),
            "payment_terms_days": data.get("payment_terms_days", 0),
            "volume": data.get("volume", 0),
            "contract_value": data.get("contract_value", 0),
            "approved": data.get("approved", True),
            "approval_notes": data.get("approval_notes", ""),
            "date": data.get("date", ""),
            "raw_text_path": raw_text_path,
        })

    fieldnames = [
        "contract_id", "client_name", "product", "discount_pct", "payment_terms_days",
        "volume", "contract_value", "approved", "approval_notes", "date", "raw_text_path",
    ]
    with open("data/contracts.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nDone. Wrote {len(rows)} contracts to data/contracts.csv and data/raw_contracts/.")


if __name__ == "__main__":
    main()
