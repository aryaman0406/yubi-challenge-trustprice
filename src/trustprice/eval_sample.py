"""End-to-end sample evaluation entrypoint for TrustPrice (SYNTHETIC DATA, seed=42)."""

from __future__ import annotations

import math
import sys
import time
from datetime import date

import numpy as np

from trustprice.data import DEFAULT_CAL_END_DATE, DEFAULT_TRAIN_END_DATE, generate_synthetic_market
from trustprice.models import (
    BondQuery,
    MonotonicSpreadModel,
    TradeHistoryIndex,
    build_bond_specs,
    build_daily_curves,
    build_rating_timeline,
    point_in_time_rating,
    solve_observed_trade_spreads,
)
from trustprice.models.features import FEATURE_COLUMNS
from trustprice.models.ml_model import _build_ladder_features_for_query
from trustprice.uncertainty import (
    COVERAGE_LEVELS,
    SigmaEstimator,
    SplitConformalCalibrator,
    evaluate_uncertainty,
    spread_bounds_to_price_bounds,
)


def main() -> int:
    """Run end-to-end seed=42 pipeline: generate -> train -> calibrate -> evaluate."""
    seed = 42
    t0 = time.perf_counter()
    print(f"[TrustPrice] Running end-to-end sample evaluation (SYNTHETIC DATA, seed={seed})...")

    t_gen0 = time.perf_counter()
    market = generate_synthetic_market(seed=seed, n_bonds=120)
    t_gen = time.perf_counter() - t_gen0

    t_eval0 = time.perf_counter()
    rep = evaluate_uncertainty(market)
    t_eval = time.perf_counter() - t_eval0

    if rep.obs_metrics.empty or rep.truth_metrics.empty:
        print("[TrustPrice] ERROR: Empty evaluation metrics", file=sys.stderr)
        return 1

    print(
        f"[TrustPrice] Stage timings: generate={t_gen:.2f}s, "
        f"train+calibrate+evaluate={t_eval:.2f}s, total={time.perf_counter() - t0:.2f}s"
    )
    print(f"[TrustPrice] Staleness coef c={rep.staleness_coef:.4f}, cal_sources={rep.calibration_sources}")
    print("[TrustPrice] Observed Test Coverage (overall):")
    ov = rep.obs_metrics[rep.obs_metrics["group"] == "overall"]
    print(ov.to_string(index=False))
    print(f"[TrustPrice] Sample evaluation complete in {time.perf_counter() - t0:.2f}s.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
