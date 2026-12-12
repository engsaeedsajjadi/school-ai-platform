"""Billing routes (ADR-0024).

- `/tenants/{tenant_id}/billing/...`: the tenant's own plan, usage, invoices and payments.
  Reading needs tenant.billing.read (owner, admins, auditor); changing needs
  tenant.billing.manage (the owner) behind MFA when the policy is on.
- `/platform/billing/...` and `/platform/tenants/{id}/status`: the super admin. Every route
  checks its platform permission first and only then opens the billing platform scope.
- `/public/...`: the pricing page, demo and sign-up requests, and feedback; rate limited.
- `/billing/stripe/webhook` and `/billing/zarinpal/callback`: the gateways. A webhook is
  trusted only after its signature checks out; a Zarinpal return only after the server asks
  Zarinpal itself whether the payment went through.
"""

import hashlib
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import RedirectResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.exceptions import RedisError
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from school_api.core.authz import Permission
from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError, error_responses, not_found
from school_api.core.redis import get_redis
from school_api.core.security import decode_access_token
from school_api.db.context import set_billing_platform, set_tenant
from school_api.db.session import get_db, get_sessionmaker
from school_api.modules.audit import service as audit
from school_api.modules.billing import entitlements, reports, service
from school_api.modules.billing import providers as gateways
from school_api.modules.billing import settings as billing_settings
from school_api.modules.billing.limits import COUNTED_KEYS, LIMIT_KEYS
from school_api.modules.billing.models import (
    CostEntry,
    FeedbackEntry,
    Invoice,
    LeadRequest,
    Payment,
    Plan,
    PlatformSetting,
    Subscription,
)
from school_api.modules.billing.schemas import (
    BillingOverview,
    CancelIn,
    CheckoutIn,
    CheckoutOut,
    CostIn,
    CostOut,
    FeedbackIn,
    FeedbackOut,
    FeedbackPage,
    FeedbackUpdate,
    InvoiceCreateIn,
    InvoiceOut,
    InvoicePage,
    LeadAccepted,
    LeadApproved,
    LeadApproveIn,
    LeadIn,
    LeadOut,
    LeadPage,
    LeadUpdate,
    ManualPaymentIn,
    PaymentOut,
    PaymentPage,
    PaymentStatusOut,
    PlanChangeOut,
    PlanIn,
    PlanOut,
    PlanUpdate,
    PlatformStatusOut,
    PlatformSubscribeIn,
    PublicPlanOut,
    RefundIn,
    ReportOut,
    ServiceStatus,
    SettingsIn,
    SettingsOut,
    SubscribeIn,
    SubscriptionOut,
    TenantBillingDetail,
    TenantBillingPage,
    TenantBillingRow,
    TenantStatusIn,
    UsageLine,
    VoidIn,
)
from school_api.modules.identity.deps import Principal, require_platform_permission
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission

logger = logging.getLogger("school_api.billing")

tenant_router = APIRouter(
    prefix="/tenants/{tenant_id}/billing",
    tags=["billing"],
    responses=error_responses(401, 402, 403, 404, 409),
)
platform_router = APIRouter(
    prefix="/platform/billing", tags=["platform"], responses=error_responses(401, 403, 404, 409)
)
platform_tenants_router = APIRouter(
    prefix="/platform/tenants", tags=["platform"], responses=error_responses(401, 403, 404)
)
public_router = APIRouter(prefix="/public", tags=["public"], responses=error_responses(429, 503))
gateway_router = APIRouter(prefix="/billing", tags=["billing"])

DB = Depends(get_db, scope="function")
T_READ = require_tenant_permission(Permission.TENANT_BILLING_READ)
T_MANAGE = require_tenant_permission(Permission.TENANT_BILLING_MANAGE)


def _platform(permission: Permission):  # type: ignore[no-untyped-def]
    """The platform permission first; the billing scope only after it passed."""

    def _dep(
        principal: Principal = Depends(require_platform_permission(permission)),
        db: Session = DB,
    ) -> Principal:
        set_billing_platform(db)
        return principal

    return _dep


P_READ = _platform(Permission.PLATFORM_BILLING_READ)
P_MANAGE = _platform(Permission.PLATFORM_BILLING_MANAGE)


def _saas(settings: Settings) -> None:
    if settings.billing_mode != "saas":
        raise AppError(409, "billing_off", "This server does not sell subscriptions")


def _usage(db: Session, tenant_id: uuid.UUID, plan: Plan | None) -> list[UsageLine]:
    out: list[UsageLine] = []
    for key, label in LIMIT_KEYS.items():
        limit = None if plan is None else plan.limits.get(key)
        used = entitlements.count(db, tenant_id, key) if key in COUNTED_KEYS else None
        out.append(UsageLine(key=key, label=label, used=used, limit=limit))
    return out


def _tenant_counts(db: Session, tenant_id: uuid.UUID, plan: Plan | None) -> list[UsageLine]:
    """Counts of one tenant for the super admin: the tenant's context is set for the
    aggregate queries and cleared again; no row content is read."""
    set_tenant(db, tenant_id)
    try:
        return _usage(db, tenant_id, plan)
    finally:
        db.execute(text("SELECT set_config('app.tenant_id', '', true)"))


def _sub_out(sub: Subscription | None) -> SubscriptionOut | None:
    return None if sub is None else SubscriptionOut.model_validate(sub)


def _inv_out(inv: Invoice | None) -> InvoiceOut | None:
    return None if inv is None else InvoiceOut.model_validate(inv)


def _invoice(db: Session, invoice_id: uuid.UUID, tenant_id: uuid.UUID | None = None) -> Invoice:
    inv = db.get(Invoice, invoice_id, with_for_update=True)
    if inv is None or (tenant_id is not None and inv.tenant_id != tenant_id):
        raise not_found("invoice")
    return inv


