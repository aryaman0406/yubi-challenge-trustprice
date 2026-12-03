"""FastAPI application for TrustPrice."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from trustprice import __version__


def _resolve_web_dist() -> Path:
    env_dir = os.environ.get("TRUSTPRICE_WEB_DIST")
    if env_dir:
        return Path(env_dir)
    return Path(__file__).resolve().parents[2] / "web" / "dist"


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="TrustPrice",
        description="Illiquid Asset Valuation & Uncertainty Calibration (SYNTHETIC DEMO DATA)",
        version=__version__,
    )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {
            "status": "ok",
            "service": "trustprice",
            "version": __version__,
            "data_mode": "synthetic",
        }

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
