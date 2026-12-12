"""Educational events that notify people (ADR-0020).

Each hook runs inside the transaction of the change it reports, so a notification exists only
if the change was committed, and the queued deliveries go with it. The periodic sweep covers
what no request triggers: deadlines coming up, results that became visible when an exam closed,
learning alerts and the weekly report. Every sweep notification has a dedup key, so running the
sweep twice (two workers, a retry, the CLI by hand) never notifies twice.
"""

import logging
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from school_api.core.config import Settings, get_settings
from school_api.db.context import set_tenant
from school_api.modules.academics.models import Enrollment, Subject, TeacherAssignment
from school_api.modules.identity.models import User
from school_api.modules.notifications import texts
from school_api.modules.notifications.service import Recipient, notify
from school_api.modules.tenancy.models import GuardianStudentRelation, Membership, School, Tenant

logger = logging.getLogger("school_api.notifications")

# Fixed key for pg_try_advisory_xact_lock: one sweep at a time across all workers.
_SWEEP_LOCK_KEY = 0x5C4007_0008


def now() -> datetime:
    return datetime.now(UTC)


def _week_key(at: date) -> str:
    year, week, _ = at.isocalendar()
    return f"{year}-W{week:02d}"


# --- Who hears about a student ------------------------------------------------------------


def guardians_of(
    db: Session, tenant_id: uuid.UUID, students: Iterable[uuid.UUID], school_id: uuid.UUID | None
) -> dict[uuid.UUID, list[uuid.UUID]]:
    """Active, verified guardians of each student who still hold a guardian membership that
    covers the school (a membership tied to another school does not)."""
    ids = list(students)
    if not ids:
        return {}
    rows = db.execute(
        select(GuardianStudentRelation.student_user_id, GuardianStudentRelation.guardian_user_id)
        .join(
            Membership,
            (Membership.user_id == GuardianStudentRelation.guardian_user_id)
            & (Membership.tenant_id == GuardianStudentRelation.tenant_id),
        )
        .where(
            GuardianStudentRelation.tenant_id == tenant_id,
            GuardianStudentRelation.student_user_id.in_(ids),
            GuardianStudentRelation.status == "active",
            Membership.role == "parent_guardian",
            Membership.status == "active",
            (Membership.school_id.is_(None))
            | (Membership.school_id == school_id if school_id else text("true")),
        )
        .distinct()
    ).all()
    out: dict[uuid.UUID, list[uuid.UUID]] = {}
    for student, guardian in rows:
        out.setdefault(student, []).append(guardian)
    return out


def audience(
    db: Session,
    tenant_id: uuid.UUID,
    students: Iterable[uuid.UUID],
    school_id: uuid.UUID | None,
    *,
    to_students: bool = True,
    to_guardians: bool = True,
) -> list[Recipient]:
    ids = list(dict.fromkeys(students))
    names = (
        dict(db.execute(select(User.id, User.display_name).where(User.id.in_(ids))).all())
        if ids
        else {}
    )
    out: list[Recipient] = []
    if to_students:
        out += [Recipient(s, "", s) for s in ids]
    if to_guardians:
        for student, guardians in guardians_of(db, tenant_id, ids, school_id).items():
            out += [Recipient(g, names.get(student, ""), student) for g in guardians]
    return out


@dataclass(frozen=True)
class Context:
    tenant_id: uuid.UUID
    school: School
    subject: str


def context(db: Session, teacher_assignment_id: uuid.UUID) -> Context:
    ta, subject, school = db.execute(
        select(TeacherAssignment, Subject.name, School)
        .join(Subject, Subject.id == TeacherAssignment.subject_id)
        .join(School, School.id == TeacherAssignment.school_id)
        .where(TeacherAssignment.id == teacher_assignment_id)
    ).one()
    return Context(ta.tenant_id, school, subject)


def _when(at: datetime, tz: str) -> Callable[[str], str]:
    return lambda locale: texts.fmt_date(at, locale, tz)


