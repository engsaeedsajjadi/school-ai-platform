"""Subscriptions, invoices and payments (ADR-0024).

Money is always an integer in the currency's smallest unit. Every function here runs inside
the caller's transaction; the callers commit and write the audit trail.

Lifecycle of a subscription:
- start: trialing when the plan has trial days and the tenant never had a trial; otherwise
  active, with an open invoice for the first period when the plan costs anything.
- upgrade: takes effect at once; the rest of the period is billed on a proration invoice.
- downgrade: takes effect when the period ends, and only if current usage fits the new plan.
- cancel: at the period end (the tenant's choice) or now (the super admin's).
- the worker's sweep moves time forward: trial end, renewal invoices, applying downgrades
  and cancellations, past due after the due date, suspended after the grace days, and
  active again once nothing is overdue.
"""

import calendar
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError, not_found
from school_api.modules.billing import entitlements, retention
from school_api.modules.billing import providers as gateways
from school_api.modules.billing import settings as billing_settings
from school_api.modules.billing.limits import COUNTED_KEYS
from school_api.modules.billing.models import (
    BillingEvent,
    Invoice,
    Payment,
    Plan,
    Subscription,
)

logger = logging.getLogger("school_api.billing")


def utcnow() -> datetime:
    return datetime.now(UTC)


def add_interval(at: datetime, interval: str, n: int = 1) -> datetime:
    """Calendar months or years; the 31st of January plus a month is the 28th/29th."""
    months = n * (12 if interval == "year" else 1)
    total = at.month - 1 + months
    year, month = at.year + total // 12, total % 12 + 1
    day = min(at.day, calendar.monthrange(year, month)[1])
    return at.replace(year=year, month=month, day=day)


def monthly_minor(plan: Plan) -> int:
    """The plan's price per month, for comparing plans and for MRR."""
    return plan.price_minor // 12 if plan.interval == "year" else plan.price_minor


def get_subscription(db: Session, tenant_id: uuid.UUID) -> Subscription | None:
    return db.scalar(select(Subscription).where(Subscription.tenant_id == tenant_id))


def plan_by_code(db: Session, code: str) -> Plan:
    plan = db.scalar(select(Plan).where(Plan.code == code))
    if plan is None:
        raise not_found("plan")
    return plan


# --- Invoices ---------------------------------------------------------------------------------


def _next_number(db: Session, at: datetime) -> str:
    """Gapless per year: the counter row is locked and moves with this transaction."""
    prefix = billing_settings.get(db, "invoice_prefix")
    n = db.scalar(
        text(
            "INSERT INTO invoice_counters (year, last) VALUES (:y, 1) "
            "ON CONFLICT (year) DO UPDATE SET last = invoice_counters.last + 1 RETURNING last"
        ),
        {"y": at.year},
    )
    return f"{prefix}-{at.year}-{int(n or 0):06d}"


def tax_for(db: Session, subtotal: int) -> int:
    permille = int(billing_settings.get(db, "tax_rate_permille"))
    return (subtotal * permille + 500) // 1000  # round half up, integers only


def create_invoice(
    db: Session,
    tenant_id: uuid.UUID,
    *,
    kind: str,
    currency: str,
    lines: list[dict[str, Any]],
    subscription: Subscription | None = None,
    plan: Plan | None = None,
    period_start: datetime | None = None,
    period_end: datetime | None = None,
    at: datetime | None = None,
) -> Invoice:
    at = at or utcnow()
    subtotal = sum(int(line["amount_minor"]) for line in lines)
    if subtotal < 0:
        raise AppError(422, "validation_error", "An invoice cannot be negative")
    tax = tax_for(db, subtotal)
    inv = Invoice(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        subscription_id=subscription.id if subscription else None,
        plan_id=plan.id if plan else None,
        number=_next_number(db, at),
        kind=kind,
        status="open",
        currency=currency,
        subtotal_minor=subtotal,
        tax_minor=tax,
        total_minor=subtotal + tax,
        lines=lines,
        period_start=period_start,
        period_end=period_end,
        due_at=at + timedelta(days=int(billing_settings.get(db, "invoice_due_days"))),
    )
    if inv.total_minor == 0:
        inv.status, inv.paid_at = "paid", at
    db.add(inv)
    db.flush()
    return inv


