"""Every error uses the shape from docs/api.md section 1."""

import pytest
from fastapi.testclient import TestClient

from app.errors import ApiError
from app.main import create_app


@pytest.fixture
def test_client() -> TestClient:
    # A fresh app with throwaway routes, so the real app stays clean.
    app = create_app()

    @app.get("/test/items/{item_id}")
    def get_item(item_id: int, limit: int = 10) -> dict:
        return {"id": item_id}

    @app.get("/test/conflict")
    def conflict() -> None:
        raise ApiError(409, "in_transfer", "Unlink the transfer first")

    @app.get("/test/rate")
    def rate() -> None:
        raise ApiError(429, "rate_limited", "Too many requests", headers={"Retry-After": "30"})

    @app.get("/test/crash")
    def crash() -> None:
        raise RuntimeError("boom")

    return TestClient(app, raise_server_exceptions=False)


def test_unknown_path_is_404(test_client):
    response = test_client.get("/nope")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "Not Found"}}


def test_validation_error_shape(test_client):
    response = test_client.get("/test/items/abc", params={"limit": "x"})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    fields = {d["field"] for d in error["details"]}
    assert fields == {"item_id", "limit"}
    assert error["message"].startswith("item_id: ")


def test_api_error_keeps_code(test_client):
    response = test_client.get("/test/conflict")
    assert response.status_code == 409
    assert response.json() == {
        "error": {"code": "in_transfer", "message": "Unlink the transfer first"}
    }


def test_api_error_keeps_headers(test_client):
    response = test_client.get("/test/rate")
    assert response.status_code == 429
    assert response.headers["retry-after"] == "30"


def test_crash_is_500_without_details(test_client):
    response = test_client.get("/test/crash")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "boom" not in response.text
