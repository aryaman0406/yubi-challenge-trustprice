"""Spread estimation models (comparable matrix baseline and monotonic gradient-boosted trees)."""

from trustprice.models.baseline import (
    ComparableRecord,
    BaselinePrediction,
    MatrixBaselineModel,
    project_monotonic_ladder,
)
from trustprice.models.evaluate import EvaluationReport, evaluate_spread_models
from trustprice.models.features import (
    FEATURE_COLUMNS,
    SolvedTradesResult,
    TradeHistoryIndex,
    build_bond_specs,
    build_daily_curves,
    build_rating_timeline,
    point_in_time_rating,
    solve_observed_trade_spreads,
)
from trustprice.models.ml_model import BondQuery, MonotonicSpreadModel, SpreadPrediction

__all__ = [
    "BaselinePrediction",
    "BondQuery",
    "ComparableRecord",
    "EvaluationReport",
    "FEATURE_COLUMNS",
    "MatrixBaselineModel",
    "MonotonicSpreadModel",
    "SolvedTradesResult",
    "SpreadPrediction",
    "TradeHistoryIndex",
    "build_bond_specs",
    "build_daily_curves",
    "build_rating_timeline",
    "evaluate_spread_models",
    "point_in_time_rating",
    "project_monotonic_ladder",
    "solve_observed_trade_spreads",
]
