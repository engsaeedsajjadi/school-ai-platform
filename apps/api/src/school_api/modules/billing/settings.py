"""Billing settings the super admin changes from the panel (`platform_settings`).

Each key has a default and a validator; a stored value that no longer validates falls back to
the default, so a bad row cannot break billing. Secrets never live here: gateway keys come
from the environment (`SCHOOL_STRIPE_*`, `SCHOOL_ZARINPAL_*`).
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from school_api.modules.billing.models import CODE_PATTERN, PAYMENT_PROVIDERS, PlatformSetting


def _int_range(lo: int, hi: int) -> Callable[[Any], int]:
    def check(v: Any) -> int:
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise ValueError(f"must be a whole number from {lo} to {hi}")
        return v

    return check


def _plan_code(v: Any) -> str | None:
    if v is None:
        return None
    if not isinstance(v, str) or not re.fullmatch(CODE_PATTERN, v):
        raise ValueError("must be a plan code or null")
    return v


def _prefix(v: Any) -> str:
    if not isinstance(v, str) or not re.fullmatch(r"[A-Z]{2,8}", v):
        raise ValueError("must be 2 to 8 capital letters")
    return v


def _providers(v: Any) -> list[str]:
    if not isinstance(v, list) or not all(isinstance(p, str) for p in v):
        raise ValueError("must be a list of providers")
    unknown = set(v) - set(PAYMENT_PROVIDERS)
    if unknown:
        raise ValueError(f"unknown providers: {', '.join(sorted(unknown))}")
    return sorted(set(v))


def _text(max_len: int) -> Callable[[Any], str]:
    def check(v: Any) -> str:
        if not isinstance(v, str) or len(v) > max_len:
            raise ValueError(f"must be text of at most {max_len} characters")
        return v.strip()

    return check


@dataclass(frozen=True)
class Spec:
    default: Any
    check: Callable[[Any], Any]
    description: str


SPECS: dict[str, Spec] = {
    "default_plan_code": Spec(
        "free", _plan_code, "Plan of a tenant that has no subscription yet (null: no limits)"
    ),
    "invoice_due_days": Spec(14, _int_range(0, 90), "Days from an invoice to its due date"),
    "grace_days": Spec(
        7, _int_range(0, 60), "Days a past-due subscription keeps working before suspension"
    ),
    "tax_rate_permille": Spec(0, _int_range(0, 500), "Tax on invoices, in thousandths"),
    "invoice_prefix": Spec("INV", _prefix, "Prefix of invoice numbers"),
    "enabled_providers": Spec(
        ["manual"], _providers, "Payment providers tenants may use (keys come from the env)"
    ),
    "seller_name": Spec("", _text(200), "Seller name printed on invoices"),
    "seller_details": Spec("", _text(500), "Seller address and tax id printed on invoices"),
    "support_email": Spec("", _text(254), "Support address shown on the site"),
}


def get(db: Session, key: str) -> Any:
    spec = SPECS[key]
    row = db.get(PlatformSetting, key)
    if row is None:
        return spec.default
    try:
        return spec.check(row.value)
    except ValueError:
        return spec.default


def all_values(db: Session) -> dict[str, Any]:
    stored = {r.key: r.value for r in db.scalars(select(PlatformSetting))}
    out: dict[str, Any] = {}
    for key, spec in SPECS.items():
        try:
            out[key] = spec.check(stored[key]) if key in stored else spec.default
        except ValueError:
            out[key] = spec.default
    return out
