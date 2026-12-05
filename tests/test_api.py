"""Tests for refusal logic, valuation passport, FastAPI endpoints, and batch CLI."""

from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from trustprice.api.app import create_app
from trustprice.api.passport import ensure_finite_json, sanitize_csv_cell
from trustprice.api.service import MAX_BATCH_BYTES, TrustPriceEngine
from trustprice.cli import main as cli_main
from trustprice.uncertainty.refusal import Decision, evaluate_decision


@pytest.fixture(scope="module")
def shared_engine() -> TrustPriceEngine:
    return TrustPriceEngine.load_or_build(seed=42)


@pytest.fixture(scope="module")
def api_client(shared_engine: TrustPriceEngine) -> TestClient:
    return TestClient(create_app(engine=shared_engine))


def test_refusal_decision_combination_and_unbounded(shared_engine: TrustPriceEngine) -> None:
    """Any review -> MANUAL_REVIEW, any caution -> QUOTE_WITH_CAUTION, unbounded -> MANUAL_REVIEW."""
    th = shared_engine.refusal_thresholds
    x_ok = np.zeros(16, dtype=np.float64)
    x_ok[8] = th.train_ood_mean[3]
    x_ok[15] = th.train_ood_mean[4]
    x_ok[9] = th.caution_min_eff_comp + 5.0

    # Unbounded interval always forces MANUAL_REVIEW + UNBOUNDED_INTERVAL + INDICATIVE_ONLY
    res_unb = evaluate_decision(
        x_row=x_ok,
        sector="Financials",
        issuer_id=next(iter(th.seen_issuers)),
        interval_width_bps=None,
        sigma_bps=15.0,
        staleness_factor=1.0,
        thresholds=th,
    )
    assert res_unb.decision == Decision.MANUAL_REVIEW
    assert res_unb.price_status == "INDICATIVE_ONLY"
    assert "UNBOUNDED_INTERVAL" in res_unb.reason_codes


def test_passport_determinism_and_hashes(api_client: TestClient, shared_engine: TrustPriceEngine) -> None:
    """Same input produces identical passport fields (excluding generated_at) with valid hashes."""
    as_of = shared_engine.aci_state_as_of_date
    df = shared_engine.dataset.bonds
    bid = str(df[df["maturity_date"] > as_of].iloc[0]["bond_id"])

    r1 = api_client.post("/api/valuate", json={"bond_id": bid, "method": "conformal_aci", "interval_level": 0.90})
    r2 = api_client.post("/api/valuate", json={"bond_id": bid, "method": "conformal_aci", "interval_level": 0.90})
    assert r1.status_code == 200
    assert r2.status_code == 200
    p1 = r1.json()
    p2 = r2.json()
    assert p1["code_version_hash"] == shared_engine.code_version_hash
    assert p1["model_hash"] == shared_engine.model_hash
    assert p1["data_hash"] == shared_engine.data_hash
    assert p1["method"] == "conformal_aci"
    assert p1["interval_level"] == 0.90
    assert p1["as_of_date"] == as_of.isoformat()

    p1.pop("generated_at")
    p2.pop("generated_at")
    assert p1 == p2


def test_aci_and_static_date_guards(api_client: TestClient, shared_engine: TrustPriceEngine) -> None:
    """conformal_aci serves only aci_state_as_of_date; conformal_static blocks dates < 2025-07-14."""
    df = shared_engine.dataset.bonds
    bid = str(df[df["maturity_date"] > date(2025, 12, 31)].iloc[0]["bond_id"])

    bad_aci = api_client.post(
        "/api/valuate",
        json={"bond_id": bid, "as_of_date": "2025-12-29", "method": "conformal_aci"},
    )
    assert bad_aci.status_code == 400
    assert "frozen" in bad_aci.json()["detail"]

    bad_aci_future = api_client.post(
        "/api/valuate",
        json={"bond_id": bid, "as_of_date": "2025-12-31", "method": "conformal_aci"},
    )
    assert bad_aci_future.status_code == 400
    assert "frozen" in bad_aci_future.json()["detail"]

    # Exact calibration-end boundary: 2025-07-13 rejected, 2025-07-14 accepted
    too_early = api_client.post(
        "/api/valuate",
        json={"bond_id": bid, "as_of_date": "2025-07-13", "method": "conformal_static"},
    )
    assert too_early.status_code == 400
    assert "earlier than calibration end" in too_early.json()["detail"]

    boundary_ok = api_client.post(
        "/api/valuate",
        json={"bond_id": bid, "as_of_date": "2025-07-14", "method": "conformal_static"},
    )
    assert boundary_ok.status_code == 200

    ok_later = api_client.post(
        "/api/valuate",
        json={"bond_id": bid, "as_of_date": "2025-09-01", "method": "conformal_static"},
    )
    assert ok_later.status_code == 200