def _link(tenant_id: uuid.UUID, anchor: str) -> str:
    return f"/t/{tenant_id}#{anchor}"


# --- Hooks (called by the module that made the change) -------------------------------------


def assignment_published(db: Session, a: Any) -> None:
    from school_api.modules.assignments.service import recipients

    ctx = context(db, a.teacher_assignment_id)
    tz = ctx.school.timezone
    notify(
        db,
        tenant_id=a.tenant_id,
        school_id=a.school_id,
        category="assignment_new",
        recipients=audience(db, a.tenant_id, recipients(db, a), a.school_id),
        params=lambda loc: {
            "title": a.title,
            "subject": ctx.subject,
            "due": texts.fmt_date(a.due_at, loc, tz),
        },
        link=_link(a.tenant_id, "my-assignments"),
        dedup_key=f"assignment_new:{a.id}",
    )


def grades_recorded(db: Session, assignment: Any, grades: Iterable[Any]) -> None:
    ctx = context(db, assignment.teacher_assignment_id)
    changed: list[Any] = []
    for g in grades:
        score, top = g.score, g.max_score
        made = notify(
            db,
            tenant_id=g.tenant_id,
            school_id=g.school_id,
            category="grade_recorded",
            recipients=audience(db, g.tenant_id, [g.student_user_id], g.school_id),
            params=lambda loc, s=score, m=top: {
                "title": assignment.title,
                "subject": ctx.subject,
                "score": texts.fmt_number(_plain(s), loc),
                "max": texts.fmt_number(_plain(m), loc),
            },
            link=_link(g.tenant_id, "my-assignments"),
            # A changed grade is news again; the same grade written twice is not.
            dedup_key=f"grade:{g.id}:{_plain(score)}",
        )
        if made:
            changed.append(g)
    if changed and getattr(assignment, "unit_id", None) is not None:
        _relearn(
            db, assignment.tenant_id, assignment.school_id, [g.student_user_id for g in changed]
        )


def _relearn(
    db: Session, tenant_id: uuid.UUID, school_id: uuid.UUID, students: Iterable[uuid.UUID]
) -> None:
    """New graded evidence: ask the worker to rebuild these learners' adaptive picture."""
    from school_api.modules.adaptive.service import queue

    queue(db, tenant_id, school_id, students)


def _plain(value: Decimal) -> str:
    return format(value.normalize(), "f")


def exam_published(db: Session, e: Any) -> None:
    from school_api.modules.exams.service import _students

    ctx = context(db, e.teacher_assignment_id)
    tz = ctx.school.timezone
    notify(
        db,
        tenant_id=e.tenant_id,
        school_id=e.school_id,
        category="exam_new",
        recipients=audience(db, e.tenant_id, _students(db, e), e.school_id),
        params=lambda loc: {
            "title": e.title,
            "subject": ctx.subject,
            "opens": texts.fmt_date(e.opens_at, loc, tz),
            "closes": texts.fmt_date(e.closes_at, loc, tz),
        },
        link=_link(e.tenant_id, "my-exams"),
        dedup_key=f"exam_new:{e.id}",
    )


def exam_results_visible(db: Session, e: Any, attempts: Iterable[Any]) -> None:
    """Tell each student (and their guardians) whose graded attempt is now visible."""
    from school_api.modules.exams.service import results_visible

    at = now()
    students = [att.student_user_id for att in attempts if results_visible(e, att, at)]
    if not students:
        return
    ctx = context(db, e.teacher_assignment_id)
    newly: list[uuid.UUID] = []
    for student in dict.fromkeys(students):
        made = notify(
            db,
            tenant_id=e.tenant_id,
            school_id=e.school_id,
            category="exam_results",
            recipients=audience(db, e.tenant_id, [student], e.school_id),
            params={"title": e.title, "subject": ctx.subject},
            link=_link(e.tenant_id, "my-exams"),
            dedup_key=f"exam_results:{e.id}:{student}",
        )
        if made:
            newly.append(student)
    if newly and _has_units(db, e.id):
        _relearn(db, e.tenant_id, e.school_id, newly)