def _period_invoice(
    db: Session, sub: Subscription, plan: Plan, start: datetime, end: datetime, at: datetime
) -> Invoice | None:
    if plan.price_minor == 0:
        return None
    line = {
        "description": f"{plan.name} ({start.date().isoformat()} to {end.date().isoformat()})",
        "amount_minor": plan.price_minor,
    }
    try:
        with db.begin_nested():
            return create_invoice(
                db,
                sub.tenant_id,
                kind="subscription",
                currency=plan.currency,
                lines=[line],
                subscription=sub,
                plan=plan,
                period_start=start,
                period_end=end,
                at=at,
            )
    except IntegrityError:
        # Another worker billed this period first (uq_invoices_period).
        return None


# --- Subscriptions ---------------------------------------------------------------------------


def _offerable(plan: Plan, by_platform: bool) -> None:
    if not plan.active:
        raise AppError(422, "plan_unavailable", "This plan takes no new subscribers")
    if not by_platform and (not plan.public or plan.contact_sales):
        raise AppError(422, "plan_unavailable", "This plan is sold by our team; contact sales")


def subscribe(
    db: Session,
    tenant_id: uuid.UUID,
    plan: Plan,
    *,
    by_platform: bool,
    allow_trial: bool = True,
    at: datetime | None = None,
) -> tuple[Subscription, Invoice | None]:
    """Start a subscription, or restart a canceled one."""
    _offerable(plan, by_platform)
    at = at or utcnow()
    sub = get_subscription(db, tenant_id)
    if sub is not None and sub.status != "canceled":
        raise AppError(409, "conflict", "The tenant already has a subscription; change its plan")
    had_trial = sub is not None and sub.trial_ends_at is not None
    trial = allow_trial and plan.trial_days > 0 and not had_trial
    end = at + timedelta(days=plan.trial_days) if trial else add_interval(at, plan.interval)
    if sub is None:
        sub = Subscription(id=uuid.uuid4(), tenant_id=tenant_id)
        db.add(sub)
    sub.plan_id = plan.id
    sub.status = "trialing" if trial else "active"
    sub.current_period_start, sub.current_period_end = at, end
    sub.trial_ends_at = end if trial else sub.trial_ends_at
    sub.pending_plan_id = None
    sub.cancel_at_period_end = False
    sub.canceled_at = None
    sub.past_due_since = None
    db.flush()
    invoice = None if trial else _period_invoice(db, sub, plan, at, end, at)
    return sub, invoice


def _fits(db: Session, tenant_id: uuid.UUID, plan: Plan) -> dict[str, dict[str, int]]:
    over: dict[str, dict[str, int]] = {}
    for key in COUNTED_KEYS:
        limit = plan.limits.get(key)
        if not isinstance(limit, int):
            continue
        if key.endswith("_monthly"):
            continue  # a monthly quota starts over; it never blocks a change
        used = entitlements.count(db, tenant_id, key)
        if used > limit:
            over[key] = {"used": used, "limit": limit}
    return over


@dataclass
class PlanChange:
    subscription: Subscription
    effective: Literal["now", "period_end"]
    invoice: Invoice | None


