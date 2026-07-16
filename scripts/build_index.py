"""Runnable script that builds the vector index from scratch.

Usage:
    python scripts/build_index.py
"""

import sys

from dotenv import load_dotenv

load_dotenv()

# Allows running as `python scripts/build_index.py` from the repo root.
sys.path.insert(0, ".")

from pipeline.ingest import build_index  # noqa: E402


def main():
    n = build_index(reset=True)
    if n == 0:
        print("Uwaga: zaindeksowano 0 kontraktow.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
