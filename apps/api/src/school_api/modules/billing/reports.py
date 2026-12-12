"""Business reports for the super admin (ADR-0024).

Money is summed per currency and never converted: a platform that sells in rials and in
dollars gets two figures, not one made-up total. Revenue is what was collected (completed
payments less refunds), by the month the money arrived.

Definitions, so the numbers can be checked:
- MRR: the monthly price of every subscription that is active or past due (a yearly plan
  counts a twelfth). Trials are counted apart; they pay nothing yet.
- Trial conversion: of the subscriptions whose trial ended in the window, the share that
  made a first payment.
- Renewal rate: of the renewal invoices (a subscription's second period onward) that fell
  due in the window, the share that was paid. Voided ones count as not renewed.
- Churn: paying subscriptions canceled in the window, over those paying at its start.

Usage figures (AI tokens and cost, live sessions) are only aggregates per tenant; to count
them the report sets each tenant's row-level security context in turn and reads no row
content.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from school_api.db.context import set_billing_platform, set_tenant
from school_api.modules.billing.models import CostEntry, Invoice, LeadRequest, Payment, Plan
from school_api.modules.billing.models import Subscription as Sub
from school_api.modules.billing.service import monthly_minor


def month_floor(d: datetime | date) -> date:
    return date(d.year, d.month, 1)


def months_back(end: date, n: int) -> list[date]:
    out: list[date] = []
    y, m = end.year, end.month
    for _ in range(n):
        out.append(date(y, m, 1))
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return list(reversed(out))


def _ratio(num: int, den: int) -> float | None:
    return None if den == 0 else round(num / den, 4)


@dataclass
class Report:
    start: datetime
    end: datetime
    mrr: dict[str, int] = field(default_factory=dict)
    arr: dict[str, int] = field(default_factory=dict)
    revenue_by_month: list[dict[str, Any]] = field(default_factory=list)
    revenue_by_year: list[dict[str, Any]] = field(default_factory=list)
    revenue_by_tenant: list[dict[str, Any]] = field(default_factory=list)
    costs_by_month: list[dict[str, Any]] = field(default_factory=list)
    subscriptions_by_status: dict[str, int] = field(default_factory=dict)
    subscriptions_by_plan: list[dict[str, Any]] = field(default_factory=list)
    trial_conversion: dict[str, Any] = field(default_factory=dict)
    renewal: dict[str, Any] = field(default_factory=dict)
    churn: dict[str, Any] = field(default_factory=dict)
    leads: dict[str, Any] = field(default_factory=dict)
    usage_by_tenant: list[dict[str, Any]] = field(default_factory=list)
    open_debt: dict[str, int] = field(default_factory=dict)


def _net_payments(db: Session, start: datetime, end: datetime):  # type: ignore[no-untyped-def]
    net = Payment.amount_minor - Payment.refunded_minor
    return (
        select(Payment.tenant_id, Payment.currency, Payment.completed_at, net.label("net"))
        .where(
            Payment.status == "succeeded",
            Payment.completed_at >= start,
            Payment.completed_at < end,
        )
        .subquery()
    )


def build(db: Session, start: datetime, end: datetime, *, with_usage: bool = True) -> Report:
    from school_api.modules.ai.models import AIRequest
    from school_api.modules.live.models import LiveSession
    from school_api.modules.tenancy.models import Tenant

    set_billing_platform(db)
    r = Report(start=start, end=end)

    # MRR and ARR.
    mrr: dict[str, int] = defaultdict(int)
    by_plan: dict[uuid.UUID, dict[str, Any]] = {}
    status_counts: dict[str, int] = defaultdict(int)
    for sub, plan in db.execute(select(Sub, Plan).join(Plan, Plan.id == Sub.plan_id)).all():
        status_counts[sub.status] += 1
        row = by_plan.setdefault(
            plan.id, {"plan": plan.code, "name": plan.name, "active": 0, "trialing": 0}
        )
        if sub.status in ("active", "past_due"):
            mrr[plan.currency] += monthly_minor(plan)
            row["active"] += 1
        elif sub.status == "trialing":
            row["trialing"] += 1
    r.mrr = dict(mrr)
    r.arr = {c: v * 12 for c, v in mrr.items()}
    r.subscriptions_by_status = dict(status_counts)
    r.subscriptions_by_plan = sorted(by_plan.values(), key=lambda x: str(x["plan"]))

    # Revenue by month, by year and by tenant.
    pay = _net_payments(db, start, end)
    month = func.date_trunc("month", func.timezone("UTC", pay.c.completed_at))
    for m, cur, total in db.execute(
        select(month, pay.c.currency, func.sum(pay.c.net)).group_by(month, pay.c.currency)
    ).all():
        r.revenue_by_month.append(
            {"month": m.date().isoformat(), "currency": cur, "amount_minor": int(total)}
        )
    r.revenue_by_month.sort(key=lambda x: (x["month"], x["currency"]))
    yearly: dict[tuple[int, str], int] = defaultdict(int)
    for row in r.revenue_by_month:
        yearly[(int(row["month"][:4]), row["currency"])] += row["amount_minor"]
    r.revenue_by_year = [
        {"year": y, "currency": c, "amount_minor": v} for (y, c), v in sorted(yearly.items())
    ]
    names = dict(db.execute(select(Tenant.id, Tenant.name)).all())
    for tid, cur, total in db.execute(
        select(pay.c.tenant_id, pay.c.currency, func.sum(pay.c.net)).group_by(
            pay.c.tenant_id, pay.c.currency
        )
    ).all():
        r.revenue_by_tenant.append(
            {
                "tenant_id": str(tid),
                "tenant": names.get(tid, ""),
                "currency": cur,
                "amount_minor": int(total),
            }
        )
    r.revenue_by_tenant.sort(key=lambda x: -x["amount_minor"])

    # Costs and margin per month.
    revenue_index = {(x["month"], x["currency"]): x["amount_minor"] for x in r.revenue_by_month}
    for m, cur, total in db.execute(
        select(CostEntry.month, CostEntry.currency, func.sum(CostEntry.amount_minor))
        .where(CostEntry.month >= month_floor(start), CostEntry.month < end.date())
        .group_by(CostEntry.month, CostEntry.currency)
        .order_by(CostEntry.month)
    ).all():
        rev = revenue_index.get((m.isoformat(), cur), 0)
        r.costs_by_month.append(
            {
                "month": m.isoformat(),
                "currency": cur,
                "cost_minor": int(total),
                "revenue_minor": rev,
                "margin_minor": rev - int(total),
            }
        )

    # Trial conversion.
    ended = list(
        db.scalars(
            select(Sub).where(
                Sub.trial_ends_at >= start,
                Sub.trial_ends_at < end,
                Sub.trial_ends_at <= datetime.now(UTC),
            )
        )
    )
    converted = sum(1 for s in ended if s.first_paid_at is not None)
    r.trial_conversion = {
        "trials_ended": len(ended),
        "converted": converted,
        "rate": _ratio(converted, len(ended)),
    }

    # Renewals: subscription invoices after the subscription's first billed period.
    first_period = (
        select(Invoice.subscription_id, func.min(Invoice.period_start).label("first"))
        .where(Invoice.kind == "subscription")
        .group_by(Invoice.subscription_id)
        .subquery()
    )
    rows = (
        db.execute(
            select(Invoice.status)
            .join(first_period, first_period.c.subscription_id == Invoice.subscription_id)
            .where(
                Invoice.kind == "subscription",
                Invoice.period_start > first_period.c.first,
                Invoice.due_at >= start,
                Invoice.due_at < min(end, datetime.now(UTC)),
            )
        )
        .scalars()
        .all()
    )
    renewed = sum(1 for s in rows if s == "paid")
    r.renewal = {"renewals_due": len(rows), "renewed": renewed, "rate": _ratio(renewed, len(rows))}

    # Churn.
    paying_at_start = int(
        db.scalar(
            select(func.count()).where(
                Sub.first_paid_at < start,
                (Sub.canceled_at.is_(None)) | (Sub.canceled_at >= start),
            )
        )
        or 0
    )
    churned = int(
        db.scalar(
            select(func.count()).where(
                Sub.first_paid_at.is_not(None),
                Sub.canceled_at >= start,
                Sub.canceled_at < end,
            )
        )
        or 0
    )
    r.churn = {
        "paying_at_start": paying_at_start,
        "churned": churned,
        "rate": _ratio(churned, paying_at_start),
    }

    # Leads from the public site.
    leads: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for kind, status, n in db.execute(
        select(LeadRequest.kind, LeadRequest.status, func.count())
        .where(LeadRequest.created_at >= start, LeadRequest.created_at < end)
        .group_by(LeadRequest.kind, LeadRequest.status)
    ).all():
        leads[kind][status] = int(n)
    r.leads = {
        k: {
            **v,
            "total": sum(v.values()),
            "approval_rate": _ratio(v.get("approved", 0), sum(v.values())),
        }
        for k, v in leads.items()
    }

    # Open debt: what is due on open invoices, per currency.
    for cur, total in db.execute(
        select(Invoice.currency, func.sum(Invoice.total_minor - Invoice.amount_paid_minor))
        .where(Invoice.status == "open")
        .group_by(Invoice.currency)
    ).all():
        r.open_debt[cur] = int(total)

    if with_usage:
        for tid in sorted(names, key=str):
            set_tenant(db, tid)
            tokens, cost, requests = db.execute(
                select(
                    func.coalesce(func.sum(AIRequest.input_tokens + AIRequest.output_tokens), 0),
                    func.coalesce(func.sum(AIRequest.cost_usd), Decimal(0)),
                    func.count(),
                ).where(
                    AIRequest.tenant_id == tid,
                    AIRequest.created_at >= start,
                    AIRequest.created_at < end,
                )
            ).one()
            live = int(
                db.scalar(
                    select(func.count()).where(
                        LiveSession.tenant_id == tid,
                        LiveSession.created_at >= start,
                        LiveSession.created_at < end,
                        LiveSession.status != "cancelled",
                    )
                )
                or 0
            )
            if requests or live:
                r.usage_by_tenant.append(
                    {
                        "tenant_id": str(tid),
                        "tenant": names[tid],
                        "ai_requests": int(requests),
                        "ai_tokens": int(tokens),
                        "ai_cost_usd": str(Decimal(cost).quantize(Decimal("0.000001"))),
                        "live_sessions": live,
                    }
                )
        db.execute(text("SELECT set_config('app.tenant_id', '', true)"))
    return r
