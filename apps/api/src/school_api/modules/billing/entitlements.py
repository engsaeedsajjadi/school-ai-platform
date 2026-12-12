"""Plan limits and features, enforced on the server where things are created (ADR-0024).

Usage is counted from the tables themselves, so it can never drift from what exists. The
counts run inside the caller's transaction, under the tenant's row-level security context,
which the caller has set (every tenant route sets it before its handler runs).

With `SCHOOL_BILLING_MODE=off` (a school's own server) nothing here refuses anything.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError
from school_api.modules.billing import settings as billing_settings
from school_api.modules.billing.limits import COUNTED_KEYS, FEATURE_KEYS, LIMIT_KEYS
from school_api.modules.billing.models import Plan, Subscription

# Statuses in which the plan's own limits apply. A canceled subscription falls back to the
# default plan; a suspended one may read and export but not create.
_PLAN_STATUSES = ("trialing", "active", "past_due")


@dataclass(frozen=True)
class Effective:
    plan: Plan | None  # None: no plan applies (unlimited)
    subscription: Subscription | None
    writable: bool

    def limit(self, key: str) -> int | None:
        if self.plan is None:
            return None
        value = self.plan.limits.get(key)
        return value if isinstance(value, int) else None

    def has(self, feature: str) -> bool:
        return self.plan is None or feature in self.plan.features


def _default_plan(db: Session) -> Plan | None:
    code = billing_settings.get(db, "default_plan_code")
    if code is None:
        return None
    return db.scalar(select(Plan).where(Plan.code == code))


def effective(db: Session, tenant_id: uuid.UUID) -> Effective:
    sub = db.scalar(select(Subscription).where(Subscription.tenant_id == tenant_id))
    if sub is None:
        return Effective(_default_plan(db), None, True)
    if sub.status in _PLAN_STATUSES:
        return Effective(db.get(Plan, sub.plan_id), sub, True)
    if sub.status == "suspended":
        return Effective(db.get(Plan, sub.plan_id), sub, False)
    return Effective(_default_plan(db), sub, True)  # canceled


def month_start(at: datetime | None = None) -> datetime:
    at = at or datetime.now(UTC)
    return at.astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _storage_bytes(db: Session, tenant_id: uuid.UUID) -> int:
    from school_api.modules.assignments.models import AssignmentAttachment, SubmissionFile
    from school_api.modules.exams.models import QuestionImage
    from school_api.modules.live.models import LiveFile, LiveRecording
    from school_api.modules.lms.models import ContentVersion

    total = 0
    for model in (ContentVersion, AssignmentAttachment, SubmissionFile, QuestionImage, LiveFile):
        total += int(
            db.scalar(
                select(func.coalesce(func.sum(model.size_bytes), 0)).where(
                    model.tenant_id == tenant_id
                )
            )
            or 0
        )
    total += int(
        db.scalar(
            select(func.coalesce(func.sum(LiveRecording.size_bytes), 0)).where(
                LiveRecording.tenant_id == tenant_id, LiveRecording.status != "deleted"
            )
        )
        or 0
    )
    from school_api.modules.branding.models import Branding

    total += int(
        db.scalar(
            select(func.coalesce(func.sum(Branding.logo_size), 0)).where(
                Branding.tenant_id == tenant_id
            )
        )
        or 0
    )
    return total


def count(db: Session, tenant_id: uuid.UUID, key: str, at: datetime | None = None) -> int:
    """How much of `key` the tenant uses now. Storage is in whole megabytes, rounded up."""
    from school_api.modules.academics.models import Classroom
    from school_api.modules.ai.models import AIRequest
    from school_api.modules.exams.models import Exam
    from school_api.modules.live.models import LiveSession
    from school_api.modules.tenancy.models import Membership, School

    if key in ("students", "teachers"):
        role = "student" if key == "students" else "teacher"
        # A person who studies in two schools of the tenant is one student.
        return int(
            db.scalar(
                select(func.count(func.distinct(Membership.user_id))).where(
                    Membership.tenant_id == tenant_id,
                    Membership.role == role,
                    Membership.status == "active",
                )
            )
            or 0
        )
    if key == "schools":
        return int(db.scalar(select(func.count()).where(School.tenant_id == tenant_id)) or 0)
    if key == "classrooms":
        return int(
            db.scalar(
                select(func.count()).where(
                    Classroom.tenant_id == tenant_id, Classroom.status == "active"
                )
            )
            or 0
        )
    if key == "exams":
        return int(db.scalar(select(func.count()).where(Exam.tenant_id == tenant_id)) or 0)
    if key == "storage_mb":
        return -(-_storage_bytes(db, tenant_id) // (1024 * 1024))
    if key == "ai_tokens_monthly":
        return int(
            db.scalar(
                select(
                    func.coalesce(func.sum(AIRequest.input_tokens + AIRequest.output_tokens), 0)
                ).where(AIRequest.tenant_id == tenant_id, AIRequest.created_at >= month_start(at))
            )
            or 0
        )
    if key == "live_sessions_monthly":
        start = month_start(at)
        return int(
            db.scalar(
                select(func.count()).where(
                    LiveSession.tenant_id == tenant_id,
                    LiveSession.created_at >= start,
                    LiveSession.status != "cancelled",
                )
            )
            or 0
        )
    raise KeyError(key)


def usage(db: Session, tenant_id: uuid.UUID) -> dict[str, int]:
    return {k: count(db, tenant_id, k) for k in COUNTED_KEYS}


def _on(settings: Settings | None) -> bool:
    return (settings or get_settings()).billing_mode == "saas"


def _inactive(eff: Effective) -> AppError:
    return AppError(
        402,
        "subscription_inactive",
        "The subscription is suspended for an unpaid invoice; data can be read but not added",
        {"status": eff.subscription.status if eff.subscription else None},
    )


def check(
    db: Session,
    tenant_id: uuid.UUID,
    key: str,
    add: int = 1,
    settings: Settings | None = None,
) -> None:
    """Refuse with 402 when adding `add` more of `key` would pass the plan's limit."""
    if not _on(settings) or add <= 0:
        return
    if key not in LIMIT_KEYS:  # pragma: no cover - programming error
        raise KeyError(key)
    eff = effective(db, tenant_id)
    if not eff.writable:
        raise _inactive(eff)
    limit = eff.limit(key)
    if limit is None:
        return
    used = count(db, tenant_id, key)
    if used + add > limit:
        details: dict[str, Any] = {
            "limit_key": key,
            "limit": limit,
            "used": used,
            "requested": add,
            "plan": eff.plan.code if eff.plan else None,
        }
        raise AppError(
            402,
            "plan_limit_reached",
            f"The plan allows {limit} ({LIMIT_KEYS[key]}); upgrade the plan to add more",
            details,
        )


