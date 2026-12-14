"""Login checks (docs/api.md section 2). Keys are made in the test: no network, no database."""

import json
import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from jwt.algorithms import ECAlgorithm

from app import auth
from app.db import get_conn
from app.errors import ApiError

OWNER = "00000000-0000-0000-0000-000000000000"
ISSUER = "https://example-ref.supabase.co/auth/v1"
KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_KEY = ec.generate_private_key(ec.SECP256R1())


def jwk(key, kid: str) -> dict:
    data = json.loads(ECAlgorithm.to_jwk(key.public_key()))
    return {**data, "kid": kid, "alg": "ES256", "use": "sig"}


def token(key=KEY, kid="k1", algorithm="ES256", **overrides) -> str:
    claims = {
        "sub": OWNER,
        "iss": ISSUER,
        "aud": "authenticated",
        "role": "authenticated",
        "exp": int(time.time()) + 3600,
        **overrides,
    }
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm=algorithm, headers={"kid": kid})


@pytest.fixture(autouse=True)
def jwks(monkeypatch):
    """Serve a JWKS with key k1 and count the fetches."""
    auth.clear_auth_cache()
    state = {"fetches": 0, "keys": [jwk(KEY, "k1")]}

    def fetch_data(self):
        state["fetches"] += 1
        return {"keys": state["keys"]}

    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", fetch_data)
    yield state
    auth.clear_auth_cache()


def check(header: str | None) -> int:
    try:
        auth.require_owner(header)
    except ApiError as exc:
        return exc.status_code
    return 200


def test_good_token_passes():
    assert check(f"Bearer {token()}") == 200


def test_keys_are_cached(jwks):
    check(f"Bearer {token()}")
    check(f"Bearer {token()}")
    assert jwks["fetches"] == 1


def test_another_user_is_forbidden():
    assert check(f"Bearer {token(sub='11111111-1111-1111-1111-111111111111')}") == 403


@pytest.mark.parametrize(
    "bad",
    [
        {"iss": "https://evil.example.com/auth/v1"},
        {"aud": "anon"},
        {"role": "anon"},
        {"role": None},
        {"exp": int(time.time()) - 60},  # past the 30 s leeway
        {"sub": None},
    ],
)
def test_bad_claims(bad):
    assert check(f"Bearer {token(**bad)}") == 401


def test_leeway_allows_slight_clock_skew():
    assert check(f"Bearer {token(exp=int(time.time()) - 10)}") == 200


def test_wrong_key_signature():
    assert check(f"Bearer {token(key=OTHER_KEY)}") == 401


def test_token_cannot_choose_a_weak_algorithm():
    unsigned = jwt.encode(
        {"sub": OWNER, "iss": ISSUER, "aud": "authenticated", "role": "authenticated",
         "exp": int(time.time()) + 3600},
        None, algorithm="none", headers={"kid": "k1"},
    )  # fmt: skip
    assert check(f"Bearer {unsigned}") == 401
    assert (
        check(f"Bearer {token(key='a-shared-secret-long-enough-0123456789', algorithm='HS256')}")
        == 401
    )  # noqa: E501


def test_unknown_kid_refetches_once_then_fails(jwks):
    assert check(f"Bearer {token(kid='new')}") == 401
    assert jwks["fetches"] == 2


def test_rotated_key_is_found_after_one_refetch(jwks):
    check(f"Bearer {token()}")
    jwks["keys"].append(jwk(OTHER_KEY, "k2"))
    assert check(f"Bearer {token(key=OTHER_KEY, kid='k2')}") == 200
    assert jwks["fetches"] == 2


@pytest.mark.parametrize("header", [None, "", "Bearer", "Bearer   ", "Basic abc", "garbage"])
def test_missing_or_malformed_header(header):
    assert check(header) == 401


# --- auth_server mode ---------------------------------------------------------


def plain_token(exp_in: int = 3600) -> str:
    return jwt.encode({"sub": OWNER, "exp": int(time.time()) + exp_in}, "x" * 32)


def server(status: int, user_id: str = OWNER, calls: list | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(request)
        return httpx.Response(status, json={"id": user_id})

    return httpx.MockTransport(handler)


def test_auth_server_pass_is_cached():
    calls: list = []
    tok = plain_token()
    auth.verify_with_auth_server(tok, transport=server(200, calls=calls))
    auth.verify_with_auth_server(tok, transport=server(200, calls=calls))
    assert len(calls) == 1
    request = calls[0]
    assert request.url.path == "/auth/v1/user"
    assert request.headers["apikey"] == "sb_publishable_fake"
    assert request.headers["authorization"] == f"Bearer {tok}"


def test_auth_server_rejections():
    with pytest.raises(ApiError) as exc:
        auth.verify_with_auth_server(plain_token(), transport=server(401))
    assert exc.value.status_code == 401
    with pytest.raises(ApiError) as exc:
        auth.verify_with_auth_server(plain_token(), transport=server(200, user_id="someone"))
    assert exc.value.status_code == 403
    calls: list = []
    with pytest.raises(ApiError) as exc:
        auth.verify_with_auth_server(plain_token(exp_in=-5), transport=server(200, calls=calls))
    assert exc.value.status_code == 401
    assert calls == []  # an expired token is never sent


def test_auth_server_unreachable():
    def down(request):
        raise httpx.ConnectError("down", request=request)

    with pytest.raises(ApiError) as exc:
        auth.verify_with_auth_server(plain_token(), transport=httpx.MockTransport(down))
    assert exc.value.status_code == 503


# --- every app endpoint needs a session ----------------------------------------

PROTECTED = [
    ("get", "/accounts"),
    ("get", "/categories"),
    ("get", "/categories/suggest?merchant=x"),
    ("get", "/dashboard"),
    ("get", "/transactions"),
    ("post", "/transactions"),
    ("get", "/transactions/00000000-0000-0000-0000-000000000001"),
    ("patch", "/transactions/00000000-0000-0000-0000-000000000001"),
    ("delete", "/transactions/00000000-0000-0000-0000-000000000001"),
    ("get", "/review"),
    ("post", "/review/00000000-0000-0000-0000-000000000001/confirm"),
    ("post", "/review/00000000-0000-0000-0000-000000000001/discard"),
    ("post", "/review/00000000-0000-0000-0000-000000000001/keep-one"),
    ("post", "/review/00000000-0000-0000-0000-000000000001/keep-both"),
    ("post", "/sweep"),
]


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_every_app_endpoint_needs_a_session(client, method, path):
    def forbidden():
        raise AssertionError("the database must not be touched")
        yield  # pragma: no cover

    client.app.dependency_overrides[get_conn] = forbidden
    response = client.request(method, path, json={})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
