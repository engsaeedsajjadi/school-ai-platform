"""Notifications (phase 8, ADR-0020).

- `notifications` is the in-app inbox: one row per recipient and event, kept even when no
  other channel is configured. `dedup_key` makes an event idempotent per recipient, so a
  retried request or a repeated sweep never notifies twice.
- `notification_deliveries` is one row per notification and outside channel (email, sms,
  push). The row is the state machine of the send (queued, sent, failed, skipped) and the
  history the staff see; the work itself runs on the PostgreSQL job queue (ADR-0012).
- Preferences are opt-outs: a missing row means the default for that category and channel.
- A push subscription's keys are encrypted at rest; the endpoint is a capability URL of the
  browser's push service and is never shown back.
- Broadcasts are staff messages to a school, a grade level or a class; they fan out into
  notifications when they are sent (now or at their scheduled time).
- Templates are per-tenant overrides of the built-in texts.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base, CreatedAt, UUIDPk
from school_api.modules.academics.models import SchoolOwned, _in, _school_fk

# Event kinds. Each has default channels per recipient role (see service.DEFAULTS).
CATEGORIES = (
    "assignment_new",
    "assignment_due_soon",
    "grade_recorded",
    "attendance_absent",
    "attendance_late",
    "exam_new",
    "exam_results",
    "live_new",
    "live_changed",
    "message",  # a teacher or the school wrote to a class, a grade or the school
    "conversation",  # a reply in a guardian-school conversation
    "academic_alert",
    "weekly_report",
    "guardian_link",  # a guardian's link request was decided
    "review_due",  # spaced-repetition reviews are due today (phase 10)
)
CHANNELS = ("email", "sms", "push")
DELIVERY_STATUSES = ("queued", "sending", "sent", "failed", "skipped")
BROADCAST_AUDIENCES = ("school", "grade_level", "classroom", "teacher_assignment")
BROADCAST_STATUSES = ("scheduled", "sent", "cancelled")
LOCALES = ("fa", "en")


class TenantOwned(UUIDPk, CreatedAt):
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )


class Notification(TenantOwned, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(_in("category", CATEGORIES), name="category_valid"),
        CheckConstraint("char_length(title) BETWEEN 1 AND 200", name="title_length"),
        CheckConstraint("char_length(body) <= 2000", name="body_length"),
        # Links are paths inside the web app, never absolute: no open redirect from a click.
        CheckConstraint("link IS NULL OR link ~ '^/[^/]'", name="link_relative"),
        UniqueConstraint("tenant_id", "id", name="uq_notifications_scope_id"),
        Index(
            "uq_notifications_dedup",
            "tenant_id",
            "user_id",
            "dedup_key",
            unique=True,
            postgresql_where=text("dedup_key IS NOT NULL"),
        ),
        Index("ix_notifications_inbox", "user_id", "created_at"),
        Index(
            "ix_notifications_unread",
            "user_id",
            postgresql_where=text("read_at IS NULL"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    school_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    link: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Ids only (the student a guardian is told about, the source object); never free text.
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    dedup_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationDelivery(TenantOwned, Base):
    __tablename__ = "notification_deliveries"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "notification_id"],
            ["notifications.tenant_id", "notifications.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(_in("channel", CHANNELS), name="channel_valid"),
        CheckConstraint(_in("status", DELIVERY_STATUSES), name="status_valid"),
        CheckConstraint("attempts >= 0", name="attempts_positive"),
        UniqueConstraint("notification_id", "channel"),
        Index("ix_notification_deliveries_status", "tenant_id", "status", "created_at"),
        # Rate limits count recent sends per recipient and channel.
        Index("ix_notification_deliveries_user", "user_id", "channel", "created_at"),
    )

    notification_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    school_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    channel: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    provider_message_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # A short code (smtp_rejected, provider_unavailable, rate_limited, no_address, ...), never
    # the recipient's address or the provider's raw answer.
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"
    __table_args__ = (
        CheckConstraint(_in("category", CATEGORIES), name="category_valid"),
        CheckConstraint(_in("channel", (*CHANNELS, "in_app")), name="channel_valid"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    category: Mapped[str] = mapped_column(String(32), primary_key=True)
    channel: Mapped[str] = mapped_column(String(8), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PushSubscription(TenantOwned, Base):
    __tablename__ = "push_subscriptions"
    __table_args__ = (
        # Plain HTTP only to the loopback address, for a local receiver in tests; the app refuses
        # it unless SCHOOL_WEBPUSH_ALLOW_INSECURE_ENDPOINTS, which production settings reject.
        CheckConstraint(
            "endpoint ~ '^https://' OR endpoint ~ '^http://127\\.0\\.0\\.1:'", name="endpoint_https"
        ),
        Index(
            "uq_push_subscriptions_endpoint",
            "tenant_id",
            "endpoint_hash",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index("ix_push_subscriptions_user", "user_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    endpoint: Mapped[str] = mapped_column(Text, nullable=False)
    endpoint_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # Encrypted with the data encryption key (core.crypto), bound to the row id.
    keys_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


PUSH_PLATFORMS = ("android", "ios")


class PushDevice(TenantOwned, Base):
    """A phone that installed the mobile app (ADR-0023). The FCM registration token is a
    capability: it is stored encrypted and bound to the row, and only its hash is indexed."""

    __tablename__ = "push_devices"
    __table_args__ = (
        CheckConstraint(_in("platform", PUSH_PLATFORMS), name="platform_valid"),
        Index(
            "uq_push_devices_token",
            "tenant_id",
            "token_hash",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index("ix_push_devices_user", "user_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    platform: Mapped[str] = mapped_column(String(8), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    token_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    app_version: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationBroadcast(SchoolOwned, Base):
    __tablename__ = "notification_broadcasts"
    __table_args__ = (
        _school_fk(),
        CheckConstraint(_in("audience", BROADCAST_AUDIENCES), name="audience_valid"),
        CheckConstraint(_in("status", BROADCAST_STATUSES), name="status_valid"),
        CheckConstraint("audience = 'school' OR target_id IS NOT NULL", name="target_needed"),
        CheckConstraint("to_students OR to_guardians OR to_teachers", name="someone"),
        CheckConstraint("char_length(title) BETWEEN 1 AND 200", name="title_length"),
        CheckConstraint("char_length(body) BETWEEN 1 AND 2000", name="body_length"),
        Index("ix_notification_broadcasts_due", "status", "scheduled_at"),
        Index("ix_notification_broadcasts_sender", "sender_user_id", "created_at"),
    )

    sender_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    audience: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    to_students: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    to_guardians: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    to_teachers: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    urgent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="scheduled")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recipient_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class NotificationTemplate(TenantOwned, Base):
    """A tenant's own wording for one category and language. Placeholders are `$name`."""

    __tablename__ = "notification_templates"
    __table_args__ = (
        CheckConstraint(_in("category", CATEGORIES), name="category_valid"),
        CheckConstraint(_in("locale", LOCALES), name="locale_valid"),
        CheckConstraint("char_length(title) BETWEEN 1 AND 200", name="title_length"),
        CheckConstraint("char_length(body) <= 2000", name="body_length"),
        UniqueConstraint("tenant_id", "category", "locale"),
    )

    category: Mapped[str] = mapped_column(String(32), nullable=False)
    locale: Mapped[str] = mapped_column(String(8), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    updated_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
