"""Runtime configuration. Every secret comes from the environment; nothing has a usable default."""

from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, model_validator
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

    # S3-compatible object storage for learning content (phase 5, ADR-0015). Files never go
    # in the database. Unset endpoint/bucket = uploads answer 503 storage_unavailable.
    storage_endpoint_url: str | None = None
    storage_region: str = "us-east-1"
    storage_bucket: str | None = None
    storage_access_key: SecretStr | None = None
    storage_secret_key: SecretStr | None = None
    content_max_upload_mb: int = Field(default=500, ge=1, le=5120)
    # Lifetime of a signed file URL. A video keeps requesting ranges while it plays, so this
    # bounds how long one URL can be used, not how long a download may take to start.
    file_url_ttl_seconds: int = Field(default=3600, ge=60, le=6 * 3600)
    # How long a device may keep a content file for offline use before it must re-check.
    offline_ttl_days: int = Field(default=14, ge=1, le=60)
    # Assignment files (phase 6): per file, and files per send.
    assignment_max_upload_mb: int = Field(default=25, ge=1, le=500)
    assignment_max_files: int = Field(default=10, ge=1, le=50)
    # Answers that reach the API this long after an exam attempt's deadline still count
    # (they left the device in time); later ones are refused.
    exam_grace_seconds: int = Field(default=30, ge=0, le=300)

    # Live classes (phase 7, ADR-0019). LiveKit carries the media; this API is the control
    # plane and the only issuer of LiveKit tokens. Unset URL/key/secret = joining a class
    # answers 503 live_unavailable (scheduling still works). Each also reads the plain
    # LIVEKIT_* name that LiveKit's own tools use.
    livekit_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("SCHOOL_LIVEKIT_URL", "LIVEKIT_URL", "livekit_url"),
        description="Server API URL (http(s):// or ws(s)://), LiveKit Cloud or self-hosted",
    )
    # The URL browsers and apps connect to, when it differs from the API's (private network).
    livekit_public_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "SCHOOL_LIVEKIT_PUBLIC_URL", "LIVEKIT_PUBLIC_URL", "livekit_public_url"
        ),
    )
    livekit_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "SCHOOL_LIVEKIT_API_KEY", "LIVEKIT_API_KEY", "livekit_api_key"
        ),
    )
    livekit_api_secret: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "SCHOOL_LIVEKIT_API_SECRET", "LIVEKIT_API_SECRET", "livekit_api_secret"
        ),
    )
    # Lifetime of a join token. A token only admits; LiveKit keeps a joined participant in
    # the room after it expires, and a reconnect asks this API for a fresh one.
    livekit_token_ttl_seconds: int = Field(
        default=600,
        ge=60,
        le=3600,
        validation_alias=AliasChoices(
            "SCHOOL_LIVEKIT_TOKEN_TTL", "LIVEKIT_TOKEN_TTL", "livekit_token_ttl_seconds"
        ),
    )
    livekit_request_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    livekit_max_retries: int = Field(default=2, ge=0, le=5)
    livekit_webhook_max_body_bytes: int = Field(default=64 * 1024, ge=1024, le=1024 * 1024)
    # Hosts may open the room this long before the scheduled start.
    live_join_early_minutes: int = Field(default=15, ge=0, le=120)
    live_chat_max_per_minute: int = Field(default=20, ge=1, le=120)
    # Recording needs this, object storage, LiveKit Egress, and consent (ADR-0019).
    live_recording_enabled: bool = False
    live_recording_retention_days: int = Field(default=90, ge=1, le=3650)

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
            if (
                self.livekit_api_secret is not None
                and len(self.livekit_api_secret.get_secret_value()) < 32
            ):
                raise ValueError("LIVEKIT_API_SECRET must be at least 32 characters in production")
        if (self.livekit_api_key is None) != (self.livekit_api_secret is None):
            raise ValueError("Set both LIVEKIT_API_KEY and LIVEKIT_API_SECRET, or neither")
        return self

    @property
    def livekit_configured(self) -> bool:
        return bool(self.livekit_url and self.livekit_api_key and self.livekit_api_secret)


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
