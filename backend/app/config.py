"""Settings, read from environment variables and the repo-root `.env` file.

Real environment variables win over `.env`; that is how Vercel passes secrets.
Secrets are `SecretStr`, so printing the settings never shows them.
"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]

CommaList = Annotated[list[str], NoDecode]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",  # the shared .env also holds VITE_* and TZ
    )

    # Postgres through Supabase's transaction pooler, as the `postgres` role.
    # That role bypasses row-level security (see app/db.py).
    database_url: SecretStr
    supabase_url: str
    supabase_publishable_key: SecretStr | None = None
    supabase_jwt_verify: Literal["jwks", "auth_server"] = "jwks"
    owner_user_id: UUID
    ingest_token: SecretStr

    groq_api_key: SecretStr | None = None
    groq_model: str | None = None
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

    @field_validator("supabase_url")
    @classmethod
    def strip_url_slash(cls, value: str) -> str:
        return value.rstrip("/")


@lru_cache
def get_settings() -> Settings:
    return Settings()
