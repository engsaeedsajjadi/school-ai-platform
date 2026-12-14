"""Erasure on request and timed retention (REM-014 part 2, D-109).

Erasure removes a person from one organization: personal-only data there is deleted, messages
they wrote are blanked, and their roles are suspended. School records (grades, submissions,
attendance, exams, enrolments), consents, safeguarding records and the audit log stay, under
the account's id only: they are the school's records, which it must keep. When the person has
no role left in any other organization (and no platform role), the account itself is
anonymised: name, e-mail, phone, password, second factor and sessions are replaced or removed,
so the kept records point to nobody. It runs after a grace period in which it can be cancelled.

Retention deletes on a timer what is kept only for a while: tutor conversations, notifications,
ended sign-in sessions and used reset links (SCHOOL_RETENTION_*; 0 keeps them).
"""

import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError, forbidden, not_found
from school_api.core.security import hash_password
from school_api.db.context import set_tenant, set_user
from school_api.modules.audit import service as audit
from school_api.modules.identity.models import User
from school_api.modules.identity.service import normalize_email
from school_api.modules.jobs import service as jobs
from school_api.modules.privacy.models import DataErasureRequest
from school_api.modules.privacy.schemas import (
    ErasureCreate,
    ErasureOut,
    PrivacyPolicyOut,
    RetentionRule,
)
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import Membership, Tenant

logger = logging.getLogger(__name__)

ERASE_JOB = "privacy.erase"
ERASED_NAME = "حساب حذف‌شده"
BLANKED_MESSAGE = "[این پیام به درخواست حذف داده پاک شد]"
KEPT = [
    "grades",
    "submissions",
    "attendance",
    "exam_attempts",
    "enrollments",
    "consent_records",
    "safeguarding_records",
    "audit_events",
]


def _now() -> datetime:
    return datetime.now(UTC)


# --- Requests ---------------------------------------------------------------------------------


def _out(db: Session, row: DataErasureRequest) -> ErasureOut:
    user = db.get(User, row.user_id)
    return ErasureOut(
        id=row.id,
        user_id=row.user_id,
        display_name=user.display_name if user else ERASED_NAME,
        status=row.status,
        reason=row.reason,
        requested_by_user_id=row.requested_by_user_id,
        run_after=row.run_after,
        finished_at=row.finished_at,
        created_at=row.created_at,
        report=row.report,
        error_code=row.error_code,
    )


def create(
    db: Session, settings: Settings, access: TenantAccess, body: ErasureCreate
) -> ErasureOut:
    if access.via_support_grant:
        raise forbidden()  # support access never erases
    tid = access.tenant.id
    roles = db.scalars(
        select(Membership).where(Membership.tenant_id == tid, Membership.user_id == body.user_id)
    ).all()
    user = db.get(User, body.user_id)
    if not roles or user is None:
        raise not_found("No such member in this organization")
    if user.id == access.principal.user.id:
        raise AppError(422, "cannot_erase_self", "You cannot erase your own account here")
    if any(m.role == "organization_owner" and m.status == "active" for m in roles):
        raise AppError(422, "cannot_erase_owner", "Transfer the ownership before erasing the owner")
    if normalize_email(body.confirm_email) != user.email:
        raise AppError(
            422, "confirm_email_mismatch", "The e-mail address typed does not match the member"
        )
    row = DataErasureRequest(
        tenant_id=tid,
        user_id=user.id,
        status="scheduled",
        reason=body.reason,
        requested_by_user_id=access.principal.user.id,
        run_after=_now() + timedelta(days=settings.data_erasure_grace_days),
    )
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
    except IntegrityError:
        raise AppError(
            409, "erasure_pending", "An erasure for this person is already scheduled"
        ) from None
    jobs.enqueue(db, tid, ERASE_JOB, {"request_id": str(row.id)}, run_after=row.run_after)
    audit.record(
        db,
        "privacy.erasure_requested",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=tid,
        target_type="user",
        target_id=user.id,
        details={"request_id": str(row.id), "run_after": row.run_after.isoformat()},
    )
    return _out(db, row)