def change_plan(
    db: Session,
    sub: Subscription,
    new: Plan,
    *,
    by_platform: bool,
    at: datetime | None = None,
) -> PlanChange:
    at = at or utcnow()
    if sub.status in ("canceled", "suspended"):
        raise AppError(
            409, "conflict", "Pay the open invoices or start a new subscription before changing"
        )
    old = db.get(Plan, sub.plan_id)
    assert old is not None  # noqa: S101 - FK
    if new.id == old.id:
        if sub.pending_plan_id is not None:  # undo a scheduled downgrade
            sub.pending_plan_id = None
            return PlanChange(sub, "now", None)
        raise AppError(409, "conflict", "The tenant is already on this plan")
    _offerable(new, by_platform)
    over = _fits(db, sub.tenant_id, new)
    sub.cancel_at_period_end = False
    if sub.status == "trialing":
        if over:
            raise AppError(409, "usage_exceeds_plan", "Current usage is over the plan", over)
        sub.plan_id, sub.pending_plan_id = new.id, None
        return PlanChange(sub, "now", None)
    upgrade = monthly_minor(new) > monthly_minor(old) or (
        old.price_minor == 0 and new.price_minor > 0
    )
    if not upgrade:
        if over:
            raise AppError(
                409,
                "usage_exceeds_plan",
                "Current usage is over the new plan; remove some before downgrading",
                over,
            )
        sub.pending_plan_id = new.id
        return PlanChange(sub, "period_end", None)
    if old.price_minor > 0 and new.currency != old.currency:
        raise AppError(422, "currency_mismatch", "Plans in different currencies cannot be mixed")
    span = (sub.current_period_end - sub.current_period_start).total_seconds()
    left = max((sub.current_period_end - at).total_seconds(), 0.0)
    unused_old = round(old.price_minor * left / span) if span > 0 else 0
    sub.plan_id, sub.pending_plan_id = new.id, None
    if new.interval != old.interval or old.price_minor == 0:
        # A new period starts today on the new plan; what was paid and not used is credited.
        end = add_interval(at, new.interval)
        sub.current_period_start, sub.current_period_end = at, end
        lines = [
            {
                "description": f"{new.name} (from {at.date().isoformat()})",
                "amount_minor": new.price_minor,
            }
        ]
        if unused_old:
            lines.append(
                {
                    "description": f"Unused time on {old.name}",
                    "amount_minor": -min(unused_old, new.price_minor),
                }
            )
        invoice = create_invoice(
            db,
            sub.tenant_id,
            kind="subscription",
            currency=new.currency,
            lines=lines,
            subscription=sub,
            plan=new,
            period_start=at,
            period_end=end,
            at=at,
        )
        return PlanChange(sub, "now", invoice)
    charge = round((new.price_minor - old.price_minor) * left / span) if span > 0 else 0
    proration: Invoice | None = None
    if charge > 0:
        proration = create_invoice(
            db,
            sub.tenant_id,
            kind="proration",
            currency=new.currency,
            lines=[
                {
                    "description": (
                        f"{old.name} → {new.name}, "
                        f"until {sub.current_period_end.date().isoformat()}"
                    ),
                    "amount_minor": charge,
                }
            ],
            subscription=sub,
            plan=new,
            period_start=at,
            period_end=sub.current_period_end,
            at=at,
        )
    return PlanChange(sub, "now", proration)


def cancel(db: Session, sub: Subscription, *, now: bool, at: datetime | None = None) -> None:
    at = at or utcnow()
    if sub.status == "canceled":
        raise AppError(409, "conflict", "The subscription is already canceled")
    if now:
        sub.status, sub.canceled_at = "canceled", at
        sub.cancel_at_period_end, sub.pending_plan_id = False, None
        for inv in db.scalars(
            select(Invoice).where(Invoice.subscription_id == sub.id, Invoice.status == "open")
        ):
            inv.status, inv.voided_at = "void", at
    else:
        sub.cancel_at_period_end = True


def resume(db: Session, sub: Subscription) -> None:
    if sub.status == "canceled":
        raise AppError(409, "conflict", "A canceled subscription is started again with a plan")
    if not sub.cancel_at_period_end:
        raise AppError(409, "conflict", "The subscription is not set to cancel")
    sub.cancel_at_period_end = False


def _overdue(db: Session, sub: Subscription, at: datetime) -> datetime | None:
    return db.scalar(
        select(Invoice.due_at)
        .where(
            Invoice.tenant_id == sub.tenant_id,
            Invoice.status == "open",
            Invoice.due_at <= at,
        )
        .order_by(Invoice.due_at)
        .limit(1)
    )


