"""Staff messages to a class, a grade level or a whole school (phase 8, ADR-0020).

A teacher may write only to the class of one of their own lessons (audience
teacher_assignment); a school's academic admin (notifications.manage) may write to the school,
a grade level, a class or a lesson of their school. A broadcast is sent now or at a scheduled
time: sending fans it out into notifications on the job queue, one notification per person
(deduplicated, so a guardian of two children in the class gets it once).
"""

import uuid
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError, forbidden, not_found
from school_api.modules.academics.models import Classroom, Enrollment, GradeLevel, TeacherAssignment
from school_api.modules.audit import service as audit
from school_api.modules.jobs import service as jobs
from school_api.modules.notifications.events import audience
from school_api.modules.notifications.models import NotificationBroadcast
from school_api.modules.notifications.service import Recipient, notify
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import Membership, School

SEND = "notifications.broadcast"
MAX_SCHEDULE_AHEAD = timedelta(days=60)


def now() -> datetime:
    return datetime.now(UTC)


def _school(db: Session, access: TenantAccess, school_id: uuid.UUID) -> School:
    school = db.scalar(
        select(School).where(School.tenant_id == access.tenant.id, School.id == school_id)
    )
    if school is None:
        raise not_found("school")
    return school


def can_manage(access: TenantAccess, school_id: uuid.UUID) -> bool:
    return access.has_in_school(Permission.NOTIFICATIONS_MANAGE, school_id)


def sender_school(db: Session, access: TenantAccess, school_id: uuid.UUID) -> School:
    """The school, if the caller may write to some audience in it; else 404 or 403."""
    school = _school(db, access, school_id)
    if can_manage(access, school.id):
        return school
    if access.has_in_school(Permission.NOTIFICATIONS_SEND, school.id):
        return school
    if (
        Permission.NOTIFICATIONS_SEND in access.permissions
        or Permission.NOTIFICATIONS_MANAGE in access.permissions
    ):
        raise not_found("school")
    raise forbidden()


def _check_target(
    db: Session, access: TenantAccess, school: School, audience_kind: str, target: uuid.UUID | None
) -> None:
    manager = can_manage(access, school.id)
    if audience_kind != "teacher_assignment" and not manager:
        raise forbidden()
    if audience_kind == "school":
        return
    model: Any = {
        "grade_level": GradeLevel,
        "classroom": Classroom,
        "teacher_assignment": TeacherAssignment,
    }[audience_kind]
    row = db.scalar(
        select(model).where(
            model.tenant_id == school.tenant_id, model.school_id == school.id, model.id == target
        )
    )
    if row is None:
        raise not_found(audience_kind)
    if (
        audience_kind == "teacher_assignment"
        and not manager
        and row.teacher_user_id != access.principal.user.id
    ):
        raise not_found(audience_kind)


def _recent_count(db: Session, access: TenantAccess) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(NotificationBroadcast)
            .where(
                NotificationBroadcast.tenant_id == access.tenant.id,
                NotificationBroadcast.sender_user_id == access.principal.user.id,
                NotificationBroadcast.created_at > now() - timedelta(hours=1),
            )
        )
        or 0
    )


def create(
    db: Session,
    access: TenantAccess,
    school_id: uuid.UUID,
    *,
    audience_kind: str,
    target_id: uuid.UUID | None,
    to_students: bool,
    to_guardians: bool,
    to_teachers: bool,
    urgent: bool,
    title: str,
    body: str,
    scheduled_at: datetime | None,
    settings: Settings | None = None,
) -> NotificationBroadcast:
    settings = settings or get_settings()
    school = sender_school(db, access, school_id)
    _check_target(db, access, school, audience_kind, target_id)
    if not (to_students or to_guardians or to_teachers):
        raise AppError(422, "validation_error", "Choose who should get it", {"field": "to"})
    if to_teachers and not can_manage(access, school.id):
        raise forbidden()
    if _recent_count(db, access) >= settings.notify_broadcasts_max_per_hour:
        raise AppError(429, "too_many_requests", "Too many messages sent in the last hour")
    at = now()
    when = scheduled_at or at
    if when > at + MAX_SCHEDULE_AHEAD:
        raise AppError(
            422, "validation_error", "Schedule at most 60 days ahead", {"field": "scheduled_at"}
        )
    b = NotificationBroadcast(
        tenant_id=school.tenant_id,
        school_id=school.id,
        sender_user_id=access.principal.user.id,
        audience=audience_kind,
        target_id=None if audience_kind == "school" else target_id,
        to_students=to_students,
        to_guardians=to_guardians,
        to_teachers=to_teachers,
        urgent=urgent,
        title=title,
        body=body,
        scheduled_at=max(when, at),
        status="scheduled",
    )
    db.add(b)
    db.flush()
    audit.record(
        db,
        "notification.broadcast_created",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=school.tenant_id,
        target_type="notification_broadcast",
        target_id=b.id,
        details={"audience": audience_kind, "scheduled": scheduled_at is not None},
    )
    jobs.enqueue(db, school.tenant_id, SEND, {"broadcast_id": str(b.id)}, run_after=b.scheduled_at)
    return b


def listing(db: Session, access: TenantAccess, school_id: uuid.UUID) -> list[NotificationBroadcast]:
    school = sender_school(db, access, school_id)
    q = select(NotificationBroadcast).where(
        NotificationBroadcast.tenant_id == school.tenant_id,
        NotificationBroadcast.school_id == school.id,
    )
    if not can_manage(access, school.id):
        q = q.where(NotificationBroadcast.sender_user_id == access.principal.user.id)
    return list(db.scalars(q.order_by(NotificationBroadcast.created_at.desc()).limit(200)).all())


