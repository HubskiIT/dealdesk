"""Uruchamialny skrypt budujacy indeks wektorowy od zera.

Usage:
    python scripts/build_index.py
"""

import sys

from dotenv import load_dotenv

load_dotenv()

# Umozliwia uruchomienie jako `python scripts/build_index.py` z roota repo.
sys.path.insert(0, ".")

from pipeline.ingest import build_index  # noqa: E402


def main():
    n = build_index(reset=True)
    if n == 0:
        print("Uwaga: zaindeksowano 0 kontraktow.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