def advance(db: Session, sub: Subscription, at: datetime | None = None) -> list[str]:
    """Move one subscription forward to `at`. Returns what happened, for the audit trail."""
    at = at or utcnow()
    done: list[str] = []
    for _ in range(24):  # a tenant two years behind catches up, and never loops forever
        if sub.status in ("canceled",) or sub.current_period_end > at:
            break
        start = sub.current_period_end
        if sub.status == "trialing":
            done.append("trial_ended")
        if sub.cancel_at_period_end:
            sub.status, sub.canceled_at = "canceled", start
            sub.cancel_at_period_end, sub.pending_plan_id = False, None
            done.append("canceled")
            break
        if sub.pending_plan_id is not None:
            sub.plan_id, sub.pending_plan_id = sub.pending_plan_id, None
            done.append("plan_changed")
        plan = db.get(Plan, sub.plan_id)
        assert plan is not None  # noqa: S101 - FK
        end = add_interval(start, plan.interval)
        sub.current_period_start, sub.current_period_end = start, end
        if sub.status == "trialing":
            sub.status = "active"
        if _period_invoice(db, sub, plan, start, end, at) is not None:
            done.append("invoiced")
        else:
            done.append("renewed")
    if sub.status == "canceled":
        return done
    due = _overdue(db, sub, at)
    if due is None:
        if sub.status in ("past_due", "suspended"):
            sub.status, sub.past_due_since = "active", None
            done.append("reactivated")
        return done
    if sub.status == "active":
        sub.status, sub.past_due_since = "past_due", due
        done.append("past_due")
    grace = timedelta(days=int(billing_settings.get(db, "grace_days")))
    if sub.status == "past_due" and sub.past_due_since and at - sub.past_due_since >= grace:
        sub.status = "suspended"
        done.append("suspended")
    return done


# --- Payments ---------------------------------------------------------------------------------


def _paid(db: Session, inv: Invoice, amount: int, at: datetime) -> None:
    inv.amount_paid_minor += amount
    if inv.amount_paid_minor >= inv.total_minor and inv.status == "open":
        inv.status, inv.paid_at = "paid", at
    sub = get_subscription(db, inv.tenant_id)
    if sub is None:
        return
    if sub.first_paid_at is None:
        sub.first_paid_at = at
    if sub.status in ("past_due", "suspended") and _overdue(db, sub, at) is None:
        sub.status, sub.past_due_since = "active", None


def start_checkout(
    db: Session,
    settings: Settings,
    inv: Invoice,
    provider_name: str,
    user_id: uuid.UUID | None,
    tenant_id: uuid.UUID,
) -> Payment:
    if inv.status != "open":
        raise AppError(409, "invoice_not_open", "This invoice is not open for payment")
    if provider_name == "manual":
        raise AppError(422, "validation_error", "A bank transfer is recorded by our team")
    enabled = billing_settings.get(db, "enabled_providers")
    if provider_name not in enabled or not gateways.configured(settings, provider_name):
        raise AppError(422, "provider_unavailable", "This payment method is not available")
    if settings.public_web_url is None:
        raise AppError(503, "billing_unavailable", "Online payment is not configured")
    pending = db.scalar(
        select(Payment).where(Payment.invoice_id == inv.id, Payment.status == "pending")
    )
    if pending is not None:
        if pending.provider == provider_name and pending.redirect_url:
            return pending  # a second click goes to the same checkout
        pending.status, pending.failure_code = "canceled", "superseded"
        db.flush()
    attempt = (
        db.scalar(select(text("count(*)")).select_from(Payment).where(Payment.invoice_id == inv.id))
        or 0
    )
    due = inv.total_minor - inv.amount_paid_minor
    gateway = gateways.get(settings, provider_name)
    base = settings.public_web_url.rstrip("/")
    page = f"{base}/t/{tenant_id}/billing"
    success = (
        f"{base}/api/v1/billing/zarinpal/callback"
        if provider_name == "zarinpal"
        else f"{page}?payment=return&invoice={inv.id}"
    )
    try:
        started = gateway.start(
            invoice_number=inv.number,
            amount_minor=due,
            currency=inv.currency,
            description=f"Invoice {inv.number}",
            success_url=success,
            cancel_url=f"{page}?payment=canceled&invoice={inv.id}",
            idempotency_key=f"invoice-{inv.id}-{int(attempt) + 1}",
            metadata={"invoice_id": str(inv.id), "tenant_id": str(tenant_id)},
        )
    except gateways.GatewayError as e:
        raise AppError(
            503 if e.transient else 502,
            "payment_gateway_error",
            "The payment gateway did not accept the request; try again later",
            {"gateway_code": e.code},
        ) from None
    payment = Payment(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        invoice_id=inv.id,
        provider=provider_name,
        provider_ref=started.provider_ref,
        status="pending",
        amount_minor=due,
        currency=inv.currency,
        redirect_url=started.redirect_url,
        created_by_user_id=user_id,
    )
    db.add(payment)
    try:
        db.flush()
    except IntegrityError:
        raise AppError(409, "conflict", "Another checkout for this invoice just started") from None
    return payment


