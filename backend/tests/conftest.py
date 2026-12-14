"""Fake settings for tests: no .env and no database needed.

Environment variables win over .env, so these apply even on a machine that
has a real .env. They are set before any test imports app.main.
"""

import os

import pytest
from fastapi.testclient import TestClient

FAKE_ENV = {
    "DATABASE_URL": "postgresql://postgres:fake-db-password@localhost:5432/postgres",
    "SUPABASE_URL": "https://example-ref.supabase.co/",
    "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_fake",
    "OWNER_USER_ID": "00000000-0000-0000-0000-000000000000",
    "INGEST_TOKEN": "fake-ingest-token",
    "LLM_ENABLED": "false",
    "MASK_NAMES": "FAKE PERSON, F PERSON",
    "MASK_NUMBERS": "1234567890",
    "FRONTEND_ORIGINS": "http://localhost:5173, https://tracker-example.vercel.app/",
}
os.environ.update(FAKE_ENV)


@pytest.fixture
def client() -> TestClient:
    from app.main import app

    return TestClient(app)
