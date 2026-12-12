"""SaaS plans, subscriptions, invoices and payments (phase 12, ADR-0024).

Platform level (no tenant, no row-level security; only platform routes write them):
- `plans`: what can be sold. Prices are integers in the currency's smallest unit (rial,
  cent). Limits and features are validated keys (see `limits.py`); a limit of null is
  unlimited. Nothing about a plan is fixed in code: migration 0017 only seeds four rows.
- `platform_settings`: billing settings the super admin can change (see `settings.py`).
- `cost_entries`: infrastructure cost per month, for the margin report.
- `lead_requests`: demo requests and school sign-up requests from the public site.
- `feedback_entries`: product feedback from the site or the apps.

Tenant level (forced row-level security, migration 0017): `subscriptions` (one per tenant),
`invoices`, `payments` and `billing_events`. Rows are visible to their own tenant, to the
worker, and to the billing platform scope (`app.billing_platform`), which only the super
admin's billing routes and a verified payment callback set. That scope opens these four
tables only; it opens nothing of a school's own data.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base, CreatedAt, UUIDPk, utcnow

INTERVALS = ("month", "year")
SUBSCRIPTION_STATUSES = ("trialing", "active", "past_due", "suspended", "canceled")
INVOICE_STATUSES = ("open", "paid", "void")
INVOICE_KINDS = ("subscription", "proration", "manual")
PAYMENT_PROVIDERS = ("manual", "stripe", "zarinpal")
PAYMENT_STATUSES = ("pending", "succeeded", "failed", "canceled")
LEAD_KINDS = ("demo", "signup")
LEAD_STATUSES = ("new", "contacted", "approved", "rejected")
FEEDBACK_CATEGORIES = ("idea", "problem", "praise", "other")
CURRENCY_PATTERN = r"^[A-Z]{3}$"
CODE_PATTERN = r"^[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?$"


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Plan(UUIDPk, CreatedAt, Base):
    __tablename__ = "plans"
    __table_args__ = (
        CheckConstraint(f"code ~ '{CODE_PATTERN}'", name="code_format"),
        CheckConstraint(f"currency ~ '{CURRENCY_PATTERN}'", name="currency_format"),
        CheckConstraint(_in("interval", INTERVALS), name="interval_valid"),
        CheckConstraint("price_minor >= 0", name="price_nonnegative"),
        CheckConstraint("trial_days BETWEEN 0 AND 365", name="trial_days_range"),
        CheckConstraint("jsonb_typeof(limits) = 'object'", name="limits_object"),
        CheckConstraint("jsonb_typeof(features) = 'array'", name="features_array"),
    )

    code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    name_fa: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    description_fa: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    price_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    interval: Mapped[str] = mapped_column(String(8), nullable=False)
    trial_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    limits: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    features: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    # Shown on the pricing page and offered to tenants; a hidden plan is sold by hand.
    public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # An inactive plan takes no new subscribers; existing ones keep it.
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Enterprise and the like: the page shows "contact us" instead of a checkout.
    contact_sales: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class PlatformSetting(Base):
    __tablename__ = "platform_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class Subscription(UUIDPk, CreatedAt, Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint(_in("status", SUBSCRIPTION_STATUSES), name="status_valid"),
        CheckConstraint("current_period_end > current_period_start", name="period_order"),
        Index("ix_subscriptions_status_period", "status", "current_period_end"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("plans.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    current_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    trial_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Set by a downgrade: the plan that starts with the next period.
    pending_plan_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("plans.id", ondelete="SET NULL"), nullable=True
    )
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # When the subscription first fell behind on payment (the grace period counts from it).
    past_due_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The first time this tenant paid (conversion from trial).
    first_paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class Invoice(UUIDPk, CreatedAt, Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(_in("status", INVOICE_STATUSES), name="status_valid"),
        CheckConstraint(_in("kind", INVOICE_KINDS), name="kind_valid"),
        CheckConstraint(f"currency ~ '{CURRENCY_PATTERN}'", name="currency_format"),
        CheckConstraint(
            "subtotal_minor >= 0 AND tax_minor >= 0 AND total_minor = subtotal_minor + tax_minor",
            name="amounts_consistent",
        ),
        CheckConstraint(
            "amount_paid_minor >= 0 AND amount_refunded_minor >= 0 "
            "AND amount_refunded_minor <= amount_paid_minor",
            name="paid_refunded_valid",
        ),
        CheckConstraint("jsonb_typeof(lines) = 'array'", name="lines_array"),
        Index("ix_invoices_tenant_created", "tenant_id", "created_at"),
        Index("ix_invoices_status_due", "status", "due_at"),
        # One invoice per subscription period, so a retried renewal cannot bill twice.
        Index(
            "uq_invoices_period",
            "subscription_id",
            "kind",
            "period_start",
            unique=True,
            postgresql_where=text("kind = 'subscription' AND status <> 'void'"),
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("subscriptions.id", ondelete="SET NULL"), nullable=True
    )
    plan_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("plans.id", ondelete="SET NULL"), nullable=True
    )
    number: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(8), nullable=False, default="open")
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    subtotal_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tax_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    total_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    amount_paid_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    amount_refunded_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # [{"description": str, "amount_minor": int}]
    lines: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # What the plan change does once this invoice is paid: {"upgrade_to": plan id}.
    on_paid: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )


class Payment(UUIDPk, CreatedAt, Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint(_in("provider", PAYMENT_PROVIDERS), name="provider_valid"),
        CheckConstraint(_in("status", PAYMENT_STATUSES), name="status_valid"),
        CheckConstraint("amount_minor > 0", name="amount_positive"),
        CheckConstraint(
            "refunded_minor >= 0 AND refunded_minor <= amount_minor", name="refund_range"
        ),
        UniqueConstraint("provider", "provider_ref", name="uq_payments_provider_ref"),
        Index("ix_payments_invoice", "invoice_id"),
        Index("ix_payments_tenant_created", "tenant_id", "created_at"),
        # At most one checkout in flight per invoice: a second click reuses it.
        Index(
            "uq_payments_one_pending",
            "invoice_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    # The provider's id for this attempt (Stripe Checkout Session, Zarinpal Authority, or the
    # bank-transfer reference typed in by the super admin).
    provider_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    # The provider's id for the money itself once it moved (PaymentIntent, ref_id).
    provider_payment_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    refunded_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    failure_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    redirect_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class BillingEvent(UUIDPk, Base):
    """Each provider event, once. The unique key turns a redelivered webhook into a no-op."""

    __tablename__ = "billing_events"
    __table_args__ = (
        CheckConstraint(_in("provider", PAYMENT_PROVIDERS), name="provider_valid"),
        UniqueConstraint("provider", "event_id", name="uq_billing_events_provider_event"),
    )

    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True
    )
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("payments.id", ondelete="SET NULL"), nullable=True
    )
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class CostEntry(UUIDPk, CreatedAt, Base):
    __tablename__ = "cost_entries"
    __table_args__ = (
        CheckConstraint(f"currency ~ '{CURRENCY_PATTERN}'", name="currency_format"),
        CheckConstraint("amount_minor >= 0", name="amount_nonnegative"),
        CheckConstraint("EXTRACT(DAY FROM month) = 1", name="month_first_day"),
        Index("ix_cost_entries_month", "month"),
    )

    month: Mapped[datetime] = mapped_column(Date, nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class LeadRequest(UUIDPk, CreatedAt, Base):
    """A demo request or a school sign-up request from the public site. A sign-up becomes a
    tenant only when the super admin approves it (no automatic accounts from a web form)."""

    __tablename__ = "lead_requests"
    __table_args__ = (
        CheckConstraint(_in("kind", LEAD_KINDS), name="kind_valid"),
        CheckConstraint(_in("status", LEAD_STATUSES), name="status_valid"),
        Index("ix_lead_requests_status_created", "status", "created_at"),
    )

    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="new")
    organization_name: Mapped[str] = mapped_column(String(200), nullable=False)
    contact_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    role: Mapped[str | None] = mapped_column(String(80), nullable=True)
    student_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    city: Mapped[str | None] = mapped_column(String(80), nullable=True)
    message: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    plan_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    desired_slug: Mapped[str | None] = mapped_column(String(63), nullable=True)
    # The tenant made from an approved sign-up. Named apart from `tenant_id` on purpose:
    # this is a platform record about a prospect, not data owned by that tenant.
    provisioned_tenant: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True
    )
    handled_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    admin_note: Mapped[str] = mapped_column(String(1000), nullable=False, default="")


class FeedbackEntry(UUIDPk, CreatedAt, Base):
    __tablename__ = "feedback_entries"
    __table_args__ = (
        CheckConstraint(_in("category", FEEDBACK_CATEGORIES), name="category_valid"),
        CheckConstraint("rating IS NULL OR rating BETWEEN 1 AND 5", name="rating_range"),
        CheckConstraint(_in("source", ("site", "app")), name="source_valid"),
        Index("ix_feedback_entries_created", "created_at"),
    )

    source: Mapped[str] = mapped_column(String(8), nullable=False)
    category: Mapped[str] = mapped_column(String(16), nullable=False)
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    message: Mapped[str] = mapped_column(String(2000), nullable=False)
    page: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # Only when the sender asks to be answered.
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class InvoiceCounter(Base):
    """The last invoice number of each year. One locked row makes numbering gapless."""

    __tablename__ = "invoice_counters"
    __table_args__ = (CheckConstraint("last >= 0", name="last_nonnegative"),)

    year: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    last: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