@dataclass
class Applied:
    outcome: str  # succeeded | failed | duplicate | unknown_payment | amount_mismatch | overpaid
    payment: Payment | None


def apply_confirmation(
    db: Session, provider: str, conf: gateways.Confirmation, at: datetime | None = None
) -> Applied:
    """Apply what the gateway said. Needs the billing platform scope (the payment's tenant
    is only known from the row)."""
    at = at or utcnow()
    payment = db.scalar(
        select(Payment)
        .where(Payment.provider == provider, Payment.provider_ref == conf.provider_ref)
        .with_for_update()
    )
    if payment is None:
        return Applied("unknown_payment", None)
    if payment.status == "succeeded":
        return Applied("duplicate", payment)
    if not conf.succeeded:
        if payment.status == "pending":
            payment.status = "failed"
            payment.failure_code = conf.failure_code or "failed"
            payment.completed_at = at
        return Applied("failed", payment)
    if conf.amount_minor != payment.amount_minor or (
        conf.currency is not None and conf.currency != payment.currency
    ):
        payment.status, payment.failure_code, payment.completed_at = (
            "failed",
            "amount_mismatch",
            at,
        )
        return Applied("amount_mismatch", payment)
    payment.status, payment.completed_at = "succeeded", at
    payment.provider_payment_id = conf.provider_payment_id
    inv = db.get(Invoice, payment.invoice_id)
    assert inv is not None  # noqa: S101 - FK
    if inv.status != "open":
        # Paid twice (e.g. a transfer and a card): the money is kept on record for a refund.
        return Applied("overpaid", payment)
    _paid(db, inv, payment.amount_minor, at)
    return Applied("succeeded", payment)


def record_event(
    db: Session,
    provider: str,
    event_id: str,
    event_type: str,
    outcome: str,
    payment: Payment | None,
) -> bool:
    """Insert the event once. False: it was already processed."""
    row = db.execute(
        insert(BillingEvent)
        .values(
            id=uuid.uuid4(),
            provider=provider,
            event_id=event_id[:255],
            event_type=event_type[:64],
            outcome=outcome,
            tenant_id=payment.tenant_id if payment else None,
            payment_id=payment.id if payment else None,
            received_at=utcnow(),
        )
        .on_conflict_do_nothing(constraint="uq_billing_events_provider_event")
        .returning(BillingEvent.id)
    ).scalar()
    return row is not None


def seen_event(db: Session, provider: str, event_id: str) -> bool:
    return (
        db.scalar(
            select(BillingEvent.id).where(
                BillingEvent.provider == provider, BillingEvent.event_id == event_id
            )
        )
        is not None
    )


def record_manual_payment(
    db: Session,
    inv: Invoice,
    *,
    reference: str,
    amount_minor: int,
    paid_at: datetime,
    user_id: uuid.UUID,
) -> Payment:
    if inv.status != "open":
        raise AppError(409, "invoice_not_open", "This invoice is not open for payment")
    if amount_minor <= 0 or amount_minor > inv.total_minor - inv.amount_paid_minor:
        raise AppError(
            422,
            "validation_error",
            "The amount must be positive and at most what is still due",
            {"due_minor": inv.total_minor - inv.amount_paid_minor},
        )
    payment = Payment(
        id=uuid.uuid4(),
        tenant_id=inv.tenant_id,
        invoice_id=inv.id,
        provider="manual",
        provider_ref=reference,
        provider_payment_id=reference,
        status="succeeded",
        amount_minor=amount_minor,
        currency=inv.currency,
        completed_at=paid_at,
        created_by_user_id=user_id,
    )
    db.add(payment)
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError:
        raise AppError(
            409, "duplicate_payment", "A payment with this reference is already recorded"
        ) from None
    _paid(db, inv, amount_minor, paid_at)
    return payment


