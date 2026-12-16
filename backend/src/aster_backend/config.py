from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    database_url: str = "sqlite:///./data/aster.db"
    llm_provider: Literal["gemini", "mock"] = "mock"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_input_usd_per_million_tokens: float | None = None
    gemini_output_usd_per_million_tokens: float | None = None
    supabase_url: str | None = None
    supabase_anon_key: str | None = None
    supabase_publishable_key: str | None = None
    dev_auth_token: str | None = None
    dev_user_id: str = "local-user"
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5217",
        "http://127.0.0.1:5217",
    ]
    enable_calendar_simulation: bool = False
    google_oauth_client_id: str | None = None
    google_oauth_client_secret: str | None = None
    google_oauth_redirect_uri: str | None = None
    google_gmail_oauth_client_id: str | None = None
    google_gmail_oauth_client_secret: str | None = None
    google_gmail_oauth_redirect_uri: str | None = None
    oauth_token_encryption_key: str | None = None
    gmail_content_to_gemini_enabled: bool = False
    gmail_send_enabled: bool = False
    enable_controlled_browser: bool = False
    enable_public_browser: bool = False
    public_browser_wsl_distro: str = "Ubuntu"
    gmail_synthetic_test_only: bool = True
    gmail_synthetic_test_label: str = "ASTER_SYNTHETIC_TEST"
    gmail_synthetic_test_marker: str = "ASTER_SYNTHETIC_TEST"
    gmail_restricted_data_policy_confirmed: bool = False
    gmail_allow_real_content_to_gemini: bool = False
    gmail_reconciliation_retention_hours: int = Field(default=24, ge=1, le=168)
    max_agent_turns: int = 4
    max_command_length: int = 4000
    approval_ttl_minutes: int = 15
    database_echo: bool = False

    @property
    def supabase_api_key(self) -> str | None:
        return self.supabase_publishable_key or self.supabase_anon_key

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_origins(cls, value: str | list[str]) -> str | list[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("dev_user_id")
    @classmethod
    def validate_dev_user(cls, value: str) -> str:
        if not value or len(value) > 128:
            raise ValueError("DEV_USER_ID must be between 1 and 128 characters")
        return value


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.database_url.startswith("sqlite:"):
        path_part = settings.database_url.split("///", maxsplit=1)[-1]
        if path_part != ":memory:":
            Path(path_part).parent.mkdir(parents=True, exist_ok=True)
    return settings
