import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator

from school_api.modules.billing.limits import validate_features, validate_limits
from school_api.modules.billing.models import CODE_PATTERN, CURRENCY_PATTERN

Code = Annotated[str, StringConstraints(pattern=CODE_PATTERN, max_length=32)]
Currency = Annotated[str, StringConstraints(pattern=CURRENCY_PATTERN)]
Provider = Literal["stripe", "zarinpal"]


class PlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    code: str
    name: str
    name_fa: str
    description: str
    description_fa: str
    price_minor: int
    currency: str
    interval: str
    trial_days: int
    limits: dict[str, int | None]
    features: list[str]
    public: bool
    active: bool
    contact_sales: bool
    sort_order: int


class PlanIn(BaseModel):
    code: Code
    name: str = Field(min_length=1, max_length=80)
    name_fa: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=500)
    description_fa: str = Field(default="", max_length=500)
    price_minor: int = Field(ge=0, le=10**15)
    currency: Currency
    interval: Literal["month", "year"] = "month"
    trial_days: int = Field(default=0, ge=0, le=365)
    limits: dict[str, Any] = Field(default_factory=dict)
    features: list[str] = Field(default_factory=list)
    public: bool = True
    active: bool = True
    contact_sales: bool = False
    sort_order: int = Field(default=0, ge=0, le=10_000)

    @field_validator("limits")
    @classmethod
    def _limits(cls, v: Any) -> dict[str, int | None]:
        return validate_limits(v)

    @field_validator("features")
    @classmethod
    def _features(cls, v: Any) -> list[str]:
        return validate_features(v)


class PlanUpdate(BaseModel):
    """Everything but the code. A price change applies from each subscriber's next period."""

    name: str | None = Field(default=None, min_length=1, max_length=80)
    name_fa: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    description_fa: str | None = Field(default=None, max_length=500)
    price_minor: int | None = Field(default=None, ge=0, le=10**15)
    currency: Currency | None = None
    interval: Literal["month", "year"] | None = None
    trial_days: int | None = Field(default=None, ge=0, le=365)
    limits: dict[str, Any] | None = None
    features: list[str] | None = None
    public: bool | None = None
    active: bool | None = None
    contact_sales: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=10_000)

    @field_validator("limits")
    @classmethod
    def _limits(cls, v: Any) -> dict[str, int | None] | None:
        return None if v is None else validate_limits(v)

    @field_validator("features")
    @classmethod
    def _features(cls, v: Any) -> list[str] | None:
        return None if v is None else validate_features(v)


class SubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    tenant_id: uuid.UUID
    plan_id: uuid.UUID
    status: str
    current_period_start: datetime
    current_period_end: datetime
    trial_ends_at: datetime | None
    pending_plan_id: uuid.UUID | None
    cancel_at_period_end: bool
    canceled_at: datetime | None
    past_due_since: datetime | None


class InvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    tenant_id: uuid.UUID
    number: str
    kind: str
    status: str
    currency: str
    subtotal_minor: int
    tax_minor: int
    total_minor: int
    amount_paid_minor: int
    amount_refunded_minor: int
    lines: list[dict[str, Any]]
    period_start: datetime | None
    period_end: datetime | None
    due_at: datetime
    paid_at: datetime | None
    voided_at: datetime | None
    created_at: datetime


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    tenant_id: uuid.UUID
    invoice_id: uuid.UUID
    provider: str
    status: str
    amount_minor: int
    currency: str
    refunded_minor: int
    failure_code: str | None
    completed_at: datetime | None
    created_at: datetime


class UsageLine(BaseModel):
    key: str
    label: str
    used: int | None
    limit: int | None


class BillingOverview(BaseModel):
    mode: Literal["off", "saas"]
    plan: PlanOut | None
    pending_plan: PlanOut | None
    subscription: SubscriptionOut | None
    writable: bool
    usage: list[UsageLine]
    open_invoices: list[InvoiceOut]
    providers: list[str]
    bank_transfer: bool
    seller_name: str
    support_email: str


class SubscribeIn(BaseModel):
    plan_code: Code


class PlanChangeOut(BaseModel):
    subscription: SubscriptionOut
    effective: Literal["now", "period_end"]
    invoice: InvoiceOut | None


class CancelIn(BaseModel):
    # The tenant's own cancel always waits for the period end. The super admin can end now.
    at_period_end: bool = True


class CheckoutIn(BaseModel):
    provider: Provider


class CheckoutOut(BaseModel):
    payment_id: uuid.UUID
    redirect_url: str


class PaymentStatusOut(BaseModel):
    payment: PaymentOut
    invoice: InvoiceOut


class InvoicePage(BaseModel):
    items: list[InvoiceOut]
    total: int
    limit: int
    offset: int


class PaymentPage(BaseModel):
    items: list[PaymentOut]
    total: int
    limit: int
    offset: int


# --- Platform -----------------------------------------------------------------------------


class TenantBillingRow(BaseModel):
    tenant_id: uuid.UUID
    tenant_name: str
    tenant_slug: str
    tenant_status: str
    plan_code: str | None
    subscription_status: str | None
    current_period_end: datetime | None
    open_due_minor: int
    currency: str | None
    created_at: datetime


class TenantBillingPage(BaseModel):
    items: list[TenantBillingRow]
    total: int
    limit: int
    offset: int


class TenantBillingDetail(BaseModel):
    row: TenantBillingRow
    subscription: SubscriptionOut | None
    plan: PlanOut | None
    usage: list[UsageLine]
    invoices: list[InvoiceOut]
    payments: list[PaymentOut]


