# DealDesk

Agent do oceny ofert handlowych B2B względem historii kontraktów firmy i polityki cenowej.
Handlowiec podaje parametry oferty, system znajduje podobne wcześniejsze kontrakty (RAG)
i zwraca rekomendację: **zatwierdź / eskaluj / kontrpropozycja**, z uzasadnieniem
i odnośnikami do precedensów.

> Projekt portfolio — priorytet: działające demo end-to-end (UI + wynik), a nie produkcyjna skalowalność.

## Jak to działa

```
[Streamlit UI] → [evaluator] → [retriever] → [Chroma vector DB]
                       ↓
                 [llm_client] → [Claude API, structured output]
                       ↓
        [JSON: decyzja + uzasadnienie + precedensy] → [UI]
```

- **Retrieval hybrydowy**: pre-filtr metadanych (zbliżony wolumen) + wektorowy similarity search po opisie oferty.
- **Structured output**: wymuszony przez natywny tool use Claude API, walidowany przez Pydantic (`EvaluationResult`).
- **Polityka cenowa**: progi rabatów i terminów płatności w [`pipeline/policy.py`](pipeline/policy.py).

## Wymagania

- Python 3.11+
- Klucze API: `ANTHROPIC_API_KEY` (Claude) oraz `OPENAI_API_KEY` (embeddingi `text-embedding-3-small`)

## Uruchomienie od zera (<10 min)

```bash
# 1. Zależności
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Klucze API
cp .env.example .env
# uzupełnij ANTHROPIC_API_KEY i OPENAI_API_KEY w .env

# 3. Wygeneruj syntetyczne dane (~45 kontraktów)
python scripts/generate_synthetic_data.py

# 4. Zbuduj indeks wektorowy
python scripts/build_index.py

# 5. Uruchom UI
streamlit run app/main.py
```

## Ewaluacja

```bash
python eval/run_eval.py
```

Przepuszcza [`data/test_cases.csv`](data/test_cases.csv) (18 ofert testowych, w tym przypadki
brzegowe) przez pipeline, liczy accuracy zgodności decyzji i zapisuje raport do `eval/eval_report.md`.
Cel: >90% zgodności — jeśli niżej, dostrajamy prompt / `policy.py` / retrieval (k, filtrowanie metadanych).

## Testy jednostkowe

```bash
pytest tests/
```

Testują logikę polityki i modele danych bez wywołań API.

## Struktura repo

```
dealdesk/
├── data/
│   ├── raw_contracts/          # syntetyczne kontrakty (.txt) — generowane
│   ├── contracts.csv           # metadane kontraktów — generowane
│   └── test_cases.csv          # oferty testowe + oczekiwany werdykt
├── pipeline/
│   ├── policy.py               # reguły polityki cenowej
│   ├── schema.py               # modele Pydantic (Offer, EvaluationResult, ...)
│   ├── embeddings.py           # klient embeddingów (OpenAI)
│   ├── ingest.py               # parsowanie + embedding + zapis do Chroma
│   ├── retriever.py            # similarity search (hybrydowy)
│   ├── llm_client.py           # wrapper Claude API (tool use / structured output)
│   └── evaluator.py            # retrieval + prompt + walidacja → EvaluationResult
├── app/main.py                 # Streamlit UI
├── scripts/
│   ├── generate_synthetic_data.py
│   └── build_index.py
├── eval/run_eval.py            # accuracy na test_cases.csv
└── tests/test_evaluator.py
```

## Polityka cenowa (skrót)

| Warunek | Domyślna decyzja |
|---|---|
| Rabat ≤ 10% | automatyczna akceptacja |
| Rabat 10–20% | wymaga precedensu → w przeciwnym razie eskalacja |
| Rabat > 20% | eskalacja, chyba że wolumen > 500 i termin płatności ≤ 30 dni |
| Termin płatności > 60 dni | flaga ryzyka finansowego (niezależnie od rabatu) |

## Scenariusze demo

1. **Approve** — rabat 5%, termin 30 dni, wolumen 120 → czysta akceptacja.
2. **Escalate** — rabat 28%, termin 60 dni, wolumen 200 → za wysoki rabat bez wolumenu.
3. **Counter-propose** — rabat 22%, termin 50 dni, wolumen 300 → propozycja skorygowanych warunków.

## Poza zakresem MVP

Integracja ze Slackiem (n8n + FastAPI), prawdziwa integracja z CRM, autentykacja/multi-tenant,
fine-tuning — świadomie pominięte, opisane w specyfikacji jako nice-to-have.
