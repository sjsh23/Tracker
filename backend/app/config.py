"""Settings, read from environment variables and the repo-root `.env` file.

Real environment variables win over `.env`; that is how Vercel passes secrets.
Secrets are `SecretStr`, so printing the settings never shows them.
"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]

CommaList = Annotated[list[str], NoDecode]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",  # the shared .env also holds VITE_* and TZ
        # A settings error must never print values (it would show secrets in logs).
        hide_input_in_errors=True,
    )

    # Postgres through Supabase's transaction pooler, as the `postgres` role.
    # That role bypasses row-level security (see app/db.py).
    database_url: SecretStr
    supabase_url: str
    supabase_publishable_key: SecretStr | None = None
    supabase_jwt_verify: Literal["jwks", "auth_server"] = "jwks"
    owner_user_id: UUID
    ingest_token: SecretStr
    # Vercel Cron sends "Authorization: Bearer <CRON_SECRET>". Unset: /cron/sweep is always 401.
    cron_secret: SecretStr | None = None

    # LLM parser: any OpenAI-compatible chat completions API (docs/api.md section 4).
    # Cloudflare Workers AI: https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1
    llm_base_url: str | None = None
    llm_api_key: SecretStr | None = None
    llm_model: str | None = None
    # off (default): the prompt and the answer check alone, which works on any provider.
    # json_object: also send response_format {"type": "json_object"}, where it is known to work.
    llm_json_mode: Literal["json_object", "off"] = "off"
    llm_enabled: bool = True

    # Personal values the masking step must always hide: kept out of repr.
    mask_names: CommaList = Field(default_factory=list, repr=False)
    mask_numbers: CommaList = Field(default_factory=list, repr=False)

    # Browser origins allowed to call the API (CORS).
    frontend_origins: CommaList = Field(default_factory=lambda: ["http://localhost:5173"])

    @field_validator("mask_names", "mask_numbers", "frontend_origins", mode="before")
    @classmethod
    def split_commas(cls, value: Any) -> Any:
        """Accept "a, b,c" from .env as ["a", "b", "c"]."""
        if isinstance(value, str):
            return [part.strip() for part in value.split(",") if part.strip()]
        return value

    @field_validator("frontend_origins")
    @classmethod
    def strip_origin_slash(cls, value: list[str]) -> list[str]:
        # An origin never ends in "/", and CORS compares exactly.
        return [origin.rstrip("/") for origin in value]

    @field_validator("supabase_url", "llm_base_url")
    @classmethod
    def strip_url_slash(cls, value: str | None) -> str | None:
        return value.rstrip("/") if value else value

    @model_validator(mode="after")
    def llm_needs_key_and_model(self) -> "Settings":
        # Fail at startup, not on the first receipt.
        if self.llm_enabled and not (self.llm_base_url and self.llm_api_key and self.llm_model):
            raise ValueError("LLM_ENABLED=true needs LLM_BASE_URL, LLM_API_KEY and LLM_MODEL")
        # Cloudflare's JSON mode garbles the model's answer, so every message would stay
        # pending without any error. Refuse to start instead (checked with scripts/check_llm.py).
        if (
            self.llm_enabled
            and self.llm_json_mode == "json_object"
            and urlsplit(self.llm_base_url or "").hostname == "api.cloudflare.com"
        ):
            raise ValueError(
                "LLM_JSON_MODE=json_object garbles answers on Cloudflare Workers AI: "
                "use LLM_JSON_MODE=off"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
