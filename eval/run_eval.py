"""Run data/test_cases.csv through the pipeline and compute decision accuracy.

Usage:
    python eval/run_eval.py

Zapisuje raport do eval/eval_report.md (rozbieznosci + accuracy).
"""

import csv
import os
import sys

from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, ".")

from pipeline.demo import is_demo_mode  # noqa: E402
from pipeline.evaluator import evaluate_offer  # noqa: E402
from pipeline.schema import Offer  # noqa: E402

TEST_CASES_CSV = "data/test_cases.csv"
REPORT_PATH = "eval/eval_report.md"


def _load_cases() -> list[dict]:
    with open(TEST_CASES_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main():
    if not is_demo_mode() and not (
        os.environ.get("ANTHROPIC_API_KEY") and os.environ.get("OPENAI_API_KEY")
    ):
        print(
            "ERROR: ustaw ANTHROPIC_API_KEY i OPENAI_API_KEY w .env, "
            "albo uruchom w trybie demo: DEALDESK_DEMO=1 python eval/run_eval.py",
            file=sys.stderr,
        )
        sys.exit(1)

    if is_demo_mode():
        print("Tryb demo: ocena regulowa bez wywolan API (baseline).")

    cases = _load_cases()
    results = []
    correct = 0

    for i, case in enumerate(cases, 1):
        offer = Offer(
            client_name=case["client_name"],
            product=case["product"],
            discount_pct=float(case["discount_pct"]),
            payment_terms_days=int(case["payment_terms_days"]),
            volume=int(case["volume"]),
            contract_value=float(case["contract_value"]),
        )
        expected = case["expected_decision"].strip()
        try:
            res = evaluate_offer(offer)
            actual = res.decision
        except Exception as e:  # noqa: BLE001
            actual = f"ERROR: {e}"

        ok = actual == expected
        correct += int(ok)
        results.append({
            "case_id": case["case_id"],
            "expected": expected,
            "actual": actual,
            "ok": ok,
            "note": case.get("note", ""),
        })
        print(f"[{i}/{len(cases)}] {case['case_id']}: oczekiwano={expected}, otrzymano={actual} "
              f"{'OK' if ok else 'MISMATCH'}")

    accuracy = correct / len(cases) if cases else 0.0
    _write_report(results, accuracy)
    print(f"\nAccuracy: {correct}/{len(cases)} = {accuracy:.1%}")
    print(f"Raport: {REPORT_PATH}")


def _write_report(results: list[dict], accuracy: float):
    lines = [
        "# Raport ewaluacji DealDesk\n",
        f"**Accuracy:** {accuracy:.1%} ({sum(r['ok'] for r in results)}/{len(results)})\n",
        "| case_id | oczekiwano | otrzymano | zgodnosc | uwaga |",
        "|---|---|---|---|---|",
    ]
    for r in results:
        mark = "✅" if r["ok"] else "❌"
        lines.append(f"| {r['case_id']} | {r['expected']} | {r['actual']} | {mark} | {r['note']} |")

    mismatches = [r for r in results if not r["ok"]]
    if mismatches:
        lines.append("\n## Rozbieznosci\n")
        for r in mismatches:
            lines.append(f"- **{r['case_id']}**: oczekiwano `{r['expected']}`, otrzymano `{r['actual']}` — {r['note']}")

    os.makedirs("eval", exist_ok=True)
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
