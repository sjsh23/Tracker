def test_health_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_needs_no_auth_header(client):
    # No Authorization and no X-Ingest-Token: still fine.
    assert client.get("/health", headers={}).status_code == 200


class FakeConn:
    def execute(self, sql):
        assert sql == "select 1"
        return self

    def fetchone(self):
        return {"?column?": 1}


class FakePool:
    def __init__(self, fail=False):
        self.fail = fail

    def connection(self, timeout=None):
        from contextlib import contextmanager

        @contextmanager
        def conn():
            if self.fail:
                raise OSError("could not connect to db.example-host.internal")
            yield FakeConn()

        return conn()


def test_health_db_ok(client, monkeypatch):
    monkeypatch.setattr("app.routes.health.get_pool", lambda: FakePool())
    response = client.get("/health/db")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_db_error_has_no_details(client, monkeypatch, caplog):
    monkeypatch.setattr("app.routes.health.get_pool", lambda: FakePool(fail=True))
    response = client.get("/health/db")
    assert response.status_code == 503
    assert response.json() == {"status": "error"}
    # Neither the response nor the log carries the error message (it can hold the host).
    assert "example-host" not in response.text
    assert "example-host" not in caplog.text
    assert "OSError" in caplog.text
