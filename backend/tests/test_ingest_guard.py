"""POST /ingest checks that run before the database: rate limit, size, token, validation."""

import pytest

from app.db import get_conn

TOKEN = {"X-Ingest-Token": "fake-ingest-token"}
GOOD = {"source": "email", "sender": "bank@test.example.com", "body": "Bayar Rp 10.000"}


@pytest.fixture
def no_db(client):
    def forbidden():
        raise AssertionError("the database must not be touched")
        yield  # pragma: no cover

    client.app.dependency_overrides[get_conn] = forbidden
    return client


def test_missing_or_wrong_token(no_db):
    assert no_db.post("/ingest", json=GOOD).status_code == 401
    response = no_db.post("/ingest", json=GOOD, headers={"X-Ingest-Token": "nope"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_body_over_64_kb(no_db):
    big = {**GOOD, "body": "x" * 70_000}
    response = no_db.post("/ingest", json=big, headers=TOKEN)
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"


def test_malformed_json(no_db):
    headers = {**TOKEN, "Content-Type": "application/json"}
    response = no_db.post("/ingest", content=b"{not json", headers=headers)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"source": "email", "body": "x"}, "sender"),
        ({"source": "sms", "sender": " ", "body": "x"}, "sender"),
        ({"source": "fax", "sender": "a", "body": "x"}, "source"),
        ({"source": "manual", "body": "   "}, "body"),
        ({"source": "manual", "body": "x", "received_at": "2026-12-12T10:22:00"}, "received_at"),
    ],
)
def test_validation(no_db, body, field):
    response = no_db.post("/ingest", json=body, headers=TOKEN)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][0]["field"] == field


def test_rate_limit_runs_before_the_token_check(no_db):
    for _ in range(30):
        assert no_db.post("/ingest", json=GOOD).status_code == 401
    response = no_db.post("/ingest", json=GOOD)
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"
    assert 1 <= int(response.headers["Retry-After"]) <= 60