def list_requests(db: Session, access: TenantAccess) -> list[ErasureOut]:
    rows = db.scalars(
        select(DataErasureRequest)
        .where(DataErasureRequest.tenant_id == access.tenant.id)
        .order_by(DataErasureRequest.created_at.desc())
        .limit(200)
    ).all()
    return [_out(db, r) for r in rows]


def cancel(db: Session, access: TenantAccess, request_id: uuid.UUID) -> ErasureOut:
    row = db.scalar(
        select(DataErasureRequest)
        .where(
            DataErasureRequest.id == request_id,
            DataErasureRequest.tenant_id == access.tenant.id,
        )
        .with_for_update()
    )
    if row is None:
        raise not_found("No such erasure request")
    if row.status != "scheduled":
        raise AppError(409, "erasure_finished", "This erasure has already run or been cancelled")
    row.status, row.finished_at = "cancelled", _now()
    row.cancelled_by_user_id = access.principal.user.id
    audit.record(
        db,
        "privacy.erasure_cancelled",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="user",
        target_id=row.user_id,
        details={"request_id": str(row.id)},
    )
    db.flush()
    return _out(db, row)


def policy(settings: Settings) -> PrivacyPolicyOut:
    return PrivacyPolicyOut(
        erasure_grace_days=settings.data_erasure_grace_days,
        retention=[
            RetentionRule(data="ai_conversations", days=settings.retention_ai_conversation_days),
            RetentionRule(data="notifications", days=settings.retention_notification_days),
            RetentionRule(data="ended_sessions", days=settings.retention_auth_session_days),
            RetentionRule(data="password_reset_links", days=settings.retention_password_reset_days),
        ],
        kept=KEPT,
    )


# --- The erasure itself (a background job, under the tenant) -----------------------------------

# (report key, SQL); every statement is limited to the tenant by row-level security as well.
_IN_TENANT: list[tuple[str, str]] = [
    (
        "ai_messages",
        "DELETE FROM ai_messages WHERE tenant_id = :t AND conversation_id IN "
        "(SELECT id FROM ai_conversations WHERE tenant_id = :t AND user_id = :u)",
    ),
    ("ai_conversations", "DELETE FROM ai_conversations WHERE tenant_id = :t AND user_id = :u"),
    ("content_notes", "DELETE FROM content_notes WHERE tenant_id = :t AND user_id = :u"),
    (
        "notification_deliveries",
        "DELETE FROM notification_deliveries WHERE tenant_id = :t AND notification_id IN "
        "(SELECT id FROM notifications WHERE tenant_id = :t AND user_id = :u)",
    ),
    (
        "notification_deliveries_direct",
        "DELETE FROM notification_deliveries WHERE tenant_id = :t AND user_id = :u",
    ),
    ("notifications", "DELETE FROM notifications WHERE tenant_id = :t AND user_id = :u"),
    (
        "notification_preferences",
        "DELETE FROM notification_preferences WHERE tenant_id = :t AND user_id = :u",
    ),
    ("push_subscriptions", "DELETE FROM push_subscriptions WHERE tenant_id = :t AND user_id = :u"),
    ("push_devices", "DELETE FROM push_devices WHERE tenant_id = :t AND user_id = :u"),
    ("student_profiles", "DELETE FROM student_profiles WHERE tenant_id = :t AND user_id = :u"),
    ("teacher_profiles", "DELETE FROM teacher_profiles WHERE tenant_id = :t AND user_id = :u"),
    ("sync_operations", "DELETE FROM sync_operations WHERE tenant_id = :t AND user_id = :u"),
    (
        "guardian_link_requests",
        "DELETE FROM guardian_link_requests WHERE tenant_id = :t AND guardian_user_id = :u",
    ),
    (
        "conversation_messages_blanked",
        "UPDATE conversation_messages SET body = :blank "
        "WHERE tenant_id = :t AND sender_user_id = :u AND body <> :blank",
    ),
    (
        "import_rows_blanked",
        "UPDATE import_rows SET display_name = NULL, email = NULL, phone = NULL, data = NULL "
        "WHERE tenant_id = :t AND user_id = :u "
        "AND (display_name IS NOT NULL OR email IS NOT NULL OR phone IS NOT NULL "
        "OR data IS NOT NULL)",
    ),
    (
        "memberships_suspended",
        "UPDATE memberships SET status = 'suspended' "
        "WHERE tenant_id = :t AND user_id = :u AND status <> 'suspended'",
    ),
]


