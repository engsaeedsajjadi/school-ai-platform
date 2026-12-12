"""Two-step student transfers between schools of one organization (REM-011, D-106)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import AppError, forbidden, not_found
from school_api.modules.academics import service as academics
from school_api.modules.academics.models import Enrollment
from school_api.modules.audit import service as audit
from school_api.modules.identity.models import User
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import Membership, School
from school_api.modules.transfers.models import SchoolTransfer
from school_api.modules.transfers.schemas import (
    TransferAccept,
    TransferCreate,
    TransferOut,
    TransferReject,
)

P = Permission.STUDENTS_TRANSFER
LIST_LIMIT = 200


def _may(access: TenantAccess, school_id: uuid.UUID) -> bool:
    return access.has_in_school(P, school_id)


def _school(db: Session, tenant_id: uuid.UUID, school_id: uuid.UUID) -> School:
    s = db.scalar(select(School).where(School.tenant_id == tenant_id, School.id == school_id))
    if s is None:
        raise not_found("school")
    return s


def _student_role(
    db: Session, tenant_id: uuid.UUID, school_id: uuid.UUID, user_id: uuid.UUID
) -> Membership | None:
    return db.scalar(
        select(Membership)
        .where(
            Membership.tenant_id == tenant_id,
            Membership.school_id == school_id,
            Membership.user_id == user_id,
            Membership.role == "student",
        )
        .with_for_update()
    )


def _name(db: Session, user_id: uuid.UUID | None) -> str | None:
    if user_id is None:
        return None
    u = db.get(User, user_id)
    return u.display_name if u else None


def _out(db: Session, access: TenantAccess, t: SchoolTransfer) -> TransferOut:
    names = {
        s.id: s.name
        for s in db.scalars(select(School).where(School.id.in_((t.school_id, t.to_school_id))))
    }
    open_ = t.status == "requested"
    return TransferOut(
        id=t.id,
        student_user_id=t.student_user_id,
        student_name=_name(db, t.student_user_id) or "",
        from_school_id=t.school_id,
        from_school_name=names.get(t.school_id, ""),
        to_school_id=t.to_school_id,
        to_school_name=names.get(t.to_school_id, ""),
        status=t.status,
        reason=t.reason,
        requested_by_name=_name(db, t.requested_by_user_id),
        created_at=t.created_at,
        decided_by_name=_name(db, t.decided_by_user_id),
        decided_at=t.decided_at,
        decision_note=t.decision_note,
        ended_enrollments=t.ended_enrollments,
        target_classroom_id=t.target_classroom_id,
        can_decide=open_ and _may(access, t.to_school_id),
        can_cancel=open_ and _may(access, t.school_id),
    )


def _audit(
    db: Session, access: TenantAccess, action: str, t: SchoolTransfer, **details: object
) -> None:
    audit.record(
        db,
        action,
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="school_transfer",
        target_id=t.id,
        details={
            "from_school_id": str(t.school_id),
            "to_school_id": str(t.to_school_id),
            "student_user_id": str(t.student_user_id),
            **details,
        },
    )


def create(
    db: Session, access: TenantAccess, from_school_id: uuid.UUID, body: TransferCreate
) -> TransferOut:
    tid = access.tenant.id
    _school(db, tid, from_school_id)
    if not _may(access, from_school_id):
        raise forbidden()
    _school(db, tid, body.to_school_id)
    if body.to_school_id == from_school_id:
        raise AppError(422, "validation_error", "Pick another school", {"field": "to_school_id"})
    role = _student_role(db, tid, from_school_id, body.student_user_id)
    if role is None or role.status != "active":
        raise AppError(
            422,
            "student_not_in_school",
            "This person is not an active student of this school",
            {"field": "student_user_id"},
        )
    row = SchoolTransfer(
        tenant_id=tid,
        school_id=from_school_id,
        to_school_id=body.to_school_id,
        student_user_id=body.student_user_id,
        reason=body.reason,
        requested_by_user_id=access.principal.user.id,
    )
    try:
        with db.begin_nested():  # a savepoint keeps the tenant context on a conflict
            db.add(row)
            db.flush()
    except IntegrityError:
        raise AppError(
            409, "transfer_pending", "This student already has a transfer waiting for an answer"
        ) from None
    _audit(db, access, "transfer.requested", row)
    return _out(db, access, row)


def list_transfers(
    db: Session,
    access: TenantAccess,
    school_id: uuid.UUID | None,
    status: str | None,
) -> list[TransferOut]:
    if P not in access.permissions:
        raise forbidden()
    q = select(SchoolTransfer).where(SchoolTransfer.tenant_id == access.tenant.id)
    scope = access.scope_for(P)
    if scope is not None:
        q = q.where(
            or_(SchoolTransfer.school_id.in_(scope), SchoolTransfer.to_school_id.in_(scope))
        )
    if school_id is not None:
        q = q.where(
            or_(SchoolTransfer.school_id == school_id, SchoolTransfer.to_school_id == school_id)
        )
    if status is not None:
        q = q.where(SchoolTransfer.status == status)
    rows = db.scalars(q.order_by(SchoolTransfer.created_at.desc()).limit(LIST_LIMIT)).all()
    return [_out(db, access, t) for t in rows]


def _locked(db: Session, access: TenantAccess, transfer_id: uuid.UUID) -> SchoolTransfer:
    t = db.scalar(
        select(SchoolTransfer)
        .where(SchoolTransfer.tenant_id == access.tenant.id, SchoolTransfer.id == transfer_id)
        .with_for_update()
    )
    # Staff of neither school do not learn that the transfer exists.
    if t is None or not (_may(access, t.school_id) or _may(access, t.to_school_id)):
        raise not_found("transfer")
    return t


def _open(t: SchoolTransfer) -> None:
    if t.status != "requested":
        raise AppError(409, "transfer_decided", "This transfer was already answered")


def accept(
    db: Session, access: TenantAccess, transfer_id: uuid.UUID, body: TransferAccept
) -> TransferOut:
    t = _locked(db, access, transfer_id)
    if not _may(access, t.to_school_id):
        raise forbidden()  # only the receiving school accepts
    _open(t)
    tid = access.tenant.id
    old = _student_role(db, tid, t.school_id, t.student_user_id)
    if old is None or old.status != "active":
        raise AppError(
            409, "student_not_in_school", "The student is no longer active at the old school"
        )
    now = datetime.now(UTC)
    # 1. End every class the student is in at the old school; the rows stay as history.
    result = db.execute(
        update(Enrollment)
        .where(
            Enrollment.tenant_id == tid,
            Enrollment.school_id == t.school_id,
            Enrollment.student_user_id == t.student_user_id,
            Enrollment.status == "active",
        )
        .values(status="transferred", ended_at=now)
    )
    ended = int(getattr(result, "rowcount", 0) or 0)
    # 2. The old school's student role is suspended, not removed: the history keeps it.
    old.status = "suspended"
    # 3. The new school's student role: reactivated if the student studied there before.
    new = _student_role(db, tid, t.to_school_id, t.student_user_id)
    if new is None:
        db.add(
            Membership(
                tenant_id=tid, user_id=t.student_user_id, role="student", school_id=t.to_school_id
            )
        )
    else:
        new.status = "active"
    db.flush()
    # 4. Optionally a class at once (same checks as any enrollment: capacity, archived year).
    if body.classroom_id is not None:
        academics.enroll(db, _school(db, tid, t.to_school_id), body.classroom_id, t.student_user_id)
        t.target_classroom_id = body.classroom_id
    t.status = "accepted"
    t.decided_by_user_id = access.principal.user.id
    t.decided_at = now
    t.decision_note = body.note
    t.ended_enrollments = ended
    db.flush()
    _audit(db, access, "transfer.accepted", t, ended_enrollments=t.ended_enrollments)
    return _out(db, access, t)


def reject(
    db: Session, access: TenantAccess, transfer_id: uuid.UUID, body: TransferReject
) -> TransferOut:
    t = _locked(db, access, transfer_id)
    if not _may(access, t.to_school_id):
        raise forbidden()
    _open(t)
    t.status = "rejected"
    t.decided_by_user_id = access.principal.user.id
    t.decided_at = datetime.now(UTC)
    t.decision_note = body.note
    db.flush()
    _audit(db, access, "transfer.rejected", t)
    return _out(db, access, t)


def cancel(db: Session, access: TenantAccess, transfer_id: uuid.UUID) -> TransferOut:
    t = _locked(db, access, transfer_id)
    if not _may(access, t.school_id):
        raise forbidden()  # only the asking school withdraws its request
    _open(t)
    t.status = "cancelled"
    t.decided_by_user_id = access.principal.user.id
    t.decided_at = datetime.now(UTC)
    db.flush()
    _audit(db, access, "transfer.cancelled", t)
    return _out(db, access, t)
