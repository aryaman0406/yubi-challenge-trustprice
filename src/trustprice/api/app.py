"""FastAPI application for TrustPrice."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from trustprice import __version__
from trustprice.api.passport import ensure_finite_json
from trustprice.api.service import MAX_BATCH_BYTES, MAX_BATCH_ROWS, TrustPriceEngine
from trustprice.bonds import BondSpec, BondType, DayCountConvention


def _resolve_web_dist() -> Path:
    env_dir = os.environ.get("TRUSTPRICE_WEB_DIST")
    if env_dir:
        return Path(env_dir)
    return Path(__file__).resolve().parents[2] / "web" / "dist"


class ValuateRequest(BaseModel):
    """Single-bond valuation request (either existing bond_id or custom specification)."""

    bond_id: str | None = None
    bond_type: str | None = None
    issue_date: date | None = None
    maturity_date: date | None = None
    coupon_rate: float | None = None
    frequency: int | None = None
    day_count: str | None = None
    face_value: float = 100.0
    sector: str | None = None
    issuer_id: str | None = None
    rating: str | None = None
    liquidity_tier: str = "semi_liquid"
    as_of_date: date | None = None
    method: str = "conformal_aci"
    interval_level: float = 0.90


class StressRequest(BaseModel):
    """Non-mutating stress scenario request."""

    bond_id: str
    spread_shock_bps: float = Field(default=0.0, ge=-500.0, le=5000.0)
    rating_downgrade_steps: int = Field(default=0, ge=0, le=5)
    staleness_days_override: float | None = Field(default=None, ge=0.0, le=3650.0)
    as_of_date: date | None = None
    method: str = "conformal_aci"
    interval_level: float = 0.90


def create_app(engine: TrustPriceEngine | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""

    @asynccontextmanager
    async def lifespan(app_inst: FastAPI):
        if getattr(app_inst.state, "engine", None) is None:
            app_inst.state.engine = TrustPriceEngine.load_or_build(seed=42)
        yield

    app = FastAPI(
        title="TrustPrice",
        description="Illiquid Asset Valuation & Uncertainty Calibration (SYNTHETIC DEMO DATA)",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.engine = engine

    def _require_engine(request: Request) -> TrustPriceEngine:
        eng: TrustPriceEngine | None = getattr(request.app.state, "engine", None)
        if eng is None or not eng.ready:
            raise HTTPException(status_code=503, detail="Engine is not ready")
        return eng

    @app.get("/api/health")
    def health(request: Request) -> JSONResponse:
        eng: TrustPriceEngine | None = getattr(request.app.state, "engine", None)
        is_ready = bool(eng is not None and eng.ready)
        status_code = 200 if is_ready else 503
        return JSONResponse(
            status_code=status_code,
            content={
                "status": "ok" if is_ready else "starting",
                "ready": is_ready,
                "service": "trustprice",
                "version": __version__,
                "data_mode": "synthetic",
                "aci_state_as_of_date": eng.aci_state_as_of_date.isoformat() if eng else None,
            },
        )

    @app.get("/api/bonds")
    def list_bonds(request: Request) -> dict[str, Any]:
        eng = _require_engine(request)
        as_of = eng.aci_state_as_of_date
        df = eng.market.dataset.bonds
        active = df[(df["issue_date"] <= as_of) & (df["maturity_date"] > as_of)].copy()
        records = []
        for r in active.itertuples(index=False):
            bid = str(r.bond_id)
            records.append(
                {
                    "bond_id": bid,
                    "bond_type": str(r.bond_type),
                    "issue_date": r.issue_date.isoformat(),
                    "maturity_date": r.maturity_date.isoformat(),
                    "coupon_rate": float(r.coupon_rate),
                    "frequency": int(r.frequency),
                    "day_count": str(r.day_count),
                    "sector": str(r.sector),
                    "issuer_id": str(r.issuer_id),
                    "rating": str(r.rating),
                    "liquidity_tier": eng.market.bond_liquidity.get(bid, "semi_liquid"),
                }
            )
        return ensure_finite_json(
            {
                "aci_state_as_of_date": as_of.isoformat(),
                "is_synthetic_data": True,
                "bonds": records,
            }
        )

    @app.post("/api/valuate")
    def valuate(req: ValuateRequest, request: Request) -> dict[str, Any]:
        eng = _require_engine(request)
        try:
            if req.bond_id and req.bond_id in eng.bond_specs and req.bond_type is None:
                passport = eng.valuate_existing_bond(
                    bond_id=req.bond_id,
                    as_of_date=req.as_of_date,
                    method=req.method,
                    interval_level=req.interval_level,
                )
            else:
                required_fields = (
                    req.bond_type,
                    req.issue_date,
                    req.maturity_date,
                    req.coupon_rate,
                    req.frequency,
                    req.day_count,
                    req.sector,
                    req.issuer_id,
                    req.rating,
                )
                if any(v is None for v in required_fields):
                    raise ValueError(
                        "Provide either an existing bond_id or all custom bond fields "
                        "(bond_type, issue_date, maturity_date, coupon_rate, frequency, day_count, sector, issuer_id, rating)."
                    )
                spec = BondSpec(
                    bond_id=req.bond_id or "CUSTOM-BOND",
                    bond_type=BondType(str(req.bond_type)),
                    issue_date=req.issue_date,  # type: ignore[arg-type]
                    maturity_date=req.maturity_date,  # type: ignore[arg-type]
                    coupon_rate=float(req.coupon_rate),  # type: ignore[arg-type]
                    frequency=int(req.frequency),  # type: ignore[arg-type]
                    day_count=DayCountConvention(str(req.day_count)),
                    face_value=float(req.face_value),
                )
                passport = eng.valuate(
                    bond_spec=spec,
                    sector=str(req.sector),
                    issuer_id=str(req.issuer_id),
                    rating=str(req.rating),
                    liquidity_tier=req.liquidity_tier,
                    as_of_date=req.as_of_date,
                    method=req.method,
                    interval_level=req.interval_level,
                )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        return ensure_finite_json(passport.model_dump(mode="json"))

    @app.post("/api/batch")
    async def batch_valuate(request: Request, file: UploadFile = File(...)) -> dict[str, Any]:
        eng = _require_engine(request)
        chunks: list[bytes] = []
        total_bytes = 0
        while True:
            chunk = await file.read(65536)
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > MAX_BATCH_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail=f"Uploaded CSV exceeds maximum size of {MAX_BATCH_BYTES} bytes",
                )
            chunks.append(chunk)

        try:
            csv_text = b"".join(chunks).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=400, detail="Uploaded file must be UTF-8 encoded") from exc

        passports, errors = eng.evaluate_batch_csv(csv_text, max_rows=MAX_BATCH_ROWS)
        return ensure_finite_json(
            {
                "is_synthetic_data": True,
                "processed_count": len(passports),
                "error_count": len(errors),
                "passports": [p.model_dump(mode="json") for p in passports],
                "errors": [
                    {"row_number": e.row_number, "field": e.field, "reason": e.reason}
                    for e in errors
                ],
            }
        )

    @app.post("/api/stress")
    def stress_scenario(req: StressRequest, request: Request) -> dict[str, Any]:
        eng = _require_engine(request)
        try:
            res = eng.run_stress_scenario(
                bond_id=req.bond_id,
                spread_shock_bps=req.spread_shock_bps,
                rating_downgrade_steps=req.rating_downgrade_steps,
                staleness_days_override=req.staleness_days_override,
                as_of_date=req.as_of_date,
                method=req.method,
                interval_level=req.interval_level,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return ensure_finite_json(res)

    @app.get("/api/health/model")
    def model_health(request: Request) -> dict[str, Any]:
        eng = _require_engine(request)
        rep = eng.uncertainty_report
        return ensure_finite_json(
            {
                "is_synthetic_data": True,
                "seed": eng.seed,
                "aci_state_as_of_date": eng.aci_state_as_of_date.isoformat(),
                "staleness_coef": round(rep.staleness_coef, 6),
                "calibration_sources": {
                    k: {str(lvl): src for lvl, src in v.items()}
                    for k, v in rep.calibration_sources.items()
                },
                "hashes": {
                    "data_hash": eng.data_hash,
                    "model_hash": eng.model_hash,
                    "code_version_hash": eng.code_version_hash,
                },
                "obs_metrics": rep.obs_metrics.to_dict(orient="records"),
                "truth_metrics": rep.truth_metrics.to_dict(orient="records"),
                "refusal_period_summary": eng.refusal_period_summary,
                "refusal_curve": eng.refusal_curve,
            }
        )

    web_dist = _resolve_web_dist()
    assets_dir = web_dist / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/")
    def index():
        index_file = web_dist / "index.html"
        if index_file.is_file():
            return FileResponse(str(index_file))
        return JSONResponse(
            status_code=503,
            content={"detail": "Frontend assets not built. Run npm run build in src/web."},
        )

    return app


app = create_app()
