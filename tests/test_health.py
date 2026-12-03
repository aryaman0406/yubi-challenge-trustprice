"""Health endpoint and placeholder UI tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from trustprice.api.app import create_app


def test_health_endpoint_not_ready_when_engine_missing() -> None:
    """GET /api/health returns 503 with ready=false before engine is initialized."""
    client = TestClient(create_app(engine=None))
    response = client.get("/api/health")
    assert response.status_code == 503
    payload = response.json()
    assert payload["ready"] is False


def test_health_and_root_with_lifespan() -> None:
    """GET /api/health returns 200 ready=true and GET / serves the built UI."""
    with TestClient(create_app()) as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ok"
        assert payload["ready"] is True
        assert payload["service"] == "trustprice"
        assert payload["data_mode"] == "synthetic"

        root_resp = client.get("/")
        assert root_resp.status_code == 200
        assert "text/html" in root_resp.headers["content-type"]
        assert "TrustPrice" in root_resp.text
