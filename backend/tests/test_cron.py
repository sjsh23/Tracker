import pytest

from app import pipeline
from app.db import get_conn
from app.routes import cron

AUTH = {"Authorization": "Bearer fake-cron-secret"}


@pytest.fixture
def fake_db(client, monkeypatch):
    calls = []

    def fake_conn():
        yield "conn"

    def fake_sweep(conn, *, max_rows, deadline, provider, clock=None):
        calls.append(max_rows)
        return 2

    client.app.dependency_overrides[get_conn] = fake_conn
    monkeypatch.setattr(cron, "sweep_stale", fake_sweep)
    assert pipeline.sweep_stale is not fake_sweep
    return client, calls


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer wrong"}, {"Authorization": "fake-cron-secret"}],
)
def test_rejected_without_the_secret(fake_db, headers):
    client, calls = fake_db
    response = client.get("/cron/sweep", headers=headers)
    assert response.status_code == 401
    assert calls == []


def test_rejected_when_secret_is_unset(fake_db, monkeypatch):
    client, calls = fake_db
    monkeypatch.setenv("CRON_SECRET", "")
    from app.config import get_settings

    get_settings.cache_clear()
    assert client.get("/cron/sweep", headers=AUTH).status_code == 401
    assert calls == []


def test_runs_the_sweep_with_the_secret(fake_db):
    client, calls = fake_db
    response = client.get("/cron/sweep", headers=AUTH)
    assert response.status_code == 200
    assert response.json() == {"processed": 2}
    assert calls == [20]