def _audit(
    db: Session,
    action: str,
    principal_id: uuid.UUID | None,
    tenant_id: uuid.UUID | None,
    target_type: str,
    target_id: uuid.UUID | None,
    **details: Any,
) -> None:
    audit.record(
        db,
        action,
        "success",
        actor_user_id=principal_id,
        tenant_id=tenant_id,
        target_type=target_type,
        target_id=target_id,
        details=details or None,
    )


def _plan_change_out(change: service.PlanChange) -> PlanChangeOut:
    return PlanChangeOut(
        subscription=SubscriptionOut.model_validate(change.subscription),
        effective=change.effective,
        invoice=_inv_out(change.invoice),
    )


# --- Tenant -----------------------------------------------------------------------------------


@tenant_router.get("", response_model=BillingOverview)
def overview(
    access: TenantAccess = Depends(T_READ),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> BillingOverview:
    tid = access.tenant.id
    eff = entitlements.effective(db, tid)
    sub = eff.subscription
    pending = db.get(Plan, sub.pending_plan_id) if sub and sub.pending_plan_id else None
    enabled = billing_settings.get(db, "enabled_providers")
    invoices = db.scalars(
        select(Invoice)
        .where(Invoice.tenant_id == tid, Invoice.status == "open")
        .order_by(Invoice.due_at)
    ).all()
    return BillingOverview(
        mode=settings.billing_mode,
        plan=PlanOut.model_validate(eff.plan) if eff.plan else None,
        pending_plan=PlanOut.model_validate(pending) if pending else None,
        subscription=_sub_out(sub),
        writable=eff.writable,
        usage=_usage(db, tid, eff.plan if settings.billing_mode == "saas" else None),
        open_invoices=[InvoiceOut.model_validate(i) for i in invoices],
        providers=[p for p in enabled if p != "manual" and gateways.configured(settings, p)],
        bank_transfer="manual" in enabled,
        seller_name=billing_settings.get(db, "seller_name"),
        support_email=billing_settings.get(db, "support_email"),
    )


@tenant_router.post("/subscription", response_model=PlanChangeOut, status_code=201)
def subscribe(
    body: SubscribeIn,
    access: TenantAccess = Depends(T_MANAGE),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> PlanChangeOut:
    _saas(settings)
    plan = service.plan_by_code(db, body.plan_code)
    sub, inv = service.subscribe(db, access.tenant.id, plan, by_platform=False)
    _audit(
        db,
        "billing.subscribed",
        access.principal.user.id,
        access.tenant.id,
        "subscription",
        sub.id,
        plan=plan.code,
        status=sub.status,
    )
    return PlanChangeOut(
        subscription=SubscriptionOut.model_validate(sub), effective="now", invoice=_inv_out(inv)
    )


@tenant_router.post("/subscription/change", response_model=PlanChangeOut)
def change_plan(
    body: SubscribeIn,
    access: TenantAccess = Depends(T_MANAGE),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> PlanChangeOut:
    _saas(settings)
    sub = service.get_subscription(db, access.tenant.id)
    if sub is None:
        raise not_found("subscription")
    old = sub.plan_id
    change = service.change_plan(
        db, sub, service.plan_by_code(db, body.plan_code), by_platform=False
    )
    _audit(
        db,
        "billing.plan_changed",
        access.principal.user.id,
        access.tenant.id,
        "subscription",
        sub.id,
        from_plan_id=str(old),
        to_plan=body.plan_code,
        effective=change.effective,
    )
    return _plan_change_out(change)


@tenant_router.post("/subscription/cancel", response_model=SubscriptionOut)
def cancel(
    access: TenantAccess = Depends(T_MANAGE),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> SubscriptionOut:
    _saas(settings)
    sub = service.get_subscription(db, access.tenant.id)
    if sub is None:
        raise not_found("subscription")
    service.cancel(db, sub, now=False)
    _audit(
        db,
        "billing.cancel_requested",
        access.principal.user.id,
        access.tenant.id,
        "subscription",
        sub.id,
    )
    return SubscriptionOut.model_validate(sub)


@tenant_router.post("/subscription/resume", response_model=SubscriptionOut)
def resume(
    access: TenantAccess = Depends(T_MANAGE),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> SubscriptionOut:
    _saas(settings)
    sub = service.get_subscription(db, access.tenant.id)
    if sub is None:
        raise not_found("subscription")
    service.resume(db, sub)
    _audit(
        db,
        "billing.cancel_withdrawn",
        access.principal.user.id,
        access.tenant.id,
        "subscription",
        sub.id,
    )
    return SubscriptionOut.model_validate(sub)


@tenant_router.get("/invoices", response_model=InvoicePage)
def list_invoices(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    access: TenantAccess = Depends(T_READ),
    db: Session = DB,
) -> InvoicePage:
    q = select(Invoice).where(Invoice.tenant_id == access.tenant.id)
    total = int(db.scalar(select(func.count()).select_from(q.subquery())) or 0)
    rows = db.scalars(q.order_by(Invoice.created_at.desc()).limit(limit).offset(offset)).all()
    return InvoicePage(
        items=[InvoiceOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset
    )


@tenant_router.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def get_invoice(
    invoice_id: uuid.UUID, access: TenantAccess = Depends(T_READ), db: Session = DB
) -> InvoiceOut:
    inv = db.get(Invoice, invoice_id)
    if inv is None or inv.tenant_id != access.tenant.id:
        raise not_found("invoice")
    return InvoiceOut.model_validate(inv)


@tenant_router.get("/payments", response_model=PaymentPage)
def list_payments(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    access: TenantAccess = Depends(T_READ),
    db: Session = DB,
) -> PaymentPage:
    q = select(Payment).where(Payment.tenant_id == access.tenant.id)
    total = int(db.scalar(select(func.count()).select_from(q.subquery())) or 0)
    rows = db.scalars(q.order_by(Payment.created_at.desc()).limit(limit).offset(offset)).all()
    return PaymentPage(
        items=[PaymentOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset
    )


@tenant_router.get("/payments/{payment_id}", response_model=PaymentStatusOut)
def payment_status(
    payment_id: uuid.UUID, access: TenantAccess = Depends(T_READ), db: Session = DB
) -> PaymentStatusOut:
    p = db.get(Payment, payment_id)
    if p is None or p.tenant_id != access.tenant.id:
        raise not_found("payment")
    inv = db.get(Invoice, p.invoice_id)
    assert inv is not None  # noqa: S101 - FK
    return PaymentStatusOut(
        payment=PaymentOut.model_validate(p), invoice=InvoiceOut.model_validate(inv)
    )


@tenant_router.post(
    "/invoices/{invoice_id}/checkout",
    response_model=CheckoutOut,
    responses=error_responses(422, 502, 503),
)
def checkout(
    invoice_id: uuid.UUID,
    body: CheckoutIn,
    access: TenantAccess = Depends(T_MANAGE),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> CheckoutOut:
    _saas(settings)
    inv = _invoice(db, invoice_id, access.tenant.id)
    payment = service.start_checkout(
        db, settings, inv, body.provider, access.principal.user.id, access.tenant.id
    )
    _audit(
        db,
        "billing.checkout_started",
        access.principal.user.id,
        access.tenant.id,
        "payment",
        payment.id,
        invoice=inv.number,
        provider=payment.provider,
        amount_minor=payment.amount_minor,
    )
    assert payment.redirect_url  # noqa: S101 - set by every online gateway
    return CheckoutOut(payment_id=payment.id, redirect_url=payment.redirect_url)


# --- Platform: plans and settings ------------------------------------------------------------


@platform_router.get("/plans", response_model=list[PlanOut])
def all_plans(_: Principal = Depends(P_READ), db: Session = DB) -> list[PlanOut]:
    rows = db.scalars(select(Plan).order_by(Plan.sort_order, Plan.code)).all()
    return [PlanOut.model_validate(p) for p in rows]


@platform_router.post("/plans", response_model=PlanOut, status_code=201)
def create_plan(
    body: PlanIn, principal: Principal = Depends(P_MANAGE), db: Session = DB
) -> PlanOut:
    if db.scalar(select(Plan.id).where(Plan.code == body.code)) is not None:
        raise AppError(409, "conflict", "A plan with this code exists", {"field": "code"})
    plan = Plan(id=uuid.uuid4(), **body.model_dump())
    db.add(plan)
    db.flush()
    _audit(
        db,
        "billing.plan_created",
        principal.user.id,
        None,
        "plan",
        plan.id,
        **body.model_dump(include={"code", "price_minor", "currency", "interval"}),
    )
    return PlanOut.model_validate(plan)


@platform_router.patch("/plans/{plan_id}", response_model=PlanOut)
def update_plan(
    plan_id: uuid.UUID, body: PlanUpdate, principal: Principal = Depends(P_MANAGE), db: Session = DB
) -> PlanOut:
    plan = db.get(Plan, plan_id, with_for_update=True)
    if plan is None:
        raise not_found("plan")
    changes = body.model_dump(exclude_unset=True)
    if ("currency" in changes and changes["currency"] != plan.currency) and db.scalar(
        select(func.count()).where(
            Subscription.plan_id == plan.id, Subscription.status != "canceled"
        )
    ):
        raise AppError(
            409, "conflict", "A plan with subscribers keeps its currency; make a new plan"
        )
    before = {k: getattr(plan, k) for k in changes}
    for k, v in changes.items():
        setattr(plan, k, v)
    db.flush()
    _audit(
        db,
        "billing.plan_updated",
        principal.user.id,
        None,
        "plan",
        plan.id,
        changed=sorted(changes),
        price_before=before.get("price_minor"),
        price_after=changes.get("price_minor"),
    )
    return PlanOut.model_validate(plan)


@platform_router.get("/settings", response_model=SettingsOut)
def get_billing_settings(
    _: Principal = Depends(P_READ), db: Session = DB, settings: Settings = Depends(get_settings)
) -> SettingsOut:
    return SettingsOut(
        values=billing_settings.all_values(db),
        descriptions={k: s.description for k, s in billing_settings.SPECS.items()},
        configured_providers=[
            p for p in ("manual", "stripe", "zarinpal") if gateways.configured(settings, p)
        ],
    )


@platform_router.put("/settings", response_model=SettingsOut)
def put_billing_settings(
    body: SettingsIn,
    principal: Principal = Depends(P_MANAGE),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> SettingsOut:
    errors: list[dict[str, Any]] = []
    clean: dict[str, Any] = {}
    for key, value in body.values.items():
        spec = billing_settings.SPECS.get(key)
        if spec is None:
            errors.append({"loc": ["body", "values", key], "msg": "unknown setting"})
            continue
        try:
            clean[key] = spec.check(value)
        except ValueError as e:
            errors.append({"loc": ["body", "values", key], "msg": str(e)})
    code = clean.get("default_plan_code")
    if code is not None and db.scalar(select(Plan.id).where(Plan.code == code)) is None:
        errors.append({"loc": ["body", "values", "default_plan_code"], "msg": "no such plan"})
    if errors:
        raise AppError(422, "validation_error", "Some settings are not valid", errors)
    for key, value in clean.items():
        row = db.get(PlatformSetting, key)
        if row is None:
            db.add(PlatformSetting(key=key, value=value, updated_by_user_id=principal.user.id))
        else:
            row.value, row.updated_by_user_id = value, principal.user.id
    db.flush()
    _audit(
        db,
        "billing.settings_changed",
        principal.user.id,
        None,
        "platform_settings",
        None,
        keys=sorted(clean),
    )
    return get_billing_settings(principal, db, settings)


# --- Platform: tenants and subscriptions ----------------------------------------------------


def _rows(
    db: Session, tenant_ids: list[uuid.UUID] | None, limit: int, offset: int
) -> tuple[list[TenantBillingRow], int]:
    from school_api.modules.tenancy.models import Tenant

    base = select(Tenant)
    if tenant_ids is not None:
        base = base.where(Tenant.id.in_(tenant_ids))
    total = int(db.scalar(select(func.count()).select_from(base.subquery())) or 0)
    tenants = db.scalars(base.order_by(Tenant.created_at.desc()).limit(limit).offset(offset)).all()
    ids = [t.id for t in tenants]
    subs = {
        s.tenant_id: s
        for s in db.scalars(select(Subscription).where(Subscription.tenant_id.in_(ids)))
    }
    plans = {p.id: p for p in db.scalars(select(Plan))}
    due: dict[uuid.UUID, tuple[int, str | None]] = {}
    for tid, cur, amount in db.execute(
        select(
            Invoice.tenant_id,
            Invoice.currency,
            func.sum(Invoice.total_minor - Invoice.amount_paid_minor),
        )
        .where(Invoice.tenant_id.in_(ids), Invoice.status == "open")
        .group_by(Invoice.tenant_id, Invoice.currency)
    ).all():
        due[tid] = (int(amount), str(cur))
    out = []
    for t in tenants:
        s = subs.get(t.id)
        plan = plans.get(s.plan_id) if s else None
        owed, owed_cur = due.get(t.id, (0, plan.currency if plan else None))
        out.append(
            TenantBillingRow(
                tenant_id=t.id,
                tenant_name=t.name,
                tenant_slug=t.slug,
                tenant_status=t.status,
                plan_code=plan.code if plan else None,
                subscription_status=s.status if s else None,
                current_period_end=s.current_period_end if s else None,
                open_due_minor=owed,
                currency=owed_cur,
                created_at=t.created_at,
            )
        )
    return out, total


@platform_router.get("/tenants", response_model=TenantBillingPage)
def tenant_rows(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(P_READ),
    db: Session = DB,
) -> TenantBillingPage:
    items, total = _rows(db, None, limit, offset)
    return TenantBillingPage(items=items, total=total, limit=limit, offset=offset)


@platform_router.get("/tenants/{tenant_id}", response_model=TenantBillingDetail)
def tenant_detail(
    tenant_id: uuid.UUID, _: Principal = Depends(P_READ), db: Session = DB
) -> TenantBillingDetail:
    rows, _total = _rows(db, [tenant_id], 1, 0)
    if not rows:
        raise not_found("tenant")
    sub = service.get_subscription(db, tenant_id)
    plan = db.get(Plan, sub.plan_id) if sub else None
    invoices = db.scalars(
        select(Invoice)
        .where(Invoice.tenant_id == tenant_id)
        .order_by(Invoice.created_at.desc())
        .limit(50)
    ).all()
    payments = db.scalars(
        select(Payment)
        .where(Payment.tenant_id == tenant_id)
        .order_by(Payment.created_at.desc())
        .limit(50)
    ).all()
    return TenantBillingDetail(
        row=rows[0],
        subscription=_sub_out(sub),
        plan=PlanOut.model_validate(plan) if plan else None,
        usage=_tenant_counts(db, tenant_id, plan),
        invoices=[InvoiceOut.model_validate(i) for i in invoices],
        payments=[PaymentOut.model_validate(p) for p in payments],
    )


def _tenant_exists(db: Session, tenant_id: uuid.UUID) -> None:
    from school_api.modules.tenancy.models import Tenant

    if db.get(Tenant, tenant_id) is None:
        raise not_found("tenant")


@platform_router.post(
    "/tenants/{tenant_id}/subscription", response_model=PlanChangeOut, status_code=201
)
def platform_subscribe(
    tenant_id: uuid.UUID,
    body: PlatformSubscribeIn,
    principal: Principal = Depends(P_MANAGE),
    db: Session = DB,
) -> PlanChangeOut:
    _tenant_exists(db, tenant_id)
    plan = service.plan_by_code(db, body.plan_code)
    sub, inv = service.subscribe(
        db, tenant_id, plan, by_platform=True, allow_trial=body.allow_trial
    )
    _audit(
        db,
        "billing.subscribed",
        principal.user.id,
        tenant_id,
        "subscription",
        sub.id,
        plan=plan.code,
        by_platform=True,
    )
    return PlanChangeOut(
        subscription=SubscriptionOut.model_validate(sub), effective="now", invoice=_inv_out(inv)
    )


@platform_router.post("/tenants/{tenant_id}/subscription/change", response_model=PlanChangeOut)
def platform_change(
    tenant_id: uuid.UUID,
    body: SubscribeIn,
    principal: Principal = Depends(P_MANAGE),
    db: Session = DB,
) -> PlanChangeOut:
    sub = service.get_subscription(db, tenant_id)
    if sub is None:
        raise not_found("subscription")
    new = service.plan_by_code(db, body.plan_code)
    set_tenant(db, tenant_id)  # the usage check counts the tenant's rows (aggregates only)
    change = service.change_plan(db, sub, new, by_platform=True)
    _audit(
        db,
        "billing.plan_changed",
        principal.user.id,
        tenant_id,
        "subscription",
        sub.id,
        to_plan=new.code,
        effective=change.effective,
        by_platform=True,
    )
    return _plan_change_out(change)


@platform_router.post("/tenants/{tenant_id}/subscription/cancel", response_model=SubscriptionOut)
def platform_cancel(
    tenant_id: uuid.UUID,
    body: CancelIn,
    principal: Principal = Depends(P_MANAGE),
    db: Session = DB,
) -> SubscriptionOut:
    sub = service.get_subscription(db, tenant_id)
    if sub is None:
        raise not_found("subscription")
    service.cancel(db, sub, now=not body.at_period_end)
    _audit(
        db,
        "billing.canceled",
        principal.user.id,
        tenant_id,
        "subscription",
        sub.id,
        now=not body.at_period_end,
        by_platform=True,
    )
    return SubscriptionOut.model_validate(sub)


@platform_router.post("/tenants/{tenant_id}/invoices", response_model=InvoiceOut, status_code=201)
def platform_invoice(
    tenant_id: uuid.UUID,
    body: InvoiceCreateIn,
    principal: Principal = Depends(P_MANAGE),
    db: Session = DB,
) -> InvoiceOut:
    _tenant_exists(db, tenant_id)
    inv = service.create_invoice(
        db,
        tenant_id,
        kind="manual",
        currency=body.currency,
        lines=[{"description": body.description, "amount_minor": body.amount_minor}],
        subscription=service.get_subscription(db, tenant_id),
    )
    _audit(
        db,
        "billing.invoice_created",
        principal.user.id,
        tenant_id,
        "invoice",
        inv.id,
        number=inv.number,
        total_minor=inv.total_minor,
    )
    return InvoiceOut.model_validate(inv)


@platform_router.post("/invoices/{invoice_id}/void", response_model=InvoiceOut)
def void_invoice(
    invoice_id: uuid.UUID, body: VoidIn, principal: Principal = Depends(P_MANAGE), db: Session = DB
) -> InvoiceOut:
    inv = _invoice(db, invoice_id)
    if inv.status != "open" or inv.amount_paid_minor > 0:
        raise AppError(409, "invoice_not_open", "Only an open, unpaid invoice can be voided")
    inv.status, inv.voided_at = "void", datetime.now(UTC)
    for p in db.scalars(
        select(Payment).where(Payment.invoice_id == inv.id, Payment.status == "pending")
    ):
        p.status, p.failure_code = "canceled", "invoice_void"
    sub = service.get_subscription(db, inv.tenant_id)
    if sub is not None:
        service.advance(db, sub)  # past due may end now
    _audit(
        db,
        "billing.invoice_voided",
        principal.user.id,
        inv.tenant_id,
        "invoice",
        inv.id,
        number=inv.number,
        reason=body.reason,
    )
    return InvoiceOut.model_validate(inv)


@platform_router.post("/invoices/{invoice_id}/payments", response_model=PaymentOut, status_code=201)
def manual_payment(
    invoice_id: uuid.UUID,
    body: ManualPaymentIn,
    principal: Principal = Depends(P_MANAGE),
    db: Session = DB,
) -> PaymentOut:
    inv = _invoice(db, invoice_id)
    if body.paid_at > datetime.now(UTC) + timedelta(minutes=5):
        raise AppError(422, "validation_error", "The payment date is in the future")
    p = service.record_manual_payment(
        db,
        inv,
        reference=body.reference,
        amount_minor=body.amount_minor,
        paid_at=body.paid_at,
        user_id=principal.user.id,
    )
    _audit(
        db,
        "billing.payment_recorded",
        principal.user.id,
        inv.tenant_id,
        "payment",
        p.id,
        invoice=inv.number,
        amount_minor=p.amount_minor,
        provider="manual",
    )
    return PaymentOut.model_validate(p)


@platform_router.get("/payments", response_model=PaymentPage)
def all_payments(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status: str | None = Query(default=None, pattern="^(pending|succeeded|failed|canceled)$"),
    _: Principal = Depends(P_READ),
    db: Session = DB,
) -> PaymentPage:
    q = select(Payment)
    if status:
        q = q.where(Payment.status == status)
    total = int(db.scalar(select(func.count()).select_from(q.subquery())) or 0)
    rows = db.scalars(q.order_by(Payment.created_at.desc()).limit(limit).offset(offset)).all()
    return PaymentPage(
        items=[PaymentOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset
    )


@platform_router.post(
    "/payments/{payment_id}/refund",
    response_model=PaymentOut,
    responses=error_responses(422, 502, 503),
)
def refund(
    payment_id: uuid.UUID,
    body: RefundIn,
    principal: Principal = Depends(P_MANAGE),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> PaymentOut:
    p = db.get(Payment, payment_id, with_for_update=True)
    if p is None:
        raise not_found("payment")
    refund_id = service.refund(
        db, settings, p, body.amount_minor, through_gateway=body.through_gateway
    )
    _audit(
        db,
        "billing.refunded",
        principal.user.id,
        p.tenant_id,
        "payment",
        p.id,
        amount_minor=body.amount_minor,
        through_gateway=body.through_gateway,
        gateway_refund_id=refund_id,
        reason=body.reason,
    )
    return PaymentOut.model_validate(p)


@platform_router.post("/sweep", response_model=dict[str, int])
def run_sweep(principal: Principal = Depends(P_MANAGE), db: Session = DB) -> dict[str, int]:
    """Move every subscription forward now (the worker does it on its own schedule)."""
    counts: dict[str, int] = {}
    for sub in db.scalars(
        select(Subscription).where(Subscription.status != "canceled").with_for_update()
    ).all():
        for what in service.advance(db, sub):
            counts[what] = counts.get(what, 0) + 1
            _audit(db, f"billing.{what}", principal.user.id, sub.tenant_id, "subscription", sub.id)
    return counts


# --- Platform: reports, costs, status --------------------------------------------------------


@platform_router.get("/reports", response_model=ReportOut)
def report(
    start: datetime | None = None,
    end: datetime | None = None,
    _: Principal = Depends(P_READ),
    db: Session = DB,
) -> ReportOut:
    now = datetime.now(UTC)
    end = end or now
    start = start or datetime(end.year - 1, end.month, 1, tzinfo=UTC)
    if start.tzinfo is None or end.tzinfo is None:
        raise AppError(422, "validation_error", "Give start and end with a time zone")
    if not start < end or end - start > timedelta(days=3 * 366):
        raise AppError(422, "validation_error", "The range must be positive and at most 3 years")
    r = reports.build(db, start, end)
    return ReportOut(**r.__dict__)


@platform_router.get("/costs", response_model=list[CostOut])
def list_costs(_: Principal = Depends(P_READ), db: Session = DB) -> list[CostOut]:
    rows = db.scalars(select(CostEntry).order_by(CostEntry.month.desc()).limit(500)).all()
    return [CostOut.model_validate(r) for r in rows]


@platform_router.post("/costs", response_model=CostOut, status_code=201)
def add_cost(body: CostIn, principal: Principal = Depends(P_MANAGE), db: Session = DB) -> CostOut:
    row = CostEntry(
        id=uuid.uuid4(),
        month=body.month.replace(day=1),
        category=body.category,
        amount_minor=body.amount_minor,
        currency=body.currency,
        note=body.note,
        created_by_user_id=principal.user.id,
    )
    db.add(row)
    db.flush()
    _audit(
        db,
        "billing.cost_recorded",
        principal.user.id,
        None,
        "cost_entry",
        row.id,
        month=row.month.isoformat(),
        amount_minor=row.amount_minor,
    )
    return CostOut.model_validate(row)


@platform_router.delete("/costs/{cost_id}", status_code=204)
def delete_cost(
    cost_id: uuid.UUID, principal: Principal = Depends(P_MANAGE), db: Session = DB
) -> None:
    row = db.get(CostEntry, cost_id)
    if row is None:
        raise not_found("cost entry")
    db.delete(row)
    _audit(db, "billing.cost_deleted", principal.user.id, None, "cost_entry", cost_id)


@platform_router.get("/status", response_model=PlatformStatusOut)
def platform_status(
    _: Principal = Depends(P_READ), db: Session = DB, settings: Settings = Depends(get_settings)
) -> PlatformStatusOut:
    from school_api.modules.live.provider import provider_for

    services: list[ServiceStatus] = []
    try:
        db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        services.append(ServiceStatus(name="database", ok=True, detail="migrated"))
    except Exception:
        db.rollback()
        set_billing_platform(db)
        services.append(ServiceStatus(name="database", ok=False, detail="not reachable"))
    try:
        get_redis().ping()
        services.append(ServiceStatus(name="redis", ok=True, detail="reachable"))
    except Exception:
        services.append(ServiceStatus(name="redis", ok=False, detail="not reachable"))
    live = provider_for(settings)
    if live is None:
        services.append(ServiceStatus(name="live", ok=False, detail="not configured"))
    else:
        services.append(ServiceStatus(name="live", ok=live.health(), detail="LiveKit"))
    slots = [s for s in ("primary", "fallback", "embedding") if getattr(settings, f"ai_{s}_kind")]
    services.append(
        ServiceStatus(name="ai", ok=bool(slots), detail=", ".join(slots) or "not configured")
    )
    for name in ("stripe", "zarinpal"):
        ok = gateways.configured(settings, name)
        services.append(
            ServiceStatus(
                name=f"payments.{name}", ok=ok, detail="configured" if ok else "not configured"
            )
        )
    services.append(
        ServiceStatus(
            name="email",
            ok=settings.smtp_host is not None,
            detail="configured" if settings.smtp_host else "not configured",
        )
    )
    failed = _failed_jobs(db)
    return PlatformStatusOut(
        services=services,
        billing_mode=settings.billing_mode,
        failed_jobs_24h=failed,
        client_errors_note="Client error reports go to the API log as client_error events",
    )


def _failed_jobs(db: Session) -> int:
    """Failed background jobs of the last day, over all tenants. The jobs table is under
    tenant row-level security, so the count runs with the worker's scope for this one
    aggregate and the scope is cleared at once."""
    from school_api.modules.jobs.models import BackgroundJob

    db.execute(text("SELECT set_config('app.worker', 'on', true)"))
    try:
        return int(
            db.scalar(
                select(func.count()).where(
                    BackgroundJob.status == "failed",
                    BackgroundJob.finished_at >= datetime.now(UTC) - timedelta(days=1),
                )
            )
            or 0
        )
    finally:
        db.execute(text("SELECT set_config('app.worker', '', true)"))


@platform_tenants_router.post("/{tenant_id}/status", response_model=TenantBillingRow)
def set_tenant_status(
    tenant_id: uuid.UUID,
    body: TenantStatusIn,
    principal: Principal = Depends(require_platform_permission(Permission.PLATFORM_TENANTS_MANAGE)),
    db: Session = DB,
) -> TenantBillingRow:
    """Suspend (nobody of the tenant can use it) or reactivate a tenant."""
    from school_api.modules.tenancy.models import Tenant

    t = db.get(Tenant, tenant_id, with_for_update=True)
    if t is None:
        raise not_found("tenant")
    before = t.status
    t.status = body.status
    db.flush()
    _audit(
        db,
        "tenant.status_changed",
        principal.user.id,
        tenant_id,
        "tenant",
        tenant_id,
        before=before,
        after=body.status,
        reason=body.reason,
    )
    set_billing_platform(db)
    rows, _total = _rows(db, [tenant_id], 1, 0)
    return rows[0]


# --- Platform: leads and feedback ------------------------------------------------------------


@platform_router.get("/leads", response_model=LeadPage)
def list_leads(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status: str | None = Query(default=None, pattern="^(new|contacted|approved|rejected)$"),
    _: Principal = Depends(P_READ),
    db: Session = DB,
) -> LeadPage:
    q = select(LeadRequest)
    if status:
        q = q.where(LeadRequest.status == status)
    total = int(db.scalar(select(func.count()).select_from(q.subquery())) or 0)
    rows = db.scalars(q.order_by(LeadRequest.created_at.desc()).limit(limit).offset(offset)).all()
    return LeadPage(
        items=[LeadOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset
    )


@platform_router.patch("/leads/{lead_id}", response_model=LeadOut)
def update_lead(
    lead_id: uuid.UUID, body: LeadUpdate, principal: Principal = Depends(P_MANAGE), db: Session = DB
) -> LeadOut:
    lead = db.get(LeadRequest, lead_id, with_for_update=True)
    if lead is None:
        raise not_found("lead")
    if lead.status == "approved":
        raise AppError(409, "conflict", "An approved request is closed")
    lead.status, lead.admin_note = body.status, body.admin_note
    lead.handled_by_user_id, lead.handled_at = principal.user.id, datetime.now(UTC)
    _audit(db, "lead.updated", principal.user.id, None, "lead", lead.id, status=body.status)
    return LeadOut.model_validate(lead)


@platform_router.post("/leads/{lead_id}/approve", response_model=LeadApproved, status_code=201)
def approve_lead(
    lead_id: uuid.UUID,
    body: LeadApproveIn,
    principal: Principal = Depends(_platform(Permission.PLATFORM_TENANTS_CREATE)),
    db: Session = DB,
) -> LeadApproved:
    """Turn a school's sign-up request into a tenant with its owner and plan."""
    from school_api.modules.identity.models import User
    from school_api.modules.tenancy import service as tenancy
    from school_api.modules.tenancy.schemas import TenantBootstrapRequest

    if Permission.PLATFORM_BILLING_MANAGE not in principal.platform_permissions:
        raise AppError(403, "forbidden", "Approving a sign-up also needs billing management")
    lead = db.get(LeadRequest, lead_id, with_for_update=True)
    if lead is None:
        raise not_found("lead")
    if lead.status == "approved":
        raise AppError(409, "conflict", "This request was already approved")
    plan = service.plan_by_code(db, body.plan_code)
    tenant, owner, created = tenancy.bootstrap_tenant(
        db,
        TenantBootstrapRequest(
            organization_name=lead.organization_name,
            tenant_name=body.tenant_name,
            tenant_slug=body.tenant_slug,
            owner_email=lead.email,
            owner_display_name=lead.contact_name,
            owner_initial_password=body.owner_initial_password,
        ),
    )
    if created:
        db.get(User, owner.id).must_change_password = True  # type: ignore[union-attr]
    set_billing_platform(db)
    sub, _inv = service.subscribe(db, tenant.id, plan, by_platform=True, allow_trial=True)
    lead.status, lead.provisioned_tenant = "approved", tenant.id
    lead.handled_by_user_id, lead.handled_at = principal.user.id, datetime.now(UTC)
    lead.admin_note = body.admin_note
    db.flush()
    for action, target_type, target_id in (
        ("tenant.bootstrap", "tenant", tenant.id),
        ("membership.role_granted", "user", owner.id),
        ("billing.subscribed", "subscription", sub.id),
        ("lead.approved", "lead", lead.id),
    ):
        _audit(
            db,
            action,
            principal.user.id,
            tenant.id,
            target_type,
            target_id,
            lead_id=str(lead.id),
            plan=plan.code,
        )
    return LeadApproved(
        lead=LeadOut.model_validate(lead),
        tenant_id=tenant.id,
        owner_user_id=owner.id,
        owner_created=created,
    )


@platform_router.get("/feedback", response_model=FeedbackPage)
def list_feedback(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    resolved: bool | None = None,
    _: Principal = Depends(P_READ),
    db: Session = DB,
) -> FeedbackPage:
    q = select(FeedbackEntry)
    if resolved is not None:
        q = q.where(FeedbackEntry.resolved.is_(resolved))
    total = int(db.scalar(select(func.count()).select_from(q.subquery())) or 0)
    rows = db.scalars(q.order_by(FeedbackEntry.created_at.desc()).limit(limit).offset(offset)).all()
    return FeedbackPage(
        items=[FeedbackOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset
    )


@platform_router.patch("/feedback/{feedback_id}", response_model=FeedbackOut)
def update_feedback(
    feedback_id: uuid.UUID,
    body: FeedbackUpdate,
    principal: Principal = Depends(P_MANAGE),
    db: Session = DB,
) -> FeedbackOut:
    row = db.get(FeedbackEntry, feedback_id)
    if row is None:
        raise not_found("feedback")
    row.resolved = body.resolved
    _audit(
        db, "feedback.updated", principal.user.id, None, "feedback", row.id, resolved=body.resolved
    )
    return FeedbackOut.model_validate(row)


# --- Public -----------------------------------------------------------------------------------


def _ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _form_limit(settings: Settings, bucket: str, ip: str) -> None:
    key = f"rl:public:{bucket}:" + hashlib.sha256(ip.encode()).hexdigest()[:32]
    try:
        pipe = get_redis().pipeline(transaction=True)
        pipe.incr(key)
        pipe.expire(key, 3600, nx=True)
        pipe.ttl(key)
        count, _, ttl = pipe.execute()
    except RedisError:
        logger.warning("public_form_limiter_unavailable")
        raise AppError(503, "service_unavailable", "Please try again in a moment") from None
    if int(count) > settings.public_form_max_per_hour:
        raise AppError(
            429,
            "too_many_requests",
            "Too many requests from this address",
            headers={"Retry-After": str(max(int(ttl), 1))},
        )


@public_router.get("/plans", response_model=list[PublicPlanOut])
def public_plans(
    db: Session = DB, settings: Settings = Depends(get_settings)
) -> list[PublicPlanOut]:
    if settings.billing_mode != "saas":
        return []
    rows = db.scalars(
        select(Plan)
        .where(Plan.public.is_(True), Plan.active.is_(True))
        .order_by(Plan.sort_order, Plan.code)
    ).all()
    return [PublicPlanOut.model_validate(p, from_attributes=True) for p in rows]


@public_router.post("/leads", response_model=LeadAccepted, status_code=202)
def submit_lead(
    body: LeadIn, request: Request, db: Session = DB, settings: Settings = Depends(get_settings)
) -> LeadAccepted:
    _form_limit(settings, "lead", _ip(request))
    if not body.consent:
        raise AppError(422, "validation_error", "Agree to be contacted to send the request")
    if body.website:  # the hidden field: answered like a success, kept nowhere
        return LeadAccepted()
    lead = LeadRequest(
        id=uuid.uuid4(),
        status="new",
        **body.model_dump(exclude={"website", "consent"}),
    )
    db.add(lead)
    db.flush()
    audit.record(
        db,
        "lead.received",
        "success",
        target_type="lead",
        target_id=lead.id,
        details={"kind": lead.kind},
    )
    return LeadAccepted()


_optional_bearer = HTTPBearer(auto_error=False)


@public_router.post("/feedback", response_model=LeadAccepted, status_code=202)
def submit_feedback(
    body: FeedbackIn,
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_optional_bearer),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> LeadAccepted:
    _form_limit(settings, "feedback", _ip(request))
    if body.website:
        return LeadAccepted()
    user_id = None
    if creds is not None:
        try:
            claims = decode_access_token(settings, creds.credentials)
        except Exception:
            claims = None  # feedback is still welcome from a stale session
        user_id = claims.user_id if claims else None
    db.add(
        FeedbackEntry(
            id=uuid.uuid4(),
            source="app" if user_id else "site",
            category=body.category,
            rating=body.rating,
            message=body.message,
            page=body.page,
            email=str(body.email) if body.email else None,
            user_id=user_id,
        )
    )
    return LeadAccepted()


# --- Gateways ---------------------------------------------------------------------------------

_MAX_WEBHOOK_BYTES = 256 * 1024


@gateway_router.post(
    "/stripe/webhook", response_model=dict[str, str], responses=error_responses(400, 413, 503)
)
async def stripe_webhook(
    request: Request, settings: Settings = Depends(get_settings)
) -> dict[str, str]:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > _MAX_WEBHOOK_BYTES:
        raise AppError(413, "payload_too_large", "Webhook body is too large")
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > _MAX_WEBHOOK_BYTES:
            raise AppError(413, "payload_too_large", "Webhook body is too large")
    signature = request.headers.get("stripe-signature")
    return await run_in_threadpool(_stripe, settings, bytes(body), signature)


def _stripe(settings: Settings, body: bytes, signature: str | None) -> dict[str, str]:
    event = gateways.stripe_verify(settings, body, signature)
    parsed = gateways.stripe_event(event)
    db = get_sessionmaker()()
    try:
        set_billing_platform(db)
        if service.seen_event(db, "stripe", parsed.event_id):
            return {"status": "duplicate"}
        outcome, payment = "ignored", None
        if parsed.confirmation is not None:
            applied = service.apply_confirmation(db, "stripe", parsed.confirmation)
            outcome, payment = applied.outcome, applied.payment
        if not service.record_event(
            db, "stripe", parsed.event_id, parsed.event_type, outcome, payment
        ):
            db.rollback()  # another delivery of the same event won the race
            return {"status": "duplicate"}
        if payment is not None and outcome not in ("duplicate",):
            audit.record(
                db,
                f"billing.payment_{outcome}",
                "success" if outcome == "succeeded" else "failure",
                tenant_id=payment.tenant_id,
                target_type="payment",
                target_id=payment.id,
                details={"provider": "stripe", "event_type": parsed.event_type},
            )
        db.commit()
        return {"status": outcome}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@gateway_router.get("/zarinpal/callback", response_class=RedirectResponse, status_code=303)
def zarinpal_callback(
    request: Request,
    authority: str = Query(
        alias="Authority", min_length=10, max_length=64, pattern=r"^[A-Za-z0-9]+$"
    ),
    status: str = Query(alias="Status", max_length=8),
    settings: Settings = Depends(get_settings),
) -> RedirectResponse:
    """The payer comes back here from Zarinpal. Whatever the query says, the server asks
    Zarinpal (verify) and only that answer counts."""
    _form_limit(settings, "zarinpal", _ip(request))
    if settings.public_web_url is None or not gateways.configured(settings, "zarinpal"):
        raise AppError(503, "billing_unavailable", "Online payment is not configured")
    base = settings.public_web_url.rstrip("/")
    db = get_sessionmaker()()
    try:
        set_billing_platform(db)
        payment = db.scalar(
            select(Payment)
            .where(Payment.provider == "zarinpal", Payment.provider_ref == authority)
            .with_for_update()
        )
        if payment is None:
            db.rollback()
            return RedirectResponse(f"{base}/?{urlencode({'payment': 'unknown'})}", status_code=303)
        page = f"{base}/t/{payment.tenant_id}/billing"
        outcome = "duplicate"
        if payment.status == "pending":
            try:
                conf = gateways.get(settings, "zarinpal").verify(  # type: ignore[union-attr]
                    authority=authority, amount_minor=payment.amount_minor
                )
            except gateways.GatewayError as e:
                db.rollback()
                logger.warning("zarinpal_verify_failed", extra={"code": e.code})
                q = {"payment": "pending", "invoice": str(payment.invoice_id)}
                return RedirectResponse(f"{page}?{urlencode(q)}", status_code=303)
            applied = service.apply_confirmation(db, "zarinpal", conf)
            outcome = applied.outcome
            service.record_event(db, "zarinpal", f"verify:{authority}", "verify", outcome, payment)
            audit.record(
                db,
                f"billing.payment_{outcome}",
                "success" if outcome == "succeeded" else "failure",
                tenant_id=payment.tenant_id,
                target_type="payment",
                target_id=payment.id,
                details={"provider": "zarinpal"},
            )
        elif payment.status == "succeeded":
            outcome = "succeeded"
        else:
            outcome = "failed"
        db.commit()
        result = "succeeded" if outcome in ("succeeded", "duplicate", "overpaid") else "failed"
        q = {"payment": result, "invoice": str(payment.invoice_id)}
        return RedirectResponse(f"{page}?{urlencode(q)}", status_code=303)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
