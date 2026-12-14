"""Login check for every app endpoint (docs/api.md section 2).

The PWA logs in with supabase-js and sends `Authorization: Bearer <access token>`.
Two modes, set by SUPABASE_JWT_VERIFY:

- jwks: verify the signature locally with the project's public keys from
  {SUPABASE_URL}/auth/v1/.well-known/jwks.json. The allowed algorithms are fixed
  here; the token's own `alg` header never picks one. Keys are cached for at most
  10 minutes; an unknown `kid` refetches once, then fails.
- auth_server: ask Supabase (GET /auth/v1/user). A pass is cached for 60 s,
  never past the token's expiry.

Either way the token must belong to OWNER_USER_ID: any other user gets 403.
"""

import hashlib
import time
from functools import lru_cache
from threading import Lock
from typing import Annotated, Any

import httpx
import jwt
from fastapi import Header

from app.config import get_settings
from app.errors import ApiError

ALGORITHMS = ["ES256", "RS256"]
JWKS_CACHE_S = 600
LEEWAY_S = 30
AUTH_SERVER_CACHE_S = 60

_passed: dict[str, float] = {}  # token hash -> cache expiry (auth_server mode)
_passed_lock = Lock()


def _unauthorized(message: str = "Missing or invalid session token") -> ApiError:
    return ApiError(401, "unauthorized", message, headers={"WWW-Authenticate": "Bearer"})


def _forbidden() -> ApiError:
    return ApiError(403, "forbidden", "This account is not the owner")


@lru_cache
def jwks_client() -> jwt.PyJWKClient:
    url = f"{get_settings().supabase_url}/auth/v1/.well-known/jwks.json"
    return jwt.PyJWKClient(url, cache_jwk_set=True, lifespan=JWKS_CACHE_S, timeout=5)


def verify_jwks(token: str) -> dict[str, Any]:
    """Return the token's claims, or raise 401 or 403."""
    settings = get_settings()
    try:
        key = jwks_client().get_signing_key_from_jwt(token)  # unknown kid: one refetch
        claims = jwt.decode(
            token,
            key.key,
            algorithms=ALGORITHMS,
            audience="authenticated",
            issuer=f"{settings.supabase_url}/auth/v1",
            leeway=LEEWAY_S,
            options={"require": ["exp", "iss", "aud", "sub"]},
        )
    except (jwt.PyJWTError, jwt.PyJWKClientError):
        raise _unauthorized() from None
    if claims.get("role") != "authenticated":
        raise _unauthorized()
    if claims.get("sub") != str(settings.owner_user_id):
        raise _forbidden()
    return claims


def verify_with_auth_server(token: str, transport: httpx.BaseTransport | None = None) -> None:
    """Ask Supabase whether the token is valid; cache a pass for 60 s (never past exp)."""
    settings = get_settings()
    key = hashlib.sha256(token.encode()).hexdigest()
    now = time.time()
    with _passed_lock:
        if _passed.get(key, 0) > now:
            return
    try:
        exp = float(jwt.decode(token, options={"verify_signature": False}).get("exp", 0))
    except jwt.PyJWTError:
        raise _unauthorized() from None
    if exp <= now:
        raise _unauthorized()
    publishable = settings.supabase_publishable_key
    headers = {"Authorization": f"Bearer {token}"}
    if publishable:
        headers["apikey"] = publishable.get_secret_value()
    try:
        with httpx.Client(timeout=5, transport=transport) as client:
            response = client.get(f"{settings.supabase_url}/auth/v1/user", headers=headers)
    except httpx.HTTPError:
        raise ApiError(503, "auth_unavailable", "Could not reach the login service") from None
    if response.status_code != 200:
        raise _unauthorized()
    if response.json().get("id") != str(settings.owner_user_id):
        raise _forbidden()
    with _passed_lock:
        _passed[key] = min(now + AUTH_SERVER_CACHE_S, exp)


def clear_auth_cache() -> None:
    jwks_client.cache_clear()
    with _passed_lock:
        _passed.clear()


def require_owner(authorization: Annotated[str | None, Header()] = None) -> None:
    """FastAPI dependency for every endpoint except /health, /ingest and /cron/sweep."""
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise _unauthorized()
    token = token.strip()
    if get_settings().supabase_jwt_verify == "jwks":
        verify_jwks(token)
    else:
        verify_with_auth_server(token)
