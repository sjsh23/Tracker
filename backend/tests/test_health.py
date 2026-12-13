def test_health_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_needs_no_auth_header(client):
    # No Authorization and no X-Ingest-Token: still fine.
    assert client.get("/health", headers={}).status_code == 200
