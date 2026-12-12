import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base, CreatedAt, UUIDPk, utcnow

PLATFORM_ROLES = ("platform_super_admin", "support_agent")


class User(UUIDPk, CreatedAt, Base):
    """A global identity. Tenant access comes only from memberships."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        # E.164 without spaces, e.g. +989121234567 (D-08). Login by SMS comes with phase 8.
        CheckConstraint(r"phone IS NULL OR phone ~ '^\+[1-9][0-9]{7,14}$'", name="phone_e164"),
        CheckConstraint(
            "platform_role IS NULL OR platform_role IN ('platform_super_admin', 'support_agent')",
            name="platform_role_valid",
        ),
        CheckConstraint("locale IN ('fa', 'en')", name="locale_valid"),
        CheckConstraint("theme IN ('system', 'light', 'dark')", name="theme_valid"),
    )

    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    phone: Mapped[str | None] = mapped_column(String(16), unique=True, nullable=True)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    platform_role: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Interface preferences (D-13, D-14), applied on every device the user signs in from.
    locale: Mapped[str] = mapped_column(
        String(8), nullable=False, default="fa", server_default="fa"
    )
    theme: Mapped[str] = mapped_column(
        String(8), nullable=False, default="system", server_default="system"
    )
    # Set for accounts created with a temporary password (bulk import): every endpoint except
    # /auth/me, /auth/logout and /auth/password refuses the session until it is changed.
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # TOTP secret, AES-GCM encrypted with SCHOOL_DATA_ENCRYPTION_KEY. Set during enrolment;
    # MFA is enforced only once mfa_enabled_at is set.
    mfa_totp_secret_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    mfa_enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Last accepted TOTP time step: a code can be used once.
    mfa_last_timestep: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )


class AuthSession(UUIDPk, CreatedAt, Base):
    """A login session. The refresh token is rotated on every use; only its hash is stored."""

    __tablename__ = "auth_sessions"
    __table_args__ = (
        Index("ix_auth_sessions_user_active", "user_id", postgresql_where="revoked_at IS NULL"),
        CheckConstraint("client IN ('web', 'native')", name="client_valid"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    refresh_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    rotation_counter: Mapped[int] = mapped_column(nullable=False, default=0, server_default="0")
    # The hash this session had before its last rotation, and when that rotation happened:
    # a request that raced the rotation (another tab) is told to retry instead of being
    # treated as token theft. See rotate_session.
    previous_refresh_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Whether that last rotation was a recovery (see rotate_session): a second one in a row
    # is treated as reuse, so a stolen token cannot be kept alive by trading recoveries.
    last_rotation_recovered: Mapped[bool] = mapped_column(
        nullable=False, default=False, server_default=false()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_used_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(256), nullable=True)
    # Authentication methods used for this session: "pwd" or "pwd+totp".
    amr: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pwd", server_default="pwd"
    )
    # "web": the refresh token lives in an httpOnly cookie. "native": the mobile or desktop app
    # keeps it in the OS keystore and sends it in the body. A token refreshes only through the
    # path its session was created for (ADR-0023).
    client: Mapped[str] = mapped_column(
        String(8), nullable=False, default="web", server_default="web"
    )


class PasswordResetToken(UUIDPk, CreatedAt, Base):
    """A one-time password reset link (REM-014). Only the SHA-256 of the token is stored.

    A new request replaces the open ones; using a link, or any password change, ends them all.
    Rows are kept (used or expired) as a short history and deleted with the user.
    """

    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        Index("ix_password_reset_tokens_user_open", "user_id", postgresql_where="used_at IS NULL"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # "used" (the password was set), "replaced" (a newer link) or "password_changed".
    ended_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