def _has_units(db: Session, exam_id: uuid.UUID) -> bool:
    from school_api.modules.exams.models import ExamQuestion

    return (
        db.scalar(
            select(ExamQuestion.id)
            .where(ExamQuestion.exam_id == exam_id, ExamQuestion.unit_id.is_not(None))
            .limit(1)
        )
        is not None
    )


def _live_students(db: Session, s: Any) -> set[uuid.UUID]:
    """The whole class, or the students chosen for the session (not removed)."""
    from school_api.modules.live.models import LiveParticipant
    from school_api.modules.live.service import _active_students

    if s.everyone_in_class:
        return _active_students(db, s)
    return set(
        db.scalars(
            select(LiveParticipant.user_id).where(
                LiveParticipant.session_id == s.id,
                LiveParticipant.role == "student",
                LiveParticipant.status == "allowed",
            )
        ).all()
    )


def live_created(db: Session, s: Any) -> None:
    ctx = context(db, s.teacher_assignment_id)
    notify(
        db,
        tenant_id=s.tenant_id,
        school_id=s.school_id,
        category="live_new",
        recipients=audience(db, s.tenant_id, _live_students(db, s), s.school_id),
        params=lambda loc: {
            "title": s.title,
            "subject": ctx.subject,
            "starts": texts.fmt_date(s.scheduled_start_at, loc, ctx.school.timezone),
        },
        link=_link(s.tenant_id, "my-live"),
        dedup_key=f"live_new:{s.id}",
    )


def live_rescheduled(db: Session, s: Any) -> None:
    ctx = context(db, s.teacher_assignment_id)
    tz = ctx.school.timezone
    notify(
        db,
        tenant_id=s.tenant_id,
        school_id=s.school_id,
        category="live_changed",
        recipients=audience(db, s.tenant_id, _live_students(db, s), s.school_id),
        params=lambda loc: {
            "title": s.title,
            "change": texts.phrase(
                "live_rescheduled", loc, starts=texts.fmt_date(s.scheduled_start_at, loc, tz)
            ),
        },
        link=_link(s.tenant_id, "my-live"),
        dedup_key=f"live_time:{s.id}:{s.scheduled_start_at.isoformat()}",
        urgent=s.scheduled_start_at - now() < timedelta(hours=24),
    )


def live_cancelled(db: Session, s: Any) -> None:
    notify(
        db,
        tenant_id=s.tenant_id,
        school_id=s.school_id,
        category="live_changed",
        recipients=audience(db, s.tenant_id, _live_students(db, s), s.school_id),
        params=lambda loc: {"title": s.title, "change": texts.phrase("live_cancelled", loc)},
        link=_link(s.tenant_id, "my-live"),
        dedup_key=f"live_cancel:{s.id}",
        urgent=True,
    )


def attendance_marked(db: Session, record: Any, subject: str, tz: str) -> None:
    if record.status not in ("absent", "late"):
        return
    category = "attendance_absent" if record.status == "absent" else "attendance_late"
    notify(
        db,
        tenant_id=record.tenant_id,
        school_id=record.school_id,
        category=category,
        recipients=audience(db, record.tenant_id, [record.student_user_id], record.school_id),
        params=lambda loc: {
            "subject": subject,
            "date": texts.fmt_day(record.on_date, loc),
            "minutes": texts.fmt_number(record.late_minutes or 0, loc),
        },
        link=_link(record.tenant_id, "children"),
        # Absent then corrected to late (or back) is a new fact; the same mark twice is not.
        dedup_key=f"attendance:{record.id}:{record.status}",
        urgent=record.status == "absent",
    )


# --- Periodic sweep -----------------------------------------------------------------------