def _erase_in_tenant(db: Session, tenant_id: uuid.UUID, user_id: uuid.UUID) -> dict[str, int]:
    params = {"t": tenant_id, "u": user_id, "blank": BLANKED_MESSAGE}
    report: dict[str, int] = {}
    for key, sql in _IN_TENANT:
        n = int(getattr(db.execute(text(sql), params), "rowcount", 0) or 0)
        if n:
            report[key] = report.get(key, 0) + n
    if "notification_deliveries_direct" in report:
        report["notification_deliveries"] = report.get("notification_deliveries", 0) + report.pop(
            "notification_deliveries_direct"
        )
    return report


def _roles_elsewhere(db: Session, tenant_id: uuid.UUID, user_id: uuid.UUID) -> int:
    """Active roles of the person in other organizations. Memberships are readable by their own
    user (migration 0002), so the check reads as that user, for this one query only."""
    set_user(db, user_id)
    try:
        return int(
            db.scalar(
                text(
                    "SELECT count(*) FROM memberships WHERE user_id = :u "
                    "AND tenant_id <> :t AND status = 'active'"
                ),
                {"u": user_id, "t": tenant_id},
            )
            or 0
        )
    finally:
        db.execute(text("SELECT set_config('app.user_id', '', true)"))


def _anonymise_account(db: Session, user: User) -> dict[str, int]:
    user.email = f"erased-{user.id.hex}@erased.example.com"
    user.display_name = ERASED_NAME
    user.phone = None
    user.password_hash = hash_password(secrets.token_urlsafe(32))  # nobody knows it
    user.is_active = False
    user.must_change_password = False
    user.mfa_totp_secret_enc = None
    user.mfa_enabled_at = None
    user.mfa_last_timestep = None
    sessions = db.execute(text("DELETE FROM auth_sessions WHERE user_id = :u"), {"u": user.id})
    links = db.execute(text("DELETE FROM password_reset_tokens WHERE user_id = :u"), {"u": user.id})
    return {
        "account_anonymised": 1,
        "auth_sessions": int(getattr(sessions, "rowcount", 0) or 0),
        "password_reset_tokens": int(getattr(links, "rowcount", 0) or 0),
    }


def run_erasure(db: Session, payload: dict[str, Any]) -> None:
    row = db.scalar(
        select(DataErasureRequest)
        .where(DataErasureRequest.id == uuid.UUID(payload["request_id"]))
        .with_for_update()
    )
    if row is None or row.status != "scheduled":
        return  # cancelled in the grace period, or already done
    if row.run_after > _now():
        raise RuntimeError("erasure ran before its time")  # the queue honours run_after
    report: dict[str, Any] = _erase_in_tenant(db, row.tenant_id, row.user_id)
    user = db.get(User, row.user_id, with_for_update=True)
    elsewhere = _roles_elsewhere(db, row.tenant_id, row.user_id)
    if user is not None and elsewhere == 0 and user.platform_role is None:
        report.update(_anonymise_account(db, user))
    else:
        report["account_kept"] = 1  # still a member elsewhere, or a platform operator
    report["kept"] = KEPT
    row.status, row.finished_at, row.report = "completed", _now(), report
    audit.record(
        db,
        "privacy.erasure_completed",
        "success",
        tenant_id=row.tenant_id,
        target_type="user",
        target_id=row.user_id,
        details={"request_id": str(row.id), "account_anonymised": "account_anonymised" in report},
    )
    db.flush()


def _erasure_failed(db: Session, payload: dict[str, Any]) -> None:
    row = db.get(DataErasureRequest, uuid.UUID(payload["request_id"]))
    if row is not None and row.status == "scheduled":
        row.status, row.finished_at, row.error_code = "failed", _now(), "erasure_failed"
        audit.record(
            db,
            "privacy.erasure_completed",
            "failure",
            tenant_id=row.tenant_id,
            target_type="user",
            target_id=row.user_id,
            details={"request_id": str(row.id)},
        )


