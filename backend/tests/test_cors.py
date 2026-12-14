ALLOWED = "https://tracker-example.vercel.app"
OTHER = "https://evil.example.com"


def preflight(client, origin):
    return client.options(
        "/health",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )


def test_allowed_origin_passes_preflight(client):
    response = preflight(client, ALLOWED)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED


def test_trailing_slash_in_setting_still_matches(client):
    # FRONTEND_ORIGINS in conftest has a trailing "/" on purpose.
    response = client.get("/health", headers={"Origin": ALLOWED})
    assert response.headers["access-control-allow-origin"] == ALLOWED


def test_local_dev_origin_allowed(client):
    response = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_other_origin_rejected(client):
    assert "access-control-allow-origin" not in preflight(client, OTHER).headers
    response = client.get("/health", headers={"Origin": OTHER})
    assert "access-control-allow-origin" not in response.headers
