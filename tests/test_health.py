"""Health endpoint and placeholder UI tests for Step 1."""

from __future__ import annotations

from fastapi.testclient import TestClient

from trustprice.api.app import create_app


def test_health_endpoint() -> None:
    """GET /api/health returns 200 with expected metadata."""
    client = TestClient(create_app())
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "trustprice"
    assert payload["data_mode"] == "synthetic"


def test_root_serves_placeholder_ui() -> None:
    """GET / serves the built frontend placeholder page."""
    client = TestClient(create_app())
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "TrustPrice" in response.text