def cancel(
    db: Session, access: TenantAccess, school_id: uuid.UUID, broadcast_id: uuid.UUID
) -> NotificationBroadcast:
    school = sender_school(db, access, school_id)
    b = db.scalar(
        select(NotificationBroadcast)
        .where(
            NotificationBroadcast.tenant_id == school.tenant_id,
            NotificationBroadcast.school_id == school.id,
            NotificationBroadcast.id == broadcast_id,
        )
        .with_for_update()
    )
    if b is None or (
        b.sender_user_id != access.principal.user.id and not can_manage(access, school.id)
    ):
        raise not_found("broadcast")
    if b.status != "scheduled":
        raise AppError(409, "conflict", "Only a message not sent yet can be cancelled")
    b.status = "cancelled"
    audit.record(
        db,
        "notification.broadcast_cancelled",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=b.tenant_id,
        target_type="notification_broadcast",
        target_id=b.id,
    )
    return b


# --- Fan-out --------------------------------------------------------------------------------


def _students(db: Session, b: NotificationBroadcast) -> list[uuid.UUID]:
    q = select(Enrollment.student_user_id).where(
        Enrollment.tenant_id == b.tenant_id,
        Enrollment.school_id == b.school_id,
        Enrollment.status == "active",
    )
    if b.audience == "grade_level":
        q = q.join(Classroom, Classroom.id == Enrollment.classroom_id).where(
            Classroom.grade_level_id == b.target_id
        )
    elif b.audience == "classroom":
        q = q.where(Enrollment.classroom_id == b.target_id)
    elif b.audience == "teacher_assignment":
        q = q.where(
            Enrollment.classroom_id
            == select(TeacherAssignment.classroom_id)
            .where(TeacherAssignment.id == b.target_id)
            .scalar_subquery()
        )
    q = q.join(
        Membership,
        (Membership.user_id == Enrollment.student_user_id)
        & (Membership.tenant_id == Enrollment.tenant_id),
    ).where(Membership.role == "student", Membership.status == "active")
    found = set(db.scalars(q.distinct()).all())
    if b.audience == "school":
        # The whole school also reaches students registered there but not yet in a class.
        found |= set(_school_members(db, b, "student"))
    return list(found)


def _school_members(db: Session, b: NotificationBroadcast, role: str) -> list[uuid.UUID]:
    return list(
        db.scalars(
            select(Membership.user_id)
            .where(
                Membership.tenant_id == b.tenant_id,
                Membership.school_id == b.school_id,
                Membership.role == role,
                Membership.status == "active",
            )
            .distinct()
        ).all()
    )


def _teachers(db: Session, b: NotificationBroadcast) -> list[uuid.UUID]:
    q = select(TeacherAssignment.teacher_user_id).where(
        TeacherAssignment.tenant_id == b.tenant_id, TeacherAssignment.school_id == b.school_id
    )
    if b.audience == "grade_level":
        q = q.join(Classroom, Classroom.id == TeacherAssignment.classroom_id).where(
            Classroom.grade_level_id == b.target_id
        )
    elif b.audience == "classroom":
        q = q.where(TeacherAssignment.classroom_id == b.target_id)
    elif b.audience == "teacher_assignment":
        q = q.where(TeacherAssignment.id == b.target_id)
    found = set(db.scalars(q.distinct()).all())
    if b.audience == "school":
        found |= set(_school_members(db, b, "teacher"))
    return list(found)


def recipients(db: Session, b: NotificationBroadcast) -> list[Recipient]:
    out: list[Recipient] = []
    if b.to_students or b.to_guardians:
        out += audience(
            db,
            b.tenant_id,
            _students(db, b),
            b.school_id,
            to_students=b.to_students,
            to_guardians=b.to_guardians,
        )
    if b.to_teachers:
        out += [Recipient(t) for t in _teachers(db, b) if t != b.sender_user_id]
    return out


def _unique(people: Iterable[Recipient]) -> list[Recipient]:
    seen: dict[uuid.UUID, Recipient] = {}
    for p in people:
        seen.setdefault(p.user_id, p)
    return list(seen.values())


def send(db: Session, payload: dict[str, Any]) -> None:
    """Job: send one broadcast if it is still scheduled and due. Safe to run twice."""
    b = db.scalar(
        select(NotificationBroadcast)
        .where(NotificationBroadcast.id == uuid.UUID(payload["broadcast_id"]))
        .with_for_update()
    )
    if b is None or b.status != "scheduled":
        return
    at = now()
    if b.scheduled_at > at:
        # Rescheduled jobs run early only if the queue was told so; wait for the real time.
        jobs.enqueue(db, b.tenant_id, SEND, {"broadcast_id": str(b.id)}, run_after=b.scheduled_at)
        return
    from school_api.modules.identity.models import User

    sender = db.get(User, b.sender_user_id)
    people = _unique(recipients(db, b))
    notify(
        db,
        tenant_id=b.tenant_id,
        school_id=b.school_id,
        category="message",
        recipients=people,
        params={
            "title": b.title,
            "body": b.body,
            "sender": sender.display_name if sender else "",
        },
        link=f"/t/{b.tenant_id}#inbox",
        dedup_key=f"broadcast:{b.id}",
        urgent=b.urgent,
    )
    b.status, b.sent_at, b.recipient_count = "sent", at, len(people)


jobs.register(SEND, jobs.JobHandler(send))
