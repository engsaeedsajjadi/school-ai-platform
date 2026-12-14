"""Runtime configuration. Every secret comes from the environment; nothing has a usable default."""

from decimal import Decimal
from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "test", "staging", "production"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SCHOOL_", env_file=None, extra="ignore")

    environment: Environment = "development"
    app_version: str = "0.1.0"

    database_url: str = Field(description="SQLAlchemy URL, e.g. postgresql+psycopg://...")
    redis_url: str = Field(description="redis://host:port/db")
    # Connections each API or worker process keeps open, and how many more it may open under load.
    # Size them so (processes x (pool + overflow)) stays under PostgreSQL's max_connections.
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    # Connections older than this are replaced, so a proxy or firewall never cuts one mid-use.
    db_pool_recycle_seconds: int = Field(default=1800, ge=60)
    # A single SQL statement running longer than this is cancelled (0 turns the limit off). It
    # counts only the time a statement runs, not a request waiting on an AI model.
    db_statement_timeout_ms: int = Field(default=60_000, ge=0)
    # API processes `school-api serve` starts (uvicorn --workers). One Python process uses one
    # CPU core, so production runs about one per core; see docs/operations/PERFORMANCE.md.
    api_workers: int = Field(default=1, ge=1, le=32)
    # With more than one API process, each writes its request metrics here and GET /metrics
    # adds them up (prometheus_client multiprocess mode). `serve` empties it at start.
    metrics_multiproc_dir: str = "/app/run/prometheus"
    # Bearer token Prometheus sends to GET /metrics. Unset, /metrics answers outside production
    # only. At least 32 characters when set.
    metrics_token: SecretStr | None = Field(default=None, min_length=32)
    # The worker touches this file after every loop that reached the database; the container's
    # health check (`school-api worker-health`) fails when it grows old. The image sets it to a
    # directory only the app user can write; unset, the worker keeps no heartbeat.
    worker_heartbeat_file: str | None = None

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
    # Password reset by an e-mailed one-time link (REM-014). Needs SMTP and SCHOOL_PUBLIC_WEB_URL.
    password_reset_enabled: bool = True
    password_reset_ttl_minutes: int = Field(default=30, ge=5, le=1440)
    password_reset_per_account_per_hour: int = Field(default=3, ge=1, le=100)
    password_reset_per_ip_per_hour: int = Field(default=20, ge=1, le=10000)
    # Erasure on request and timed retention (REM-014 part 2, D-109). Days; 0 keeps the data.
    data_erasure_grace_days: int = Field(default=7, ge=0, le=90)
    retention_ai_conversation_days: int = Field(default=365, ge=0, le=3650)
    retention_notification_days: int = Field(default=180, ge=0, le=3650)
    retention_auth_session_days: int = Field(default=30, ge=0, le=3650)
    retention_password_reset_days: int = Field(default=7, ge=0, le=3650)
    # How often the worker runs the retention pass; 0 turns the timer off.
    retention_purge_interval_seconds: int = Field(default=86400, ge=0, le=604800)

    # Ceiling on requests per minute for the whole API, on top of the per-feature limits.
    # A signed-in client is counted by its access token, an anonymous one by its address.
    # 0 turns a limit off. Health checks, /metrics and signed provider webhooks are exempt.
    api_rate_limit_per_minute: int = Field(default=1200, ge=0)
    api_rate_limit_anonymous_per_minute: int = Field(default=300, ge=0)
    # Largest request body that is not a file upload (JSON, form posts), in KiB. Uploads are
    # capped by the upload settings below instead (core/body_limit.py).
    api_max_body_kb: int = Field(default=2048, ge=64, le=65536)
    # Requests one API process works on at once (0: the DB pool size plus its overflow), and
    # how long a request waits for a place before a 503 (core/admission.py).
    api_max_in_flight: int = Field(default=0, ge=0, le=1000)
    api_admission_wait_seconds: float = Field(default=3.0, gt=0, le=60)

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
    # Files shared in a live class (documents and images only).
    live_file_max_mb: int = Field(default=25, ge=1, le=500)
    live_max_files: int = Field(default=50, ge=1, le=500)
    # Guest links: requests per address per hour, and how long an admitted guest's media
    # token lives (they ask for a new one through their guest credential).
    live_guest_requests_per_hour: int = Field(default=20, ge=1, le=1000)
    # Recording needs this, object storage, LiveKit Egress, and consent (ADR-0019).
    live_recording_enabled: bool = False
    live_recording_retention_days: int = Field(default=90, ge=1, le=3650)
    # How often the worker deletes recordings past retention; 0 turns the timer off.
    live_recording_purge_interval_seconds: int = Field(default=21600, ge=0, le=86400)
    # How often the worker compares running recordings with the media server (a webhook may be
    # lost, a stop may fail); 0 turns the timer off.
    live_recording_sync_interval_seconds: int = Field(default=60, ge=0, le=3600)

    # --- Notifications (phase 8, ADR-0020) ---------------------------------------------------
    # Absolute web address used in links inside email and SMS, e.g. https://school.example.
    # Unset: messages carry the text only. In-app and push links are relative paths.
    public_web_url: str | None = Field(default=None, pattern=r"^https?://[^/?#]+$")
    # Email through any SMTP relay. Unset host = email off; a notification is kept in-app.
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = Field(
        default=None, description="From address, e.g. School <no-reply@x>"
    )
    smtp_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    # SMS through a provider adapter. Unset provider or key = SMS off.
    sms_provider: Literal["kavenegar"] | None = None
    sms_api_key: SecretStr | None = None
    sms_sender: str | None = Field(default=None, max_length=32)
    sms_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    # Only to point the adapter at a provider's test or regional endpoint.
    sms_api_base_url: str = Field(default="https://api.kavenegar.com", pattern=r"^https?://")
    # Web Push (RFC 8030/8291/8292). The VAPID private key is a P-256 key in PEM; the public
    # key the browser needs is derived from it. Push also needs SCHOOL_DATA_ENCRYPTION_KEY,
    # which encrypts the subscription keys at rest.
    webpush_vapid_private_key: SecretStr | None = None
    webpush_subject: str | None = Field(default=None, pattern=r"^(mailto:|https://)")
    webpush_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    webpush_ttl_seconds: int = Field(default=24 * 3600, ge=0, le=28 * 24 * 3600)
    # Push endpoints come from browsers; the server only posts to these push services.
    webpush_allowed_hosts: list[str] = Field(
        default=[
            "fcm.googleapis.com",
            "updates.push.services.mozilla.com",
            "push.apple.com",
            "notify.windows.com",
        ]
    )
    # Tests only: lets a local receiver on http://127.0.0.1 stand in for a push service.
    webpush_allow_insecure_endpoints: bool = False
    # Native push for the mobile app through Firebase Cloud Messaging HTTP v1 (ADR-0023). FCM
    # also delivers to iOS when the Firebase project has the APNs key. The service account is
    # the JSON key file's content, from the secret manager; it signs the OAuth token request.
    fcm_project_id: str | None = Field(default=None, pattern=r"^[a-z0-9-]{4,64}$")
    fcm_service_account_json: SecretStr | None = None
    fcm_endpoint: str = "https://fcm.googleapis.com"
    fcm_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    # Tests only: lets a local receiver on http://127.0.0.1 stand in for FCM and its token URL.
    fcm_allow_insecure_endpoints: bool = False
    # Crash reports from the native apps, per client address per hour (ADR-0023).
    client_report_max_per_hour: int = Field(default=30, ge=1, le=10000)
    # Delivery limits: past them a message is skipped (kept in-app), not queued.
    notify_max_attempts: int = Field(default=5, ge=1, le=10)
    notify_sms_max_per_user_per_day: int = Field(default=10, ge=0, le=200)
    notify_email_max_per_user_per_hour: int = Field(default=30, ge=0, le=500)
    notify_broadcasts_max_per_hour: int = Field(default=20, ge=1, le=500)
    # Reminders: an assignment due within this many hours and not handed in.
    notify_due_soon_hours: int = Field(default=24, ge=1, le=168)
    # The worker runs the periodic sweep (reminders, exam results, alerts, weekly reports)
    # every this many seconds; 0 = never (run `school-api notifications-sweep` from cron).
    notify_sweep_interval_seconds: int = Field(default=600, ge=0, le=86400)
    # Weekly report for guardians: weekday (0 = Monday … 6 = Sunday) and hour, school time.
    notify_weekly_report_weekday: int = Field(default=3, ge=0, le=6)
    notify_weekly_report_hour: int = Field(default=18, ge=0, le=23)

    # --- AI engine (phase 9, ADR-0021) ------------------------------------------------------
    # Two chat slots (primary, fallback) and one embedding slot. Each slot is an adapter kind
    # and its endpoint; nothing is tied to one vendor. Unset kind = slot off. With no chat
    # slot the AI features answer 503 ai_unavailable; with no embedding slot retrieval uses
    # full-text search only.
    #   openai     any OpenAI-compatible API (Ollama, vLLM, llama.cpp, LocalAI, hosted
    #              gateways) at <base_url>/chat/completions and <base_url>/embeddings
    #   anthropic  the Claude Messages API through the official SDK
    #   gemini     Google Gemini through its OpenAI-compatible endpoint; base URL, key
    #              (GEMINI_API_KEY) and model have defaults, see the gemini_* settings below
    # "external" marks a provider that the school does not run itself: data reaches it only
    # when the tenant's AI policy allows external providers, and with personal data removed.
    ai_primary_kind: Literal["openai", "anthropic", "gemini"] | None = None
    ai_primary_base_url: str | None = Field(default=None, pattern=r"^https?://")
    ai_primary_api_key: SecretStr | None = None
    ai_primary_model: str | None = None
    ai_primary_external: bool = True
    ai_primary_price_input_per_mtok: Decimal = Field(default=Decimal(0), ge=0)
    ai_primary_price_output_per_mtok: Decimal = Field(default=Decimal(0), ge=0)
    ai_fallback_kind: Literal["openai", "anthropic", "gemini"] | None = None
    ai_fallback_base_url: str | None = Field(default=None, pattern=r"^https?://")
    ai_fallback_api_key: SecretStr | None = None
    ai_fallback_model: str | None = None
    ai_fallback_external: bool = True
    ai_fallback_price_input_per_mtok: Decimal = Field(default=Decimal(0), ge=0)
    ai_fallback_price_output_per_mtok: Decimal = Field(default=Decimal(0), ge=0)
    ai_embedding_kind: Literal["openai", "gemini"] | None = None
    ai_embedding_base_url: str | None = Field(default=None, pattern=r"^https?://")
    ai_embedding_api_key: SecretStr | None = None
    ai_embedding_model: str | None = None
    ai_embedding_external: bool = True
    ai_embedding_price_input_per_mtok: Decimal = Field(default=Decimal(0), ge=0)
    # Google Gemini (D-110). With GEMINI_API_KEY set and no AI slot configured, Gemini fills
    # all three slots: the primary and fallback chat models and the embedding model below.
    # A slot of kind gemini takes its base URL, key and model from here unless its own
    # SCHOOL_AI_<SLOT>_* values are set. Gemini is always an external provider: the
    # organization's AI policy must allow external providers before any data reaches it.
    gemini_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("SCHOOL_GEMINI_API_KEY", "GEMINI_API_KEY", "gemini_api_key"),
    )
    gemini_base_url: str = Field(
        default="https://generativelanguage.googleapis.com/v1beta/openai", pattern=r"^https?://"
    )
    gemini_chat_model: str = Field(default="gemini-3.8-flash", min_length=1, max_length=128)
    gemini_fallback_model: str = Field(
        default="gemini-3.5-flash-lite", min_length=1, max_length=128
    )
    gemini_embedding_model: str = Field(
        default="gemini-embedding-001", min_length=1, max_length=128
    )
    ai_timeout_seconds: float = Field(default=60.0, gt=0, le=600)
    # Cap on one answer. Thinking models spend part of it reasoning before they answer.
    ai_max_output_tokens: int = Field(default=4096, ge=256, le=64_000)
    # Claude only: reasoning effort, and the API's server-side retry on another Claude model
    # when a safety classifier declines (beta, on by default).
    ai_anthropic_effort: Literal["low", "medium", "high"] = "medium"
    ai_anthropic_server_fallback: bool = True
    ai_requests_per_minute_per_user: int = Field(default=10, ge=1, le=600)
    ai_cache_ttl_seconds: int = Field(default=7 * 24 * 3600, ge=0, le=90 * 24 * 3600)
    # A slot that failed this many times in a row is skipped for the cooldown.
    ai_breaker_failures: int = Field(default=3, ge=1, le=50)
    ai_breaker_cooldown_seconds: int = Field(default=60, ge=5, le=3600)
    # Retrieval: chunk size in characters and how many chunks reach the prompt.
    ai_chunk_chars: int = Field(default=1200, ge=300, le=3500)
    ai_retrieval_top_k: int = Field(default=4, ge=1, le=12)
    # Files larger than this are not read for the index.
    ai_index_max_file_mb: int = Field(default=20, ge=1, le=200)
    # Reading images, speech to text and text to speech (REM-007, ADR-0021). Each is off until
    # its kind is set; a learner's image or voice never goes to an external provider.
    ai_ocr_kind: Literal["tesseract"] | None = None
    ai_ocr_command: str = "tesseract"
    ai_ocr_languages: str = Field(default="fas+eng", pattern=r"^[a-z_]{3,16}(\+[a-z_]{3,16}){0,5}$")
    ai_stt_kind: Literal["openai"] | None = None
    ai_stt_base_url: str | None = Field(default=None, pattern=r"^https?://")
    ai_stt_api_key: SecretStr | None = None
    ai_stt_model: str | None = None
    ai_stt_external: bool = True
    ai_tts_kind: Literal["espeak", "openai"] | None = None
    ai_tts_command: str = "espeak-ng"
    ai_tts_base_url: str | None = Field(default=None, pattern=r"^https?://")
    ai_tts_api_key: SecretStr | None = None
    ai_tts_model: str | None = None
    ai_tts_voice: str = Field(default="fa", min_length=1, max_length=64)
    ai_tts_external: bool = True
    ai_media_max_mb: int = Field(default=10, ge=1, le=100)
    ai_tts_max_chars: int = Field(default=1500, ge=100, le=10_000)
    # The tutor's answer as server-sent events while it is written (REM-012).
    ai_stream_enabled: bool = True

    # --- Branding (REM-010) -------------------------------------------------------------
    branding_logo_max_kb: int = Field(default=512, ge=16, le=5120)

    # --- SaaS and billing (phase 12, ADR-0024) ----------------------------------------------
    # off: one school runs the platform for itself; no plan limits apply.
    # saas: every tenant is on a plan; limits, features and invoices apply.
    billing_mode: Literal["off", "saas"] = "off"
    # Stripe (card payments in other currencies). Both keys come from the secret manager.
    stripe_secret_key: SecretStr | None = None
    stripe_webhook_secret: SecretStr | None = None
    stripe_api_base: str = Field(default="https://api.stripe.com", pattern=r"^https?://[^?#]+$")
    stripe_webhook_tolerance_seconds: int = Field(default=300, ge=30, le=3600)
    # Zarinpal (Iranian cards, rials only). The merchant id is from the Zarinpal panel.
    zarinpal_merchant_id: SecretStr | None = None
    zarinpal_api_base: str = Field(
        default="https://payment.zarinpal.com", pattern=r"^https?://[^?#]+$"
    )
    billing_allow_insecure_endpoints: bool = False
    billing_timeout_seconds: float = Field(default=15.0, gt=0, le=120)
    # The worker moves subscriptions forward (renewals, past due, suspension) this often.
    billing_sweep_interval_seconds: int = Field(default=3600, ge=0, le=86400)
    # Public forms (demo request, school sign-up, feedback): per address per hour.
    public_form_max_per_hour: int = Field(default=10, ge=1, le=1000)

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
            if not urlsplit(self.redis_url).password:
                # Valkey without a password lets anything on the network read rate-limit and
                # lock state and flush it (SEC-14).
                raise ValueError("SCHOOL_REDIS_URL must carry a password in production")
            if (
                self.livekit_api_secret is not None
                and len(self.livekit_api_secret.get_secret_value()) < 32
            ):
                raise ValueError("LIVEKIT_API_SECRET must be at least 32 characters in production")
            if self.webpush_allow_insecure_endpoints:
                raise ValueError("SCHOOL_WEBPUSH_ALLOW_INSECURE_ENDPOINTS is for tests only")
            if self.fcm_allow_insecure_endpoints:
                raise ValueError("SCHOOL_FCM_ALLOW_INSECURE_ENDPOINTS is for tests only")
            if self.billing_allow_insecure_endpoints:
                raise ValueError("SCHOOL_BILLING_ALLOW_INSECURE_ENDPOINTS is for tests only")
            if self.smtp_host and self.smtp_security == "none":
                raise ValueError("SCHOOL_SMTP_SECURITY=none is not allowed in production")
        self._apply_gemini_defaults()
        for slot in ("primary", "fallback", "embedding"):
            kind = getattr(self, f"ai_{slot}_kind")
            if kind is None:
                continue
            if not getattr(self, f"ai_{slot}_model"):
                raise ValueError(f"SCHOOL_AI_{slot.upper()}_MODEL is required with its kind")
            if kind == "openai" and not getattr(self, f"ai_{slot}_base_url"):
                raise ValueError(f"SCHOOL_AI_{slot.upper()}_BASE_URL is required for openai")
            if kind == "anthropic" and getattr(self, f"ai_{slot}_api_key") is None:
                raise ValueError(f"SCHOOL_AI_{slot.upper()}_API_KEY is required for anthropic")
            if kind == "gemini" and getattr(self, f"ai_{slot}_api_key") is None:
                raise ValueError(
                    f"GEMINI_API_KEY is required for SCHOOL_AI_{slot.upper()}_KIND=gemini"
                )
        for slot in ("stt", "tts"):
            if getattr(self, f"ai_{slot}_kind") == "openai":
                if not getattr(self, f"ai_{slot}_base_url"):
                    raise ValueError(f"SCHOOL_AI_{slot.upper()}_BASE_URL is required for openai")
                if not getattr(self, f"ai_{slot}_model"):
                    raise ValueError(f"SCHOOL_AI_{slot.upper()}_MODEL is required for openai")
        if (self.fcm_project_id is None) != (self.fcm_service_account_json is None):
            raise ValueError("Set both SCHOOL_FCM_PROJECT_ID and SCHOOL_FCM_SERVICE_ACCOUNT_JSON")
        if (self.livekit_api_key is None) != (self.livekit_api_secret is None):
            raise ValueError("Set both LIVEKIT_API_KEY and LIVEKIT_API_SECRET, or neither")
        return self

    def _apply_gemini_defaults(self) -> None:
        """Fill the AI slots that use Gemini from the gemini_* settings (D-110)."""
        slots = ("primary", "fallback", "embedding")
        if self.gemini_api_key is not None and all(
            getattr(self, f"ai_{slot}_kind") is None for slot in slots
        ):
            for slot in slots:
                object.__setattr__(self, f"ai_{slot}_kind", "gemini")
        models = {
            "primary": self.gemini_chat_model,
            "fallback": self.gemini_fallback_model,
            "embedding": self.gemini_embedding_model,
        }
        for slot in slots:
            if getattr(self, f"ai_{slot}_kind") != "gemini":
                continue
            if not getattr(self, f"ai_{slot}_base_url"):
                object.__setattr__(self, f"ai_{slot}_base_url", self.gemini_base_url)
            if getattr(self, f"ai_{slot}_api_key") is None:
                object.__setattr__(self, f"ai_{slot}_api_key", self.gemini_api_key)
            if not getattr(self, f"ai_{slot}_model"):
                object.__setattr__(self, f"ai_{slot}_model", models[slot])
            # Google runs it, not the school: never treated as a school-run server.
            object.__setattr__(self, f"ai_{slot}_external", True)

    @property
    def email_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_from)

    @property
    def sms_configured(self) -> bool:
        return bool(self.sms_provider and self.sms_api_key)

    @property
    def push_configured(self) -> bool:
        return bool(
            self.webpush_vapid_private_key and self.webpush_subject and self.data_encryption_key
        )

    @property
    def fcm_configured(self) -> bool:
        return bool(
            self.fcm_project_id and self.fcm_service_account_json and self.data_encryption_key
        )

    @property
    def ai_configured(self) -> bool:
        return self.ai_primary_kind is not None or self.ai_fallback_kind is not None

    @property
    def livekit_configured(self) -> bool:
        return bool(self.livekit_url and self.livekit_api_key and self.livekit_api_secret)


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
