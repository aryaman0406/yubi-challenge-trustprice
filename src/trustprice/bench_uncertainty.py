"""Reproducible 4-seed uncertainty calibration benchmark (not invoked by make run)."""

from __future__ import annotations

import time

from trustprice.data import generate_synthetic_market
from trustprice.uncertainty import evaluate_uncertainty


def main() -> None:
    seeds = (42, 101, 202, 303)
    t_total0 = time.perf_counter()
    for seed in seeds:
        market = generate_synthetic_market(seed=seed, n_bonds=120)
        rep = evaluate_uncertainty(market)
        print(f"\n=== UNCERTAINTY SEED {seed} (elapsed={rep.elapsed_sec:.2f}s, staleness_c={rep.staleness_coef:.4f}) ===")
        print("Calibration sources:", rep.calibration_sources)
        if seed == 42:
            print("--- Observed Test Trades (80/90/95%, non-rating slices) ---")
            obs_sub = rep.obs_metrics[~rep.obs_metrics["group"].str.startswith("rating:")]
            print(obs_sub.to_string(index=False))
            print("--- Hidden Evaluation Truth (80/90/95%, non-rating slices) ---")
            tr_sub = rep.truth_metrics[~rep.truth_metrics["group"].str.startswith("rating:")]
            print(tr_sub.to_string(index=False))
        else:
            print("--- Observed Overall ---")
            print(rep.obs_metrics[rep.obs_metrics["group"] == "overall"].to_string(index=False))
            print("--- Truth Overall ---")
            print(rep.truth_metrics[rep.truth_metrics["group"] == "overall"].to_string(index=False))

    print(f"\nTotal 4-seed uncertainty benchmark time: {time.perf_counter() - t_total0:.2f}s")


if __name__ == "__main__":
    main()
