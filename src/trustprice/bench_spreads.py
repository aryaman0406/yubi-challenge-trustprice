"""Reproducible 4-seed walk-forward spread model benchmark (not invoked by make run)."""

from __future__ import annotations

import time

from trustprice.data import generate_synthetic_market
from trustprice.models import evaluate_spread_models


def main() -> None:
    seeds = (42, 101, 202, 303)
    t_total0 = time.perf_counter()
    for seed in seeds:
        t0 = time.perf_counter()
        market = generate_synthetic_market(seed=seed, n_bonds=120)
        rep = evaluate_spread_models(market)
        dt = time.perf_counter() - t0
        print(
            f"\n=== SEED {seed} (total={dt:.2f}s, train={rep.train_time_sec:.2f}s, "
            f"obs_inf={rep.obs_inference_time_sec:.2f}s, truth_inf={rep.truth_inference_time_sec:.2f}s, "
            f"failed_solver={rep.failed_solver_trades}) ==="
        )
        print(
            f"Isotonic changed rate: ML_obs={rep.ml_isotonic_changed_rate_obs:.3f}, "
            f"ML_truth={rep.ml_isotonic_changed_rate_truth:.3f}, "
            f"Base_truth={rep.baseline_isotonic_changed_rate_truth:.3f}"
        )
        if seed == 42:
            print("--- Observed Test Trade Spreads (bps) ---")
            print(rep.obs_metrics.to_string(index=False))
            print("--- Hidden Evaluation Truth (All Active Test Bond-Days, bps) ---")
            print(rep.truth_metrics.to_string(index=False))
        else:
            print("--- Observed Overall ---")
            print(rep.obs_metrics[rep.obs_metrics["group"] == "overall"].to_string(index=False))
            print("--- Truth Overall ---")
            print(rep.truth_metrics[rep.truth_metrics["group"] == "overall"].to_string(index=False))
        print("ML MAE losses vs Baseline:", rep.ml_losses if rep.ml_losses else "None")

    print(f"\nTotal 4-seed benchmark time: {time.perf_counter() - t_total0:.2f}s")


if __name__ == "__main__":
    main()
