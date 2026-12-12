"""Class attendance (phase 8, ADR-0020).

A teacher marks the lessons of their own teacher assignments; an academic manager marks or
corrects any lesson in their school. A sheet lists the students active in the class that day;
only they can be marked. A teacher may mark today and up to `EDIT_WINDOW_DAYS` back, never a
future day; a manager may correct any past day. Each change is audited with the old and new
status, and an absent or late mark notifies the student and their guardians.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import AppError, forbidden, not_found
from school_api.modules.academics.models import Classroom, Enrollment, Subject, TeacherAssignment
from school_api.modules.attendance.models import AttendanceRecord
from school_api.modules.attendance.schemas import (
    MarkIn,
    RecordOut,
    SheetOut,
    SheetRow,
    SummaryRow,
)
from school_api.modules.audit import service as audit
from school_api.modules.identity.models import User
from school_api.modules.notifications import events
from school_api.modules.planning.service import school_today
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import School

EDIT_WINDOW_DAYS = 7


def now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Recorder:
    access: TenantAccess
    school: School
    manager: bool

    @property
    def tenant_id(self) -> uuid.UUID:
        return self.access.tenant.id

    @property
    def user_id(self) -> uuid.UUID:
        return self.access.principal.user.id


def recorder(db: Session, access: TenantAccess, school_id: uuid.UUID) -> Recorder:
    perms = access.permissions
    if Permission.ATTENDANCE_MANAGE not in perms and Permission.ATTENDANCE_RECORD not in perms:
        raise forbidden()
    school = db.scalar(
        select(School).where(School.tenant_id == access.tenant.id, School.id == school_id)
    )
    if school is None:
        raise not_found("school")
    manager = access.has_in_school(Permission.ATTENDANCE_MANAGE, school.id)
    if not manager and not access.has_in_school(Permission.ATTENDANCE_RECORD, school.id):
        raise not_found("school")
    return Recorder(access, school, manager)


def _lesson(
    db: Session, rec: Recorder, teacher_assignment_id: uuid.UUID
) -> tuple[TeacherAssignment, Classroom, str]:
    row = db.execute(
        select(TeacherAssignment, Classroom, Subject.name)
        .join(Classroom, Classroom.id == TeacherAssignment.classroom_id)
        .join(Subject, Subject.id == TeacherAssignment.subject_id)
        .where(
            TeacherAssignment.tenant_id == rec.tenant_id,
            TeacherAssignment.school_id == rec.school.id,
            TeacherAssignment.id == teacher_assignment_id,
        )
    ).one_or_none()
    # A teacher sees only their own lessons: someone else's is "not found", not "forbidden".
    if row is None or (not rec.manager and row[0].teacher_user_id != rec.user_id):
        raise not_found("teacher assignment")
    return row[0], row[1], row[2]


def _check_day(rec: Recorder, on: date) -> None:
    today = school_today(rec.school)
    if on > today:
        raise AppError(
            422, "validation_error", "A future day cannot be marked", {"field": "on_date"}
        )
    if not rec.manager and on < today - timedelta(days=EDIT_WINDOW_DAYS):
        raise AppError(
            409,
            "conflict",
            f"Teachers can mark up to {EDIT_WINDOW_DAYS} days back; ask the school to correct it",
        )


def _roster(db: Session, ta: TeacherAssignment) -> dict[uuid.UUID, str]:
    return dict(
        db.execute(
            select(User.id, User.display_name)
            .join(Enrollment, Enrollment.student_user_id == User.id)
            .where(
                Enrollment.tenant_id == ta.tenant_id,
                Enrollment.classroom_id == ta.classroom_id,
                Enrollment.status == "active",
            )
            .order_by(User.display_name)
        ).all()
    )


def _records(db: Session, ta: TeacherAssignment, on: date) -> dict[uuid.UUID, AttendanceRecord]:
    return {
        r.student_user_id: r
        for r in db.scalars(
            select(AttendanceRecord).where(
                AttendanceRecord.teacher_assignment_id == ta.id, AttendanceRecord.on_date == on
            )
        )
    }


def sheet(db: Session, rec: Recorder, teacher_assignment_id: uuid.UUID, on: date) -> SheetOut:
    ta, classroom, subject = _lesson(db, rec, teacher_assignment_id)
    roster = _roster(db, ta)
    records = _records(db, ta, on)
    # A student who left the class after being marked still shows, so the record stays visible.
    gone = [sid for sid in records if sid not in roster]
    if gone:
        roster.update(db.execute(select(User.id, User.display_name).where(User.id.in_(gone))).all())
    rows = []
    for sid, name in roster.items():
        r = records.get(sid)
        rows.append(
            SheetRow(
                student_user_id=sid,
                display_name=name,
                status=r.status if r else None,
                late_minutes=r.late_minutes if r else None,
                note=r.note if r else None,
                recorded_at=r.updated_at if r else None,
                row_version=r.row_version if r else None,
            )
        )
    return SheetOut(
        teacher_assignment_id=ta.id,
        classroom_id=classroom.id,
        classroom_name=classroom.name,
        subject_name=subject,
        on_date=on,
        rows=rows,
    )


def record_sheet(
    db: Session, rec: Recorder, teacher_assignment_id: uuid.UUID, on: date, marks: Sequence[MarkIn]
) -> SheetOut:
    ta, _, subject = _lesson(db, rec, teacher_assignment_id)
    _check_day(rec, on)
    roster = _roster(db, ta)
    seen: set[uuid.UUID] = set()
    for m in marks:
        if m.student_user_id in seen:
            raise AppError(422, "validation_error", "A student is listed twice", {"field": "marks"})
        seen.add(m.student_user_id)
        if m.student_user_id not in roster:
            raise AppError(
                422, "validation_error", "Not a student of this class", {"field": "marks"}
            )
    # Lock the day's rows so two teachers saving at once cannot both insert.
    existing = {
        r.student_user_id: r
        for r in db.scalars(
            select(AttendanceRecord)
            .where(AttendanceRecord.teacher_assignment_id == ta.id, AttendanceRecord.on_date == on)
            .with_for_update()
        )
    }
    at = now()
    changed: list[AttendanceRecord] = []
    for m in marks:
        note = (m.note or "").strip() or None
        r = existing.get(m.student_user_id)
        if r is None:
            r = AttendanceRecord(
                tenant_id=rec.tenant_id,
                school_id=rec.school.id,
                teacher_assignment_id=ta.id,
                classroom_id=ta.classroom_id,
                teacher_user_id=ta.teacher_user_id,
                on_date=on,
                student_user_id=m.student_user_id,
                status=m.status,
                late_minutes=m.late_minutes,
                note=note,
                recorded_by_user_id=rec.user_id,
                updated_at=at,
                row_version=1,
            )
            db.add(r)
            old = None
        elif (r.status, r.late_minutes, r.note) == (m.status, m.late_minutes, note):
            continue
        else:
            old = r.status
            r.status, r.late_minutes, r.note = m.status, m.late_minutes, note
            r.recorded_by_user_id, r.updated_at = rec.user_id, at
            r.row_version += 1
        db.flush()
        audit.record(
            db,
            "attendance.marked" if old is None else "attendance.changed",
            "success",
            actor_user_id=rec.user_id,
            tenant_id=rec.tenant_id,
            target_type="attendance_record",
            target_id=r.id,
            details={
                "student_user_id": str(r.student_user_id),
                "on_date": on.isoformat(),
                "old_status": old or "",
                "new_status": r.status,
            },
        )
        changed.append(r)
    for r in changed:
        events.attendance_marked(db, r, subject, rec.school.timezone)
    return sheet(db, rec, ta.id, on)


def summary(
    db: Session, rec: Recorder, classroom_id: uuid.UUID, start: date, end: date
) -> list[SummaryRow]:
    if end < start or (end - start).days > 366:
        raise AppError(
            422, "validation_error", "Choose a range of at most a year", {"field": "end"}
        )
    conds = [
        AttendanceRecord.tenant_id == rec.tenant_id,
        AttendanceRecord.school_id == rec.school.id,
        AttendanceRecord.classroom_id == classroom_id,
        AttendanceRecord.on_date.between(start, end),
    ]
    if not rec.manager:
        conds.append(AttendanceRecord.teacher_user_id == rec.user_id)
    counts = {
        s: func.count(case((AttendanceRecord.status == s, 1)))
        for s in ("present", "absent", "late", "excused")
    }
    # Count per student first, then name and sort the few rows that come out: sorting every
    # record by name before grouping was most of the cost on a term of real data.
    per_student = (
        select(AttendanceRecord.student_user_id, *(c.label(k) for k, c in counts.items()))
        .where(*conds)
        .group_by(AttendanceRecord.student_user_id)
        .subquery()
    )
    rows = db.execute(
        select(
            per_student.c.student_user_id,
            User.display_name,
            *(per_student.c[k] for k in counts),
        )
        .join(User, User.id == per_student.c.student_user_id)
        .order_by(User.display_name, per_student.c.student_user_id)
    ).all()
    return [
        SummaryRow(
            student_user_id=r[0],
            display_name=r[1],
            present=r[2],
            absent=r[3],
            late=r[4],
            excused=r[5],
        )
        for r in rows
    ]


def student_records(
    db: Session, tenant_id: uuid.UUID, student_user_id: uuid.UUID, start: date, end: date
) -> list[RecordOut]:
    """What a student or their guardian sees: date, lesson and mark, never the teacher's note."""
    rows = db.execute(
        select(AttendanceRecord, Subject.name)
        .join(TeacherAssignment, TeacherAssignment.id == AttendanceRecord.teacher_assignment_id)
        .join(Subject, Subject.id == TeacherAssignment.subject_id)
        .where(
            AttendanceRecord.tenant_id == tenant_id,
            AttendanceRecord.student_user_id == student_user_id,
            AttendanceRecord.on_date.between(start, end),
            AttendanceRecord.status != "present",
        )
        .order_by(AttendanceRecord.on_date.desc(), Subject.name)
    ).all()
    return [
        RecordOut(
            on_date=r.on_date,
            subject_name=name,
            status=r.status,
            late_minutes=r.late_minutes,
        )
        for r, name in rows
    ]
