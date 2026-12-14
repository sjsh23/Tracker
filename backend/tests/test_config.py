from uuid import UUID

import pytest
from pydantic import ValidationError

from app.config import Settings


def settings(**overrides) -> Settings:
    # _env_file=None: read only the environment (set in conftest), never a real .env.
    return Settings(_env_file=None, **overrides)


def test_comma_lists_are_split_and_trimmed():
    s = settings()
    assert s.mask_names == ["FAKE PERSON", "F PERSON"]
    assert s.frontend_origins == ["http://localhost:5173", "https://tracker-example.vercel.app"]


def test_types_and_trailing_slash():
    s = settings()
    assert s.owner_user_id == UUID("00000000-0000-0000-0000-000000000000")
    assert s.supabase_url == "https://example-ref.supabase.co"
    assert s.llm_enabled is False
    assert s.supabase_jwt_verify == "jwks"


def test_missing_required_setting_fails(monkeypatch):
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(ValidationError, match="database_url"):
        settings()


def test_bad_jwt_mode_fails():
    with pytest.raises(ValidationError):
        settings(supabase_jwt_verify="hs256")


def test_secrets_and_personal_values_never_printed():
    text = repr(settings()) + str(settings())
    for secret in ("fake-db-password", "fake-ingest-token", "sb_publishable_fake"):
        assert secret not in text
    for personal in ("FAKE PERSON", "1234567890"):
        assert personal not in text


def test_llm_enabled_needs_key_and_model(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    with pytest.raises(ValidationError, match="GROQ_API_KEY"):
        settings(llm_enabled=True)
    assert settings(llm_enabled=False).llm_enabled is False


def test_cron_secret_never_printed():
    assert "fake-cron-secret" not in repr(settings()) + str(settings())