def _due_soon(db: Session, settings: Settings, tenant_id: uuid.UUID) -> int:
    from school_api.modules.assignments.models import Assignment, Submission
    from school_api.modules.assignments.service import recipients

    at = now()
    rows = db.scalars(
        select(Assignment).where(
            Assignment.tenant_id == tenant_id,
            Assignment.status == "published",
            Assignment.due_at > at,
            Assignment.due_at <= at + timedelta(hours=settings.notify_due_soon_hours),
        )
    ).all()
    sent = 0
    for a in rows:
        handed_in = set(
            db.scalars(
                select(Submission.student_user_id).where(
                    Submission.assignment_id == a.id, Submission.student_user_id.isnot(None)
                )
            ).all()
        )
        if a.kind == "group":
            from school_api.modules.assignments.models import AssignmentGroupMember

            handed_in |= set(
                db.scalars(
                    select(AssignmentGroupMember.student_user_id)
                    .join(Submission, Submission.group_id == AssignmentGroupMember.group_id)
                    .where(Submission.assignment_id == a.id)
                ).all()
            )
        waiting = recipients(db, a) - handed_in
        if not waiting:
            continue
        ctx = context(db, a.teacher_assignment_id)
        tz = ctx.school.timezone
        sent += len(
            notify(
                db,
                tenant_id=tenant_id,
                school_id=a.school_id,
                category="assignment_due_soon",
                recipients=audience(db, tenant_id, waiting, a.school_id),
                params=lambda loc, a=a, ctx=ctx, tz=tz: {
                    "title": a.title,
                    "subject": ctx.subject,
                    "due": texts.fmt_date(a.due_at, loc, tz),
                },
                link=_link(tenant_id, "my-assignments"),
                dedup_key=f"due_soon:{a.id}",
                settings=settings,
            )
        )
    return sent


def _exam_results(db: Session, tenant_id: uuid.UUID) -> int:
    from school_api.modules.exams.models import Exam, ExamAttempt

    at = now()
    since = at - timedelta(days=30)
    exams = db.scalars(
        select(Exam).where(
            Exam.tenant_id == tenant_id,
            Exam.status.in_(("published", "closed")),
            Exam.opens_at > since - timedelta(days=60),
        )
    ).all()
    before = _count(db, tenant_id, "exam_results")
    for e in exams:
        attempts = db.scalars(
            select(ExamAttempt).where(
                ExamAttempt.exam_id == e.id,
                ExamAttempt.status == "graded",
                ExamAttempt.created_at > since - timedelta(days=60),
            )
        ).all()
        if attempts:
            exam_results_visible(db, e, attempts)
    return _count(db, tenant_id, "exam_results") - before


def _count(db: Session, tenant_id: uuid.UUID, category: str) -> int:
    from school_api.modules.notifications.models import Notification

    return int(
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.tenant_id == tenant_id, Notification.category == category)
        )
        or 0
    )


def _school_students(db: Session, school: School) -> list[uuid.UUID]:
    return list(
        db.scalars(
            select(Enrollment.student_user_id)
            .where(Enrollment.school_id == school.id, Enrollment.status == "active")
            .distinct()
        ).all()
    )


