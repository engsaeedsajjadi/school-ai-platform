"""Runtime configuration. Every secret comes from the environment; nothing has a usable default."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "test", "staging", "production"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SCHOOL_", env_file=None, extra="ignore")

    environment: Environment = "development"
    app_version: str = "0.1.0"

    database_url: str = Field(description="SQLAlchemy URL, e.g. postgresql+psycopg://...")
    redis_url: str = Field(description="redis://host:port/db")

    jwt_secret: SecretStr = Field(min_length=32)
    jwt_issuer: str = "school-ai-platform"
    jwt_audience: str = "school-ai-platform-api"
    access_token_ttl_seconds: int = Field(default=600, ge=60, le=3600)
    refresh_token_ttl_seconds: int = Field(default=14 * 24 * 3600, ge=3600)
    # A refresh token superseded less than this long ago gets "retry" (409) instead of
    # revoking the session: tabs sharing one cookie can race a rotation. It never issues a
    # token, so a stolen old token gains nothing inside the window either.
    refresh_race_grace_seconds: int = Field(default=10, ge=0, le=60)

    refresh_cookie_name: str = "sap_refresh"
    cookie_secure: bool = True

    login_max_failures_per_account: int = Field(default=5, ge=1)
    login_max_failures_per_ip: int = Field(default=30, ge=1)
    login_failure_window_seconds: int = Field(default=900, ge=60)

    # base64 of 32 random bytes (openssl rand -base64 32). Encrypts MFA secrets at rest.
    data_encryption_key: SecretStr | None = None
    # When true, platform and tenant administration needs a session that passed TOTP.
    mfa_required_for_admins: bool = False
    mfa_challenge_ttl_seconds: int = Field(default=300, ge=60, le=900)
    mfa_max_failures: int = Field(default=5, ge=1)
    support_grant_max_hours: int = Field(default=72, ge=1, le=720)

    log_level: str = "INFO"

    @model_validator(mode="after")
    def _production_guards(self) -> "Settings":
        if self.environment in ("staging", "production") and not self.cookie_secure:
            raise ValueError("SCHOOL_COOKIE_SECURE must be true outside development/test")
        if self.environment == "production":
            if not self.mfa_required_for_admins:
                raise ValueError("SCHOOL_MFA_REQUIRED_FOR_ADMINS must be true in production")
            if self.data_encryption_key is None:
                raise ValueError("SCHOOL_DATA_ENCRYPTION_KEY is required in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