def refund(
    db: Session,
    settings: Settings,
    payment: Payment,
    amount_minor: int,
    *,
    through_gateway: bool,
) -> str | None:
    """Refund part or all of a payment. Through the gateway when it can; otherwise it records a
    refund made outside (bank transfer back). Returns the gateway's refund id."""
    if payment.status != "succeeded":
        raise AppError(409, "conflict", "Only a completed payment can be refunded")
    left = payment.amount_minor - payment.refunded_minor
    if amount_minor <= 0 or amount_minor > left:
        raise AppError(
            422,
            "validation_error",
            "The refund must be positive and at most what is left",
            {"refundable_minor": left},
        )
    refund_id = None
    if through_gateway:
        gateway = gateways.get(settings, payment.provider)
        if not gateway.supports_refund or not payment.provider_payment_id:
            raise AppError(
                422, "refund_not_supported", "This gateway cannot refund; record it as manual"
            )
        try:
            refund_id = gateway.refund(
                provider_payment_id=payment.provider_payment_id,
                amount_minor=amount_minor,
                idempotency_key=f"refund-{payment.id}-{payment.refunded_minor + amount_minor}",
            )
        except gateways.GatewayError as e:
            raise AppError(
                503 if e.transient else 502,
                "payment_gateway_error",
                "The gateway did not accept the refund",
                {"gateway_code": e.code},
            ) from None
    payment.refunded_minor += amount_minor
    inv = db.get(Invoice, payment.invoice_id)
    if inv is not None:
        # The part of the refund that came out of this invoice's paid amount.
        inv.amount_refunded_minor = min(
            inv.amount_paid_minor, inv.amount_refunded_minor + amount_minor
        )
    return refund_id


# --- Worker -----------------------------------------------------------------------------------

_SWEEP_LOCK_KEY = 0x5C11_B111  # billing sweep; distinct from the notification sweep's key


def sweep(
    make_session: sessionmaker[Session],
    at: datetime | None = None,
    settings: Settings | None = None,
) -> dict[str, int] | None:
    """Move every subscription forward, each in its own transaction under the worker scope.
    Returns what happened, or None when another worker holds the sweep."""
    from school_api.modules.audit import service as audit

    at = at or utcnow()
    counts: dict[str, int] = {}
    with make_session() as db, db.begin():
        if not db.scalar(text("SELECT pg_try_advisory_lock(:k)"), {"k": _SWEEP_LOCK_KEY}):
            return None
        try:
            db.execute(text("SELECT set_config('app.worker', 'on', true)"))
            ids = list(db.scalars(select(Subscription.id).where(Subscription.status != "canceled")))
            for sub_id in ids:
                try:
                    with make_session() as sdb, sdb.begin():
                        sdb.execute(text("SELECT set_config('app.worker', 'on', true)"))
                        sub = sdb.get(Subscription, sub_id, with_for_update=True)
                        if sub is None:
                            continue
                        for what in advance(sdb, sub, at):
                            counts[what] = counts.get(what, 0) + 1
                            audit.record(
                                sdb,
                                f"billing.{what}",
                                "success",
                                tenant_id=sub.tenant_id,
                                target_type="subscription",
                                target_id=sub.id,
                            )
                except Exception:  # one tenant's bad row must not stop the others
                    logger.exception("billing_sweep_error", extra={"subscription_id": str(sub_id)})
            # Under the same lock, so two workers never apply retention at once.
            for k, v in retention.sweep(make_session, settings or get_settings(), at).items():
                counts[k] = counts.get(k, 0) + v
            return counts
        finally:
            db.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _SWEEP_LOCK_KEY})