def check_storage(
    db: Session, tenant_id: uuid.UUID, add_bytes: int, settings: Settings | None = None
) -> None:
    """Refuse with 402 when a new file of `add_bytes` would take stored files past the plan's
    `storage_mb`. Counted in bytes, so many small files are not each rounded up to a megabyte."""
    if not _on(settings) or add_bytes <= 0:
        return
    eff = effective(db, tenant_id)
    if not eff.writable:
        raise _inactive(eff)
    limit = eff.limit("storage_mb")
    if limit is None:
        return
    used = _storage_bytes(db, tenant_id)
    if used + add_bytes > limit * 1024 * 1024:
        raise AppError(
            402,
            "plan_limit_reached",
            f"The plan allows {limit} ({LIMIT_KEYS['storage_mb']}); upgrade the plan to add more",
            {
                "limit_key": "storage_mb",
                "limit": limit,
                "used": -(-used // (1024 * 1024)),
                "requested": -(-add_bytes // (1024 * 1024)),
                "plan": eff.plan.code if eff.plan else None,
            },
        )


def require_writable(db: Session, tenant_id: uuid.UUID, settings: Settings | None = None) -> None:
    if not _on(settings):
        return
    eff = effective(db, tenant_id)
    if not eff.writable:
        raise _inactive(eff)


def require_feature(
    db: Session, tenant_id: uuid.UUID, feature: str, settings: Settings | None = None
) -> None:
    if not _on(settings):
        return
    if feature not in FEATURE_KEYS:  # pragma: no cover - programming error
        raise KeyError(feature)
    eff = effective(db, tenant_id)
    if not eff.has(feature):
        raise AppError(
            402,
            "plan_feature_unavailable",
            f"The plan does not include {FEATURE_KEYS[feature]}",
            {"feature": feature, "plan": eff.plan.code if eff.plan else None},
        )


def has_feature(
    db: Session, tenant_id: uuid.UUID, feature: str, settings: Settings | None = None
) -> bool:
    return not _on(settings) or effective(db, tenant_id).has(feature)


def retention_days(
    db: Session, tenant_id: uuid.UUID, settings: Settings | None = None
) -> int | None:
    if not _on(settings):
        return None
    return effective(db, tenant_id).limit("data_retention_days")
