"""Reproducible 4-seed refusal evaluation benchmark (not invoked by make run)."""

from __future__ import annotations

import pandas as pd

from trustprice.api.service import TrustPriceEngine


def main() -> None:
    print("# Refusal Evaluation (4 Seeds: 42, 101, 202, 303)")
    print("Command: `PYTHONPATH=src python -m trustprice.bench_refusal`")
    for seed in (42, 101, 202, 303):
        eng = TrustPriceEngine.build_from_seed(seed=seed)
        print(f"\n=== REFUSAL SEED {seed} ===")
        print(pd.DataFrame(eng.refusal_period_summary).to_string(index=False))
        if seed == 42:
            print("--- Refusal Curve (seed=42) ---")
            print(pd.DataFrame(eng.refusal_curve).to_string(index=False))


if __name__ == "__main__":
    main()
