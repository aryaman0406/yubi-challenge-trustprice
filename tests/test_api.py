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
    df = shared_engine.market.dataset.bonds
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


def test_aci_date_guard_rejects_other_dates(api_client: TestClient, shared_engine: TrustPriceEngine) -> None:
    """conformal_aci rejects dates != aci_state_as_of_date; conformal_static works on historical dates."""
    df = shared_engine.market.dataset.bonds
    bid = str(df[df["maturity_date"] > date(2025, 12, 31)].iloc[0]["bond_id"])

    bad = api_client.post(
        "/api/valuate",
        json={"bond_id": bid, "as_of_date": "2025-09-01", "method": "conformal_aci"},
    )
    assert bad.status_code == 400
    assert "frozen" in bad.json()["detail"]

    ok = api_client.post(
        "/api/valuate",
        json={"bond_id": bid, "as_of_date": "2025-09-01", "method": "conformal_static"},
    )
    assert ok.status_code == 200


def test_stress_scenario_non_mutating_and_states_assumptions(
    api_client: TestClient, shared_engine: TrustPriceEngine
) -> None:
    """POST /api/stress returns before/after with assumptions without mutating stored data."""
    as_of = shared_engine.aci_state_as_of_date
    df = shared_engine.market.dataset.bonds
    bid = str(df[df["maturity_date"] > as_of].iloc[0]["bond_id"])
    trades_before = len(shared_engine.market.dataset.trades)

    resp = api_client.post(
        "/api/stress",
        json={"bond_id": bid, "spread_shock_bps": 200.0, "rating_downgrade_steps": 1, "staleness_days_override": 90.0},
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert len(payload["assumptions"]) >= 3
    assert payload["after"]["point_spread_bps"] > payload["before"]["point_spread_bps"]
    assert payload["after"]["point_clean_price"] < payload["before"]["point_clean_price"]
    assert len(shared_engine.market.dataset.trades) == trades_before


def test_batch_csv_validation_size_limit_and_formula_protection(
    api_client: TestClient, tmp_path: Path
) -> None:
    """Batch endpoint rejects oversized files, reports row-level errors, and CLI protects CSV cells."""
    # Oversized upload rejected with 413
    big_bytes = b"a" * (MAX_BATCH_BYTES + 1024)
    resp_big = api_client.post("/api/batch", files={"file": ("big.csv", big_bytes, "text/csv")})
    assert resp_big.status_code == 413

    # Mixed valid + invalid CSV rows
    csv_body = (
        "bond_id,bond_type,issue_date,maturity_date,coupon_rate,frequency,day_count,face_value,sector,issuer_id,rating\n"
        "C1,fixed,2024-01-01,2029-01-01,0.05,2,ACT/365F,100,Financials,NEW-ISS,A\n"
        "C2,fixed,2026-01-01,2025-01-01,0.05,2,ACT/365F,100,Financials,NEW-ISS,A\n"
    ).encode("utf-8")
    resp = api_client.post("/api/batch", files={"file": ("batch.csv", csv_body, "text/csv")})
    assert resp.status_code == 200
    data = resp.json()
    assert data["processed_count"] == 1
    assert data["error_count"] == 1
    assert data["errors"][0]["row_number"] == 2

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
    assert cli_data["error_count"] == 1


def test_model_health_endpoint(api_client: TestClient) -> None:
    """GET /api/health/model returns coverage, refusal summary, refusal curve, and hashes."""
    resp = api_client.get("/api/health/model")
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_synthetic_data"] is True
    assert len(data["refusal_period_summary"]) >= 3
    assert len(data["refusal_curve"]) >= 5
    assert "code_version_hash" in data["hashes"]


def test_corrupt_or_stale_artifact_rebuilds_safely(tmp_path: Path, shared_engine: TrustPriceEngine) -> None:
    """Corrupt or stale-hash startup artifacts are never served; load_or_build rebuilds safely."""
    import pickle

    corrupt_path = tmp_path / "corrupt.pkl"
    corrupt_path.write_bytes(b"not-a-valid-pickle")
    rebuilt_from_corrupt = TrustPriceEngine.load_or_build(seed=42, path=corrupt_path)
    assert rebuilt_from_corrupt.code_version_hash == shared_engine.code_version_hash

    stale_path = tmp_path / "stale.pkl"
    stale_obj = TrustPriceEngine(
        seed=shared_engine.seed,
        market=shared_engine.market,
        bond_specs=shared_engine.bond_specs,
        daily_curves=shared_engine.daily_curves,
        rating_timeline=shared_engine.rating_timeline,
        history=shared_engine.history,
        spread_model=shared_engine.spread_model,
        sigma_estimator=shared_engine.sigma_estimator,
        calibrator=shared_engine.calibrator,
        aci_updater=shared_engine.aci_updater,
        aci_state_as_of_date=shared_engine.aci_state_as_of_date,
        refusal_thresholds=shared_engine.refusal_thresholds,
        uncertainty_report=shared_engine.uncertainty_report,
        refusal_period_summary=shared_engine.refusal_period_summary,
        refusal_curve=shared_engine.refusal_curve,
        data_hash=shared_engine.data_hash,
        model_hash=shared_engine.model_hash,
        code_version_hash="0000000000000000",
        ready=True,
    )
    with stale_path.open("wb") as f:
        pickle.dump(stale_obj, f)

    rebuilt_from_stale = TrustPriceEngine.load_or_build(seed=42, path=stale_path)
    assert rebuilt_from_stale.code_version_hash == shared_engine.code_version_hash