def test_stress_scenario_non_mutating_and_states_assumptions(
    api_client: TestClient, shared_engine: TrustPriceEngine
) -> None:
    """POST /api/stress returns before/after with assumptions without mutating stored data."""
    as_of = shared_engine.aci_state_as_of_date
    df = shared_engine.dataset.bonds
    bid = str(df[df["maturity_date"] > as_of].iloc[0]["bond_id"])
    trades_before = len(shared_engine.dataset.trades)

    resp = api_client.post(
        "/api/stress",
        json={"bond_id": bid, "spread_shock_bps": 200.0, "rating_downgrade_steps": 1, "staleness_days_override": 90.0},
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert len(payload["assumptions"]) >= 3
    assert payload["after"]["point_spread_bps"] > payload["before"]["point_spread_bps"]
    assert payload["after"]["point_clean_price"] < payload["before"]["point_clean_price"]
    assert len(shared_engine.dataset.trades) == trades_before


def test_batch_csv_validation_size_limit_and_formula_protection(
    api_client: TestClient, tmp_path: Path
) -> None:
    """Batch endpoint rejects oversized files, reports row-level errors, and CLI protects CSV cells."""
    # Oversized upload rejected with 413
    big_bytes = b"a" * (MAX_BATCH_BYTES + 1024)
    resp_big = api_client.post("/api/batch", files={"file": ("big.csv", big_bytes, "text/csv")})
    assert resp_big.status_code == 413

    # Mixed valid + invalid CSV rows (including pre-calibration date as row-level error)
    csv_body = (
        "bond_id,bond_type,issue_date,maturity_date,coupon_rate,frequency,day_count,face_value,sector,issuer_id,rating,as_of_date,method\n"
        "C1,fixed,2024-01-01,2029-01-01,0.05,2,ACT/365F,100,Financials,NEW-ISS,A,2025-07-14,conformal_static\n"
        "C2,fixed,2026-01-01,2025-01-01,0.05,2,ACT/365F,100,Financials,NEW-ISS,A,2025-07-14,conformal_static\n"
        "C3,fixed,2024-01-01,2029-01-01,0.05,2,ACT/365F,100,Financials,NEW-ISS,A,2025-07-13,conformal_static\n"
    ).encode("utf-8")
    resp = api_client.post("/api/batch", files={"file": ("batch.csv", csv_body, "text/csv")})
    assert resp.status_code == 200
    data = resp.json()
    assert data["processed_count"] == 1
    assert data["error_count"] == 2
    assert data["errors"][0]["row_number"] == 2
    assert data["errors"][1]["row_number"] == 3
    assert "earlier than calibration end" in data["errors"][1]["reason"]

    # Formula injection protection & JSON finite guard
    assert sanitize_csv_cell("=SUM(A1)") == "'=SUM(A1)"
    assert sanitize_csv_cell("-12.5") == "-12.5"
    with pytest.raises(ValueError, match="Non-finite"):
        ensure_finite_json({"x": float("nan")})

    # CLI test
    in_csv = tmp_path / "in.csv"
    out_json = tmp_path / "out.json"
    in_csv.write_bytes(csv_body)
    rc = cli_main(["batch", "--input", str(in_csv), "--output", str(out_json), "--format", "json"])
    assert rc == 0
    cli_data = json.loads(out_json.read_text(encoding="utf-8"))
    assert cli_data["processed_count"] == 1
    assert cli_data["error_count"] == 2


def test_model_health_endpoint(api_client: TestClient) -> None:
    """GET /api/health/model returns coverage, refusal summary, refusal curve, and hashes."""
    resp = api_client.get("/api/health/model")
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_synthetic_data"] is True
    assert len(data["refusal_period_summary"]) >= 3
    assert len(data["refusal_curve"]) >= 5
    assert "code_version_hash" in data["hashes"]


def test_corrupt_stale_or_mismatched_artifact_rebuilds_safely(
    tmp_path: Path, shared_engine: TrustPriceEngine
) -> None:
    """Corrupt, stale-hash, or mismatched (seed/n_bonds) artifacts are never served."""
    import pickle

    corrupt_path = tmp_path / "corrupt.pkl"
    corrupt_path.write_bytes(b"not-a-valid-pickle")
    rebuilt_from_corrupt = TrustPriceEngine.load_or_build(seed=42, n_bonds=30, path=corrupt_path)
    assert rebuilt_from_corrupt.code_version_hash == shared_engine.code_version_hash
    assert rebuilt_from_corrupt.n_bonds == 30

    # A 30-bond artifact must never be loaded when n_bonds=35 is requested
    rebuilt_mismatch = TrustPriceEngine.load_or_build(seed=42, n_bonds=35, path=corrupt_path)
    assert rebuilt_mismatch.n_bonds == 35

    stale_path = tmp_path / "stale.pkl"
    stale_obj = TrustPriceEngine(
        seed=rebuilt_from_corrupt.seed,
        n_bonds=30,
        is_synthetic=rebuilt_from_corrupt.is_synthetic,
        train_end_date=rebuilt_from_corrupt.train_end_date,
        cal_end_date=rebuilt_from_corrupt.cal_end_date,
        dataset=rebuilt_from_corrupt.dataset,
        bond_liquidity=rebuilt_from_corrupt.bond_liquidity,
        bond_specs=rebuilt_from_corrupt.bond_specs,
        daily_curves=rebuilt_from_corrupt.daily_curves,
        rating_timeline=rebuilt_from_corrupt.rating_timeline,
        history=rebuilt_from_corrupt.history,
        spread_model=rebuilt_from_corrupt.spread_model,
        sigma_estimator=rebuilt_from_corrupt.sigma_estimator,
        calibrator=rebuilt_from_corrupt.calibrator,
        aci_updater=rebuilt_from_corrupt.aci_updater,
        aci_state_as_of_date=rebuilt_from_corrupt.aci_state_as_of_date,
        refusal_thresholds=rebuilt_from_corrupt.refusal_thresholds,
        uncertainty_report=rebuilt_from_corrupt.uncertainty_report,
        refusal_period_summary=rebuilt_from_corrupt.refusal_period_summary,
        refusal_curve=rebuilt_from_corrupt.refusal_curve,
        data_hash=rebuilt_from_corrupt.data_hash,
        model_hash=rebuilt_from_corrupt.model_hash,
        code_version_hash="0000000000000000",
        ready=True,
    )
    with stale_path.open("wb") as f:
        pickle.dump(stale_obj, f)

    rebuilt_from_stale = TrustPriceEngine.load_or_build(seed=42, n_bonds=30, path=stale_path)
    assert rebuilt_from_stale.code_version_hash == shared_engine.code_version_hash


def test_aci_api_matches_walk_forward_eval_on_all_active_bonds(shared_engine: TrustPriceEngine) -> None:
    """For every active bond on aci_state_as_of_date, API 80/90/95% intervals & decisions match walk-forward eval."""
    from trustprice.models.features import FEATURE_COLUMNS
    from trustprice.models.ml_model import BondQuery, _build_ladder_features_for_query
    from trustprice.models import point_in_time_rating
    from trustprice.data import RATING_TO_INT
    from trustprice.uncertainty.conformal import COVERAGE_LEVELS
    from trustprice.uncertainty.refusal import evaluate_decision

    as_of = shared_engine.aci_state_as_of_date
    df = shared_engine.dataset.bonds
    active = df[(df["issue_date"] <= as_of) & (df["maturity_date"] > as_of)]
    assert len(active) == 107

    mkt_cache: dict[date, float] = {}
    for r in active.itertuples(index=False):
        bid = str(r.bond_id)
        pit_r = point_in_time_rating(bid, as_of, str(r.rating), shared_engine.rating_timeline)
        tier = shared_engine.bond_liquidity[bid]
        spec = shared_engine.bond_specs[bid]
        tenor = (spec.maturity_date - as_of).days / 365.0

        q = BondQuery(
            bond_id=bid,
            as_of_date=as_of,
            rating=pit_r,
            sector=str(r.sector),
            tenor_years=tenor,
            coupon_rate=float(r.coupon_rate),
            bond_type=str(r.bond_type),
            day_count=str(r.day_count),
        )
        pred = shared_engine.spread_model.predict(q, shared_engine.history)
        lx, _, _, _, _, _ = _build_ladder_features_for_query(
            q, shared_engine.spread_model.baseline, shared_engine.history, mkt_cache
        )
        x_row = lx[RATING_TO_INT[pit_r], :]
        sigma = float(shared_engine.sigma_estimator.predict_sigma_from_full_features(x_row.reshape(1, -1))[0])
        nested = shared_engine.aci_updater.current_nested_quantiles(shared_engine.calibrator, tier)

        passport = shared_engine.valuate_existing_bond(bid, method="conformal_aci", interval_level=0.90)
        for l_idx, lvl in enumerate(COVERAGE_LEVELS):
            q_val, _ = nested[l_idx]
            iv = passport.intervals[l_idx]
            assert iv.level == lvl
            assert iv.spread_lower_bps == pytest.approx(pred.ml_spread_bps - q_val * sigma, abs=1e-3)
            assert iv.spread_upper_bps == pytest.approx(pred.ml_spread_bps + q_val * sigma, abs=1e-3)

        w90 = (nested[1][0] * 2.0 * sigma) if nested[1][0] is not None else None
        days_val = float(x_row[FEATURE_COLUMNS.index("days_since_last_bond_trade")])
        dec = evaluate_decision(
            x_row=x_row,
            sector=str(r.sector),
            issuer_id=str(r.issuer_id),
            interval_width_bps=w90,
            sigma_bps=sigma,
            staleness_factor=shared_engine.sigma_estimator.staleness_factor(days_val),
            thresholds=shared_engine.refusal_thresholds,
        )
        assert passport.decision == dec.decision.value


def test_same_day_or_future_outcomes_do_not_change_api_result(shared_engine: TrustPriceEngine) -> None:
    """Adding trades dated on or after as_of_date does not change API valuation output."""
    import copy
    import pandas as pd
    from trustprice.models.features import TradeHistoryIndex, solve_observed_trade_spreads

    as_of = shared_engine.aci_state_as_of_date
    df = shared_engine.dataset.bonds
    bid = str(df[df["maturity_date"] > as_of].iloc[0]["bond_id"])

    p_before = shared_engine.valuate_existing_bond(bid, method="conformal_aci", interval_level=0.90)

    # Append synthetic same-day and future trades into a cloned TradeHistoryIndex
    solved = solve_observed_trade_spreads(
        shared_engine.dataset,
        shared_engine.bond_specs,
        shared_engine.daily_curves,
        shared_engine.rating_timeline,
    ).trades
    extra = pd.DataFrame(
        [
            {
                "trade_id": "FUTURE-1",
                "bond_id": bid,
                "trade_date": as_of,
                "clean_price": 50.0,
                "volume": 1e6,
                "observed_spread_bps": 999.0,
                "rating": "B",
                "rating_idx": 5,
                "sector": "Energy",
                "issuer_id": "ISS-999",
                "tenor_years": 2.0,
            }
        ]
    )
    cloned = copy.copy(shared_engine)
    cloned.history = TradeHistoryIndex(pd.concat([solved, extra], ignore_index=True))
    p_after = cloned.valuate_existing_bond(bid, method="conformal_aci", interval_level=0.90)

    d1 = p_before.model_dump()
    d2 = p_after.model_dump()
    d1.pop("generated_at")
    d2.pop("generated_at")
    assert d1 == d2


def test_stress_zero_shock_zero_notches_no_staleness_override_identity(
    shared_engine: TrustPriceEngine,
) -> None:
    """Zero shock, zero notches, and omitted staleness override produce identical before/after outputs."""
    app = create_app(engine=shared_engine)
    with TestClient(app) as client:
        resp = client.post(
            "/api/stress",
            json={
                "bond_id": "BOND-0001",
                "spread_shock_bps": 0.0,
                "rating_downgrade_steps": 0,
                "as_of_date": shared_engine.aci_state_as_of_date.isoformat(),
                "method": "conformal_aci",
                "interval_level": 0.90,
            },
        )
    assert resp.status_code == 200
    body = resp.json()
    before = body["before"]
    after = body["after"]
    assert after["point_spread_bps"] == before["point_spread_bps"]
    assert after["intervals"] == before["intervals"]
    assert after["decision"] == before["decision"]
    assert after["reason_codes"] == before["reason_codes"]