def _alerts(db: Session, settings: Settings, school: School) -> int:
    """Learning alerts (D-64): repeated absences and work past due. Facts, never a label."""
    from school_api.modules.attendance.models import AttendanceRecord

    today = datetime.now(ZoneInfo(school.timezone)).date()
    week = _week_key(today)
    absences = db.execute(
        select(AttendanceRecord.student_user_id, func.count())
        .where(
            AttendanceRecord.school_id == school.id,
            AttendanceRecord.status == "absent",
            AttendanceRecord.on_date > today - timedelta(days=14),
        )
        .group_by(AttendanceRecord.student_user_id)
        .having(func.count() >= 3)
    ).all()
    sent = 0
    for student, count in absences:
        sent += len(
            notify(
                db,
                tenant_id=school.tenant_id,
                school_id=school.id,
                category="academic_alert",
                recipients=audience(db, school.tenant_id, [student], school.id),
                params=lambda loc, c=count: {
                    "reason": texts.phrase("alert_absences", loc, count=texts.fmt_number(c, loc))
                },
                link=_link(school.tenant_id, "children"),
                dedup_key=f"alert_absences:{student}:{week}",
                settings=settings,
            )
        )
    from school_api.modules.portal.service import missing_work_counts

    for student, count in missing_work_counts(db, school.tenant_id, school.id).items():
        if count < 2:
            continue
        sent += len(
            notify(
                db,
                tenant_id=school.tenant_id,
                school_id=school.id,
                category="academic_alert",
                recipients=audience(db, school.tenant_id, [student], school.id),
                params=lambda loc, c=count: {
                    "reason": texts.phrase("alert_missing", loc, count=texts.fmt_number(c, loc))
                },
                link=_link(school.tenant_id, "children"),
                dedup_key=f"alert_missing:{student}:{week}",
                settings=settings,
            )
        )
    return sent


def _weekly(db: Session, settings: Settings, school: School) -> int:
    local = datetime.now(ZoneInfo(school.timezone))
    # Python: Monday=0. Settings use the Iranian week: Saturday=0 ... Friday=6.
    iran_weekday = (local.weekday() + 2) % 7
    if iran_weekday != settings.notify_weekly_report_weekday:
        return 0
    if local.hour < settings.notify_weekly_report_hour:
        return 0
    from school_api.modules.portal.service import week_summary

    week = _week_key(local.date())
    students = _school_students(db, school)
    sent = 0
    for student, guardians in guardians_of(db, school.tenant_id, students, school.id).items():
        summary = week_summary(db, school, student)
        name = db.scalar(select(User.display_name).where(User.id == student)) or ""
        sent += len(
            notify(
                db,
                tenant_id=school.tenant_id,
                school_id=school.id,
                category="weekly_report",
                recipients=[Recipient(g, name, student) for g in guardians],
                params=lambda loc, s=summary: {
                    "summary": texts.phrase(
                        "weekly_summary", loc, **{k: texts.fmt_number(v, loc) for k, v in s.items()}
                    )
                },
                link=_link(school.tenant_id, "children"),
                dedup_key=f"weekly:{student}:{week}",
                settings=settings,
            )
        )
    return sent


def sweep_tenant(db: Session, tenant_id: uuid.UUID, settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    set_tenant(db, tenant_id)
    sent = _due_soon(db, settings, tenant_id) + _exam_results(db, tenant_id)
    for school in db.scalars(
        select(School).where(School.tenant_id == tenant_id, School.status == "active")
    ):
        sent += _alerts(db, settings, school) + _weekly(db, settings, school)
        sent += _learning(db, school)
    return sent


def _learning(db: Session, school: School) -> int:
    """Adaptive learning: stale learners go to the worker; review reminders go out."""
    from school_api.modules.adaptive.service import sweep_school

    return sweep_school(db, school)


def sweep(make_session: sessionmaker[Session], settings: Settings | None = None) -> int | None:
    """One pass over every active tenant, each in its own transaction. Returns None when
    another worker holds the sweep."""
    settings = settings or get_settings()
    with make_session() as db, db.begin():
        if not db.scalar(text("SELECT pg_try_advisory_lock(:k)"), {"k": _SWEEP_LOCK_KEY}):
            return None
        try:
            tenant_ids = list(db.scalars(select(Tenant.id).where(Tenant.status == "active")))
            total = 0
            for tenant_id in tenant_ids:
                try:
                    with make_session() as tdb, tdb.begin():
                        total += sweep_tenant(tdb, tenant_id, settings)
                except Exception:  # one tenant's bad data must not stop the others
                    logger.exception(
                        "notification_sweep_error", extra={"tenant_id": str(tenant_id)}
                    )
            return total
        finally:
            db.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _SWEEP_LOCK_KEY})
