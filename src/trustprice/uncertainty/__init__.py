"""Conformal uncertainty calibration and quantile baseline."""

from trustprice.uncertainty.conformal import (
    COVERAGE_LEVELS,
    SIGMA_FLOOR_BPS,
    AdaptiveConformalUpdater,
    SigmaEstimator,
    SplitConformalCalibrator,
    SpreadInterval,
    finite_sample_quantile,
    spread_bounds_to_price_bounds,
)
from trustprice.uncertainty.evaluate import UncertaintyReport, evaluate_uncertainty, winkler_score
from trustprice.uncertainty.quantile_baseline import UncalibratedQuantileModel
from trustprice.uncertainty.refusal import (
    Decision,
    DecisionResult,
    RefusalThresholds,
    evaluate_decision,
    fit_refusal_thresholds,
    summarize_refusal_performance,
)

__all__ = [
    "COVERAGE_LEVELS",
    "SIGMA_FLOOR_BPS",
    "AdaptiveConformalUpdater",
    "Decision",
    "DecisionResult",
    "RefusalThresholds",
    "SigmaEstimator",
    "SplitConformalCalibrator",
    "SpreadInterval",
    "UncertaintyReport",
    "UncalibratedQuantileModel",
    "evaluate_decision",
    "evaluate_uncertainty",
    "finite_sample_quantile",
    "fit_refusal_thresholds",
    "spread_bounds_to_price_bounds",
    "summarize_refusal_performance",
    "winkler_score",
]