class PlatformSubscribeIn(BaseModel):
    plan_code: Code
    # A plan sold by hand (Enterprise) usually starts without a trial.
    allow_trial: bool = False


class TenantStatusIn(BaseModel):
    status: Literal["active", "suspended"]
    reason: str = Field(min_length=3, max_length=300)


class ManualPaymentIn(BaseModel):
    # The bank's reference for the transfer; recorded once (a second one with it is refused).
    reference: str = Field(min_length=3, max_length=120, pattern=r"^[A-Za-z0-9._/-]+$")
    amount_minor: int = Field(gt=0)
    paid_at: datetime


class RefundIn(BaseModel):
    amount_minor: int = Field(gt=0)
    # True: ask the gateway to send the money back. False: record a refund made by hand.
    through_gateway: bool = True
    reason: str = Field(min_length=3, max_length=300)


class InvoiceCreateIn(BaseModel):
    """A one-off invoice (setup, training, an Enterprise contract)."""

    currency: Currency
    description: str = Field(min_length=1, max_length=200)
    amount_minor: int = Field(gt=0, le=10**15)


class VoidIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


class SettingsOut(BaseModel):
    values: dict[str, Any]
    descriptions: dict[str, str]
    configured_providers: list[str]


class SettingsIn(BaseModel):
    values: dict[str, Any]


class CostIn(BaseModel):
    month: date
    category: Literal["hosting", "storage", "ai", "live", "sms", "email", "other"]
    amount_minor: int = Field(gt=0, le=10**15)
    currency: Currency
    note: str = Field(default="", max_length=300)


class CostOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    month: date
    category: str
    amount_minor: int
    currency: str
    note: str


class ReportOut(BaseModel):
    start: datetime
    end: datetime
    mrr: dict[str, int]
    arr: dict[str, int]
    revenue_by_month: list[dict[str, Any]]
    revenue_by_year: list[dict[str, Any]]
    revenue_by_tenant: list[dict[str, Any]]
    costs_by_month: list[dict[str, Any]]
    subscriptions_by_status: dict[str, int]
    subscriptions_by_plan: list[dict[str, Any]]
    trial_conversion: dict[str, Any]
    renewal: dict[str, Any]
    churn: dict[str, Any]
    leads: dict[str, Any]
    usage_by_tenant: list[dict[str, Any]]
    open_debt: dict[str, int]


class ServiceStatus(BaseModel):
    name: str
    ok: bool
    detail: str


class PlatformStatusOut(BaseModel):
    services: list[ServiceStatus]
    billing_mode: str
    failed_jobs_24h: int
    client_errors_note: str


# --- Public site --------------------------------------------------------------------------


class PublicPlanOut(BaseModel):
    code: str
    name: str
    name_fa: str
    description: str
    description_fa: str
    price_minor: int
    currency: str
    interval: str
    trial_days: int
    limits: dict[str, int | None]
    features: list[str]
    contact_sales: bool


class LeadIn(BaseModel):
    kind: Literal["demo", "signup"]
    organization_name: str = Field(min_length=2, max_length=200)
    contact_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=32, pattern=r"^[0-9+()\- ]{6,32}$")
    role: str | None = Field(default=None, max_length=80)
    student_count: int | None = Field(default=None, ge=1, le=1_000_000)
    city: str | None = Field(default=None, max_length=80)
    message: str = Field(default="", max_length=2000)
    plan_code: Code | None = None
    desired_slug: str | None = Field(default=None, pattern=r"^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])$")
    # A field people never see. Bots fill it; a filled one is accepted and dropped.
    website: str | None = Field(default=None, max_length=200)
    consent: bool = Field(description="The sender agreed to be contacted about this request")


class LeadAccepted(BaseModel):
    received: bool = True


class LeadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    status: str
    organization_name: str
    contact_name: str
    email: str
    phone: str | None
    role: str | None
    student_count: int | None
    city: str | None
    message: str
    plan_code: str | None
    desired_slug: str | None
    provisioned_tenant: uuid.UUID | None
    handled_at: datetime | None
    admin_note: str
    created_at: datetime


class LeadPage(BaseModel):
    items: list[LeadOut]
    total: int
    limit: int
    offset: int


class LeadUpdate(BaseModel):
    status: Literal["new", "contacted", "rejected"]
    admin_note: str = Field(default="", max_length=1000)


class LeadApproveIn(BaseModel):
    tenant_name: str = Field(min_length=2, max_length=200)
    tenant_slug: str = Field(pattern=r"^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])$")
    plan_code: Code
    # Needed when the contact has no account yet; they change it at first sign-in.
    owner_initial_password: str | None = Field(default=None, min_length=12, max_length=128)
    admin_note: str = Field(default="", max_length=1000)


class LeadApproved(BaseModel):
    lead: LeadOut
    tenant_id: uuid.UUID
    owner_user_id: uuid.UUID
    owner_created: bool


class FeedbackIn(BaseModel):
    category: Literal["idea", "problem", "praise", "other"]
    rating: int | None = Field(default=None, ge=1, le=5)
    message: str = Field(min_length=3, max_length=2000)
    page: str | None = Field(default=None, max_length=200, pattern=r"^/[^\s]*$")
    email: EmailStr | None = None
    website: str | None = Field(default=None, max_length=200)


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    source: str
    category: str
    rating: int | None
    message: str
    page: str | None
    email: str | None
    resolved: bool
    created_at: datetime


class FeedbackPage(BaseModel):
    items: list[FeedbackOut]
    total: int
    limit: int
    offset: int


class FeedbackUpdate(BaseModel):
    resolved: bool
