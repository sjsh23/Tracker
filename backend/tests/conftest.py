"""Fake settings for tests: no .env and no database needed.

Environment variables win over .env, so these apply even on a machine that
has a real .env. They are set before any test imports app.main. Every setting
the app reads is listed here, so a real .env never leaks into a test.

Tests marked `db` need a throwaway Postgres with the schema applied (see
supabase/README.md, "Local check"), named by TEST_DATABASE_URL. Without it they
are skipped. CI provides one.
"""

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

FAKE_ENV = {
    "DATABASE_URL": "postgresql://postgres:fake-db-password@localhost:5432/postgres",
    "SUPABASE_URL": "https://example-ref.supabase.co/",
    "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_fake",
    "OWNER_USER_ID": "00000000-0000-0000-0000-000000000000",
    "INGEST_TOKEN": "fake-ingest-token",
    "CRON_SECRET": "fake-cron-secret",
    "LLM_BASE_URL": "https://api.cloudflare.com/client/v4/accounts/fake-account/ai/v1",
    "LLM_API_KEY": "fake-llm-key",
    "LLM_MODEL": "@cf/fake/model",
    "LLM_ENABLED": "false",
    "MASK_NAMES": "FAKE PERSON, F PERSON",
    "MASK_NUMBERS": "1234567890",
    "FRONTEND_ORIGINS": "http://localhost:5173, https://tracker-example.vercel.app/",
}
os.environ.update(FAKE_ENV)


@pytest.fixture(autouse=True)
def fresh_state() -> Iterator[None]:
    """Each test starts with cached settings cleared and an empty rate limit."""
    from app.config import get_settings
    from app.ratelimit import ingest_limiter

    get_settings.cache_clear()
    ingest_limiter.reset()
    yield
    get_settings.cache_clear()
    ingest_limiter.reset()


@pytest.fixture
def client() -> Iterator[TestClient]:
    from app.main import app

    yield TestClient(app)
    app.dependency_overrides.clear()
