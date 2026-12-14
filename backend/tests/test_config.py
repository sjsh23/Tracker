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
    monkeypatch.delenv("LLM_API_KEY")
    with pytest.raises(ValidationError, match="LLM_API_KEY"):
        settings(llm_enabled=True)
    assert settings(llm_enabled=False).llm_enabled is False


def test_cron_secret_never_printed():
    assert "fake-cron-secret" not in repr(settings()) + str(settings())


def test_llm_settings_trimmed_and_secret():
    s = settings(llm_base_url="https://example.com/v1/")
    assert s.llm_base_url == "https://example.com/v1"
    assert s.llm_json_mode == "off"
    assert "fake-llm-key" not in repr(s) + str(s)
    with pytest.raises(ValidationError):
        settings(llm_json_mode="json_schema")


def test_settings_errors_never_show_values(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY")
    with pytest.raises(ValidationError) as exc:
        settings(llm_enabled=True)
    for secret in ("fake-db-password", "fake-ingest-token", "fake-cron-secret"):
        assert secret not in str(exc.value)


CLOUDFLARE = "https://api.cloudflare.com/client/v4/accounts/fake-account/ai/v1"


def test_cloudflare_with_json_object_refuses_to_start():
    with pytest.raises(ValidationError, match="LLM_JSON_MODE=off"):
        settings(llm_enabled=True, llm_base_url=CLOUDFLARE, llm_json_mode="json_object")
    # Off is fine, and so is json_object while the LLM is switched off.
    assert settings(llm_enabled=True, llm_base_url=CLOUDFLARE).llm_json_mode == "off"
    assert settings(llm_enabled=False, llm_json_mode="json_object").llm_enabled is False


def test_json_object_allowed_on_other_providers():
    s = settings(
        llm_enabled=True, llm_base_url="https://llm.example.com/v1", llm_json_mode="json_object"
    )
    assert s.llm_json_mode == "json_object"