jobs.register(ERASE_JOB, jobs.JobHandler(run_erasure, _erasure_failed))


# --- Retention --------------------------------------------------------------------------------


def _older(days: int) -> datetime:
    return _now() - timedelta(days=days)


def purge_tenant(db: Session, settings: Settings, tenant_id: uuid.UUID) -> dict[str, int]:
    set_tenant(db, tenant_id)
    out: dict[str, int] = {}

    def run(key: str, sql: str, params: dict[str, Any]) -> None:
        n = int(getattr(db.execute(text(sql), {"t": tenant_id, **params}), "rowcount", 0) or 0)
        if n:
            out[key] = out.get(key, 0) + n

    if settings.retention_ai_conversation_days > 0:
        cut = {"cut": _older(settings.retention_ai_conversation_days)}
        run(
            "ai_messages",
            "DELETE FROM ai_messages WHERE tenant_id = :t AND conversation_id IN (SELECT id "
            "FROM ai_conversations WHERE tenant_id = :t AND updated_at < :cut)",
            cut,
        )
        run(
            "ai_conversations",
            "DELETE FROM ai_conversations WHERE tenant_id = :t AND updated_at < :cut",
            cut,
        )
    if settings.retention_notification_days > 0:
        cut = {"cut": _older(settings.retention_notification_days)}
        run(
            "notification_deliveries",
            "DELETE FROM notification_deliveries WHERE tenant_id = :t AND notification_id IN "
            "(SELECT id FROM notifications WHERE tenant_id = :t AND created_at < :cut)",
            cut,
        )
        run(
            "notifications",
            "DELETE FROM notifications WHERE tenant_id = :t AND created_at < :cut",
            cut,
        )
    if out:
        audit.record(db, "privacy.retention_purged", "success", tenant_id=tenant_id, details=out)
    return out


def purge_global(db: Session, settings: Settings) -> dict[str, int]:
    out: dict[str, int] = {}
    if settings.retention_auth_session_days > 0:
        r = db.execute(
            text(
                "DELETE FROM auth_sessions WHERE (revoked_at IS NOT NULL AND revoked_at < :cut) "
                "OR expires_at < :cut"
            ),
            {"cut": _older(settings.retention_auth_session_days)},
        )
        out["auth_sessions"] = int(getattr(r, "rowcount", 0) or 0)
    if settings.retention_password_reset_days > 0:
        r = db.execute(
            text("DELETE FROM password_reset_tokens WHERE COALESCE(used_at, expires_at) < :cut"),
            {"cut": _older(settings.retention_password_reset_days)},
        )
        out["password_reset_tokens"] = int(getattr(r, "rowcount", 0) or 0)
    return {k: v for k, v in out.items() if v}


_PURGE_LOCK_KEY = 0x5C4007_0014


def purge_all(
    make_session: sessionmaker[Session], settings: Settings | None = None
) -> dict[str, int] | None:
    """One retention pass over every tenant (each in its own transaction) and the global
    tables. None when another worker holds the pass."""
    settings = settings or get_settings()
    with make_session() as db, db.begin():
        if not db.scalar(text("SELECT pg_try_advisory_lock(:k)"), {"k": _PURGE_LOCK_KEY}):
            return None
        try:
            total: dict[str, int] = {}
            for tenant_id in list(db.scalars(select(Tenant.id))):
                try:
                    with make_session() as tdb, tdb.begin():
                        for k, v in purge_tenant(tdb, settings, tenant_id).items():
                            total[k] = total.get(k, 0) + v
                except Exception:
                    logger.exception("retention_purge_error", extra={"tenant_id": str(tenant_id)})
            with make_session() as gdb, gdb.begin():
                for k, v in purge_global(gdb, settings).items():
                    total[k] = total.get(k, 0) + v
            if total:
                logger.info("retention_purged", extra={"counts": total})
            return total
        finally:
            db.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _PURGE_LOCK_KEY})
