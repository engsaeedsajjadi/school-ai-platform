"""Parent portal (phase 8, ADR-0020).

Every child view starts from `child()`, which accepts only a child linked to the caller by an
active, verified relation within the caller's guardian scope (the same rule as /my-children);
any other student id answers 404, whether the student exists or not. Each read is audited.
The views reuse the student-side queries of each module with the child's id, read-only: a
guardian can see the work but never submit it, start an exam or join a class.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import AppError, forbidden, not_found
from school_api.modules.academics.models import Classroom, Enrollment, Subject, TeacherAssignment
from school_api.modules.assignments.models import (
    Assignment,
    AssignmentGroupMember,
    AssignmentStudent,
    Submission,
)
from school_api.modules.attendance.models import AttendanceRecord
from school_api.modules.audit import service as audit
from school_api.modules.exams.models import Exam, ExamAttempt
from school_api.modules.grading.models import Grade
from school_api.modules.identity.models import User
from school_api.modules.live.models import LiveParticipant, LiveSession
from school_api.modules.lms.models import ContentProgress
from school_api.modules.notifications import texts
from school_api.modules.notifications.models import Notification
from school_api.modules.notifications.service import Recipient, notify
from school_api.modules.portal.models import Conversation, ConversationMessage, GuardianLinkRequest
from school_api.modules.portal.schemas import (
    AlertOut,
    ChildLiveRow,
    ChildOverview,
    ConversationCreate,
    ConversationOut,
    GradeRow,
    LinkApprove,
    LinkRequestCreate,
    LinkRequestOut,
    LinkRequestReview,
    MessageOut,
    ProgressOut,
    ReportCard,
    ReportCardRow,
    TeacherOption,
)
from school_api.modules.profiles.models import StudentProfile
from school_api.modules.tenancy import service as tenancy
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import GuardianStudentRelation, Membership, School
from school_api.modules.tenancy.schemas import ChildOut

MAX_OPEN_REQUESTS = 5
MAX_OPEN_CONVERSATIONS = 20
HUNDRED = Decimal(100)


def now() -> datetime:
    return datetime.now(UTC)


def _names(db: Session, ids: list[uuid.UUID | None]) -> dict[uuid.UUID, str]:
    clean = [i for i in ids if i is not None]
    if not clean:
        return {}
    return dict(db.execute(select(User.id, User.display_name).where(User.id.in_(clean))).all())


# --- The child ------------------------------------------------------------------------------


def child(db: Session, access: TenantAccess, student_user_id: uuid.UUID, section: str) -> ChildOut:
    """The caller's linked child, or 404. Records that the guardian looked (D-63)."""
    found = next(
        (c for c in tenancy.my_children(db, access) if c.student_user_id == student_user_id), None
    )
    if found is None:
        raise not_found("child")
    audit.record(
        db,
        "guardian.child_viewed",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="user",
        target_id=student_user_id,
        details={"section": section},
    )
    return found


def _percent(score: Decimal, top: Decimal) -> Decimal | None:
    if top <= 0:
        return None
    return (score * HUNDRED / top).quantize(Decimal("0.1"))


def _missing_stmt(tenant_id: uuid.UUID, at: datetime):  # type: ignore[no-untyped-def]
    """Published or closed work whose last hand-in time has passed."""
    return select(Assignment).where(
        Assignment.tenant_id == tenant_id,
        Assignment.status.in_(("published", "closed")),
        Assignment.due_at < at,
        or_(Assignment.late_until.is_(None), Assignment.late_until < at),
        Assignment.due_at > at - timedelta(days=60),
    )


def _handed_in(db: Session, a: Assignment) -> set[uuid.UUID]:
    if a.kind == "group":
        return set(
            db.scalars(
                select(AssignmentGroupMember.student_user_id)
                .join(Submission, Submission.group_id == AssignmentGroupMember.group_id)
                .where(Submission.assignment_id == a.id)
            ).all()
        )
    return {
        s
        for s in db.scalars(
            select(Submission.student_user_id).where(Submission.assignment_id == a.id)
        )
        if s is not None
    }


def missing_work_counts(
    db: Session, tenant_id: uuid.UUID, school_id: uuid.UUID
) -> dict[uuid.UUID, int]:
    """Per student: work set for them, past its last hand-in time, never handed in."""
    from school_api.modules.assignments.service import recipients

    counts: dict[uuid.UUID, int] = defaultdict(int)
    for a in db.scalars(_missing_stmt(tenant_id, now()).where(Assignment.school_id == school_id)):
        for student in recipients(db, a) - _handed_in(db, a):
            counts[student] += 1
    return dict(counts)


def _missing_for(db: Session, tenant_id: uuid.UUID, student: uuid.UUID) -> int:
    n = 0
    stmt = _missing_stmt(tenant_id, now()).where(
        Assignment.classroom_id.in_(
            select(Enrollment.classroom_id).where(
                Enrollment.student_user_id == student, Enrollment.status == "active"
            )
        ),
        or_(
            Assignment.audience == "class",
            Assignment.id.in_(
                select(AssignmentStudent.assignment_id).where(
                    AssignmentStudent.student_user_id == student
                )
            ),
        ),
    )
    for a in db.scalars(stmt):
        if student not in _handed_in(db, a):
            n += 1
    return n


def _attendance_counts(
    db: Session, tenant_id: uuid.UUID, student: uuid.UUID, since: date
) -> dict[str, int]:
    rows = db.execute(
        select(AttendanceRecord.status, func.count())
        .where(
            AttendanceRecord.tenant_id == tenant_id,
            AttendanceRecord.student_user_id == student,
            AttendanceRecord.on_date >= since,
        )
        .group_by(AttendanceRecord.status)
    ).all()
    return {s: int(c) for s, c in rows}


def grade_rows(db: Session, access: TenantAccess, student: uuid.UUID) -> list[GradeRow]:
    """Grades of handed-in work and exam scores the student can already see."""
    from school_api.modules.exams.service import _counted, results_visible

    tid = access.tenant.id
    rows: list[GradeRow] = []
    graded = db.execute(
        select(Grade, Assignment.title, Subject.name)
        .join(Assignment, Assignment.id == Grade.assignment_id)
        .join(TeacherAssignment, TeacherAssignment.id == Assignment.teacher_assignment_id)
        .join(Subject, Subject.id == TeacherAssignment.subject_id)
        # The same rule as the student's own page: a score shows once the work is graded,
        # not while it is back with the student.
        .join(Submission, Submission.id == Grade.submission_id)
        .where(
            Grade.tenant_id == tid,
            Grade.student_user_id == student,
            Submission.status == "graded",
        )
    ).all()
    for g, title, subject in graded:
        rows.append(
            GradeRow(
                source="assignment",
                title=title,
                subject_name=subject,
                score=g.score,
                max_score=g.max_score,
                graded_at=g.graded_at,
            )
        )
    at = now()
    exams = db.execute(
        select(Exam, Subject.name)
        .join(TeacherAssignment, TeacherAssignment.id == Exam.teacher_assignment_id)
        .join(Subject, Subject.id == TeacherAssignment.subject_id)
        .where(
            Exam.tenant_id == tid,
            Exam.id.in_(select(ExamAttempt.exam_id).where(ExamAttempt.student_user_id == student)),
        )
    ).all()
    for e, subject in exams:
        attempts = db.scalars(
            select(ExamAttempt).where(
                ExamAttempt.exam_id == e.id, ExamAttempt.student_user_id == student
            )
        ).all()
        visible = [a for a in attempts if results_visible(e, a, at)]
        counted = _counted(visible, e.attempt_policy).get(student)
        if counted is not None and counted.score is not None:
            rows.append(
                GradeRow(
                    source="exam",
                    title=e.title,
                    subject_name=subject,
                    score=counted.score,
                    max_score=counted.max_score,
                    graded_at=counted.submitted_at or counted.started_at,
                )
            )
    rows.sort(key=lambda r: r.graded_at, reverse=True)
    return rows


def report_card(rows: list[GradeRow]) -> ReportCard:
    by_subject: dict[str, list[Decimal]] = defaultdict(list)
    for r in rows:
        p = _percent(r.score, r.max_score)
        if p is not None:
            by_subject[r.subject_name].append(p)
    out = [
        ReportCardRow(
            subject_name=s,
            items=len(ps),
            average_percent=(sum(ps, Decimal(0)) / len(ps)).quantize(Decimal("0.1")),
        )
        for s, ps in sorted(by_subject.items())
    ]
    every = [p for ps in by_subject.values() for p in ps]
    overall = (sum(every, Decimal(0)) / len(every)).quantize(Decimal("0.1")) if every else None
    return ReportCard(rows=out, overall_percent=overall)


def live_rows(db: Session, tenant_id: uuid.UUID, student: uuid.UUID) -> list[ChildLiveRow]:
    classes = select(Enrollment.classroom_id).where(
        Enrollment.tenant_id == tenant_id,
        Enrollment.student_user_id == student,
        Enrollment.status == "active",
    )
    roster = select(LiveParticipant.session_id).where(
        LiveParticipant.user_id == student, LiveParticipant.status == "allowed"
    )
    rows = db.execute(
        select(LiveSession, Subject.name)
        .join(TeacherAssignment, TeacherAssignment.id == LiveSession.teacher_assignment_id)
        .join(Subject, Subject.id == TeacherAssignment.subject_id)
        .where(
            LiveSession.tenant_id == tenant_id,
            LiveSession.scheduled_start_at > now() - timedelta(days=30),
            (LiveSession.id.in_(roster))
            | (LiveSession.everyone_in_class.is_(True) & LiveSession.classroom_id.in_(classes)),
        )
        .order_by(LiveSession.scheduled_start_at.desc())
        .limit(100)
    ).all()
    seconds = dict(
        db.execute(
            select(LiveParticipant.session_id, LiveParticipant.attended_seconds).where(
                LiveParticipant.user_id == student,
                LiveParticipant.session_id.in_([s.id for s, _ in rows]),
            )
        ).all()
    )
    return [
        ChildLiveRow(
            id=s.id,
            title=s.title,
            subject_name=subject,
            status=s.status,
            scheduled_start_at=s.scheduled_start_at,
            scheduled_end_at=s.scheduled_end_at,
            attended_seconds=seconds.get(s.id) if s.status == "ended" else None,
        )
        for s, subject in rows
    ]


def progress(db: Session, tenant_id: uuid.UUID, student: uuid.UUID) -> ProgressOut:
    rows = db.execute(
        select(ContentProgress.completed_at.isnot(None), func.count())
        .where(ContentProgress.tenant_id == tenant_id, ContentProgress.user_id == student)
        .group_by(ContentProgress.completed_at.isnot(None))
    ).all()
    done = {bool(k): int(c) for k, c in rows}
    return ProgressOut(completed=done.get(True, 0), in_progress=done.get(False, 0))


def alerts(db: Session, access: TenantAccess, student: uuid.UUID) -> list[AlertOut]:
    rows = db.scalars(
        select(Notification)
        .where(
            Notification.tenant_id == access.tenant.id,
            Notification.user_id == access.principal.user.id,
            Notification.category == "academic_alert",
            Notification.data["student_user_id"].astext == str(student),
        )
        .order_by(Notification.created_at.desc())
        .limit(50)
    ).all()
    return [AlertOut(id=n.id, title=n.title, body=n.body, created_at=n.created_at) for n in rows]


def week_summary(db: Session, school: School, student: uuid.UUID) -> dict[str, int]:
    at = now()
    since = at - timedelta(days=7)
    grades = int(
        db.scalar(
            select(func.count())
            .select_from(Grade)
            .join(Submission, Submission.id == Grade.submission_id)
            .where(
                Grade.student_user_id == student,
                Grade.graded_at > since,
                Submission.status == "graded",
            )
        )
        or 0
    )
    att = _attendance_counts(db, school.tenant_id, student, (since).date())
    classes = select(Enrollment.classroom_id).where(
        Enrollment.student_user_id == student, Enrollment.status == "active"
    )
    due = int(
        db.scalar(
            select(func.count())
            .select_from(Assignment)
            .where(
                Assignment.status == "published",
                Assignment.classroom_id.in_(classes),
                Assignment.due_at.between(at, at + timedelta(days=7)),
            )
        )
        or 0
    )
    exams = int(
        db.scalar(
            select(func.count())
            .select_from(Exam)
            .where(
                Exam.status == "published",
                Exam.classroom_id.in_(classes),
                Exam.opens_at.between(at, at + timedelta(days=7)),
            )
        )
        or 0
    )
    return {
        "grades": grades,
        "absences": att.get("absent", 0),
        "lates": att.get("late", 0),
        "due": due,
        "exams": exams,
    }


def overview(db: Session, access: TenantAccess, c: ChildOut) -> ChildOverview:
    from school_api.modules.assignments.service import my_assignments
    from school_api.modules.exams.service import my_exams

    tid, sid = access.tenant.id, c.student_user_id
    work = my_assignments(db, access, sid)
    open_work = sum(1 for w in work if w.status == "published" and w.work_status == "not_submitted")
    exams = my_exams(db, access, sid)
    att = _attendance_counts(db, tid, sid, (now() - timedelta(days=30)).date())
    grades = grade_rows(db, access, sid)
    card = report_card(grades)
    upcoming = [
        r.scheduled_start_at
        for r in live_rows(db, tid, sid)
        if r.status in ("scheduled", "live") and r.scheduled_end_at > now()
    ]
    classrooms = list(
        db.scalars(
            select(Classroom.name)
            .join(Enrollment, Enrollment.classroom_id == Classroom.id)
            .where(Enrollment.student_user_id == sid, Enrollment.status == "active")
        ).all()
    )
    return ChildOverview(
        student_user_id=sid,
        display_name=c.display_name,
        relationship=c.relationship,
        school_ids=c.school_ids,
        classroom_names=classrooms,
        assignments_open=open_work,
        assignments_missing=_missing_for(db, tid, sid),
        absences_30d=att.get("absent", 0),
        lates_30d=att.get("late", 0),
        exams_upcoming=sum(1 for e in exams if e.state in ("upcoming", "open")),
        next_live_at=min(upcoming) if upcoming else None,
        average_percent=card.overall_percent,
        alerts=len(alerts(db, access, sid)),
    )


# --- Link requests --------------------------------------------------------------------------


def _is_guardian(access: TenantAccess) -> None:
    if Permission.GUARDIAN_CHILDREN_READ not in access.permissions:
        raise forbidden()


def _request_out(r: GuardianLinkRequest, school_name: str) -> LinkRequestOut:
    return LinkRequestOut(
        id=r.id,
        school_id=r.school_id,
        school_name=school_name,
        student_number=r.student_number,
        relationship=r.relationship,
        status=r.status,
        created_at=r.created_at,
        decided_at=r.decided_at,
        decision_reason=r.decision_reason,
    )


def create_link_request(
    db: Session, access: TenantAccess, body: LinkRequestCreate
) -> LinkRequestOut:
    """Always the same answer for a school in the tenant, whether or not the student exists."""
    _is_guardian(access)
    tid, me = access.tenant.id, access.principal.user.id
    school = db.scalar(
        select(School).where(
            School.tenant_id == tid, School.id == body.school_id, School.status == "active"
        )
    )
    if school is None:
        raise not_found("school")
    scope = access.scope_for(Permission.GUARDIAN_CHILDREN_READ)
    if scope is not None and school.id not in scope:
        raise not_found("school")
    open_requests = db.scalars(
        select(GuardianLinkRequest).where(
            GuardianLinkRequest.tenant_id == tid,
            GuardianLinkRequest.guardian_user_id == me,
            GuardianLinkRequest.status == "pending",
        )
    ).all()
    same = next((r for r in open_requests if r.student_number == body.student_number), None)
    if same is not None:
        return _request_out(same, school.name)
    if len(open_requests) >= MAX_OPEN_REQUESTS:
        raise AppError(
            429, "too_many_requests", "Wait for the school to answer your open requests first"
        )
    r = GuardianLinkRequest(
        tenant_id=tid,
        school_id=school.id,
        guardian_user_id=me,
        student_number=body.student_number,
        student_birth_date=body.student_birth_date,
        relationship=body.relationship,
        note=body.note,
        status="pending",
    )
    db.add(r)
    db.flush()
    audit.record(
        db,
        "guardian_link.requested",
        "success",
        actor_user_id=me,
        tenant_id=tid,
        target_type="guardian_link_request",
        target_id=r.id,
    )
    return _request_out(r, school.name)


def my_link_requests(db: Session, access: TenantAccess) -> list[LinkRequestOut]:
    rows = db.execute(
        select(GuardianLinkRequest, School.name)
        .join(School, School.id == GuardianLinkRequest.school_id)
        .where(
            GuardianLinkRequest.tenant_id == access.tenant.id,
            GuardianLinkRequest.guardian_user_id == access.principal.user.id,
        )
        .order_by(GuardianLinkRequest.created_at.desc())
    ).all()
    return [_request_out(r, name) for r, name in rows]


def withdraw_link_request(
    db: Session, access: TenantAccess, request_id: uuid.UUID
) -> LinkRequestOut:
    r = db.scalar(
        select(GuardianLinkRequest)
        .where(
            GuardianLinkRequest.tenant_id == access.tenant.id,
            GuardianLinkRequest.guardian_user_id == access.principal.user.id,
            GuardianLinkRequest.id == request_id,
        )
        .with_for_update()
    )
    if r is None:
        raise not_found("request")
    if r.status != "pending":
        raise AppError(409, "conflict", "This request was already answered")
    r.status, r.decided_at = "withdrawn", now()
    school = db.get(School, r.school_id)
    return _request_out(r, school.name if school else "")


def _reviewer(db: Session, access: TenantAccess, school_id: uuid.UUID) -> School:
    if Permission.TENANT_GUARDIANS_MANAGE not in access.permissions:
        raise forbidden()
    school = db.scalar(
        select(School).where(School.tenant_id == access.tenant.id, School.id == school_id)
    )
    if school is None or not access.has_in_school(Permission.TENANT_GUARDIANS_MANAGE, school.id):
        raise not_found("school")
    return school


def _match(db: Session, r: GuardianLinkRequest) -> tuple[uuid.UUID, str] | None:
    """The active student of the request's school with that number and date of birth."""
    row = db.execute(
        select(User.id, User.display_name)
        .join(StudentProfile, StudentProfile.user_id == User.id)
        .join(
            Membership,
            (Membership.user_id == User.id) & (Membership.tenant_id == StudentProfile.tenant_id),
        )
        .where(
            StudentProfile.tenant_id == r.tenant_id,
            StudentProfile.student_number == r.student_number,
            StudentProfile.birth_date == r.student_birth_date,
            Membership.role == "student",
            Membership.status == "active",
            Membership.school_id == r.school_id,
        )
    ).first()
    return (row[0], row[1]) if row else None


def link_requests(
    db: Session, access: TenantAccess, school_id: uuid.UUID, status: str | None
) -> list[LinkRequestReview]:
    school = _reviewer(db, access, school_id)
    q = (
        select(GuardianLinkRequest, User)
        .join(User, User.id == GuardianLinkRequest.guardian_user_id)
        .where(
            GuardianLinkRequest.tenant_id == access.tenant.id,
            GuardianLinkRequest.school_id == school.id,
        )
    )
    if status:
        q = q.where(GuardianLinkRequest.status == status)
    out = []
    for r, guardian in db.execute(q.order_by(GuardianLinkRequest.created_at.desc()).limit(500)):
        m = _match(db, r) if r.status == "pending" else None
        linked = False
        if m is not None:
            linked = (
                db.scalar(
                    select(GuardianStudentRelation.id).where(
                        GuardianStudentRelation.tenant_id == r.tenant_id,
                        GuardianStudentRelation.guardian_user_id == r.guardian_user_id,
                        GuardianStudentRelation.student_user_id == m[0],
                        GuardianStudentRelation.status == "active",
                    )
                )
                is not None
            )
        out.append(
            LinkRequestReview(
                id=r.id,
                guardian_user_id=guardian.id,
                guardian_name=guardian.display_name,
                guardian_email=guardian.email,
                student_number=r.student_number,
                student_birth_date=r.student_birth_date,
                relationship=r.relationship,
                note=r.note,
                status=r.status,
                created_at=r.created_at,
                decided_at=r.decided_at,
                decision_reason=r.decision_reason,
                matched_student_user_id=m[0] if m else None,
                matched_student_name=m[1] if m else None,
                already_linked=linked,
            )
        )
    return out


def _pending(
    db: Session, access: TenantAccess, school: School, request_id: uuid.UUID
) -> GuardianLinkRequest:
    r = db.scalar(
        select(GuardianLinkRequest)
        .where(
            GuardianLinkRequest.tenant_id == access.tenant.id,
            GuardianLinkRequest.school_id == school.id,
            GuardianLinkRequest.id == request_id,
        )
        .with_for_update()
    )
    if r is None:
        raise not_found("request")
    if r.status != "pending":
        raise AppError(409, "conflict", "This request was already answered")
    return r


def _tell_guardian(db: Session, r: GuardianLinkRequest, key: str, student: str = "") -> None:
    notify(
        db,
        tenant_id=r.tenant_id,
        school_id=r.school_id,
        category="guardian_link",
        recipients=[Recipient(r.guardian_user_id)],
        params=lambda loc: {"result": texts.phrase(key, loc, student=student)},
        link=f"/t/{r.tenant_id}#children",
        dedup_key=f"guardian_link:{r.id}",
    )


def approve_link_request(
    db: Session,
    access: TenantAccess,
    school_id: uuid.UUID,
    request_id: uuid.UUID,
    body: LinkApprove,
) -> LinkRequestReview:
    school = _reviewer(db, access, school_id)
    r = _pending(db, access, school, request_id)
    m = _match(db, r)
    if m is None:
        raise AppError(
            409,
            "no_match",
            "No active student of this school has this number and date of birth",
        )
    if (
        db.scalar(
            select(Membership.id).where(
                Membership.tenant_id == r.tenant_id,
                Membership.user_id == r.guardian_user_id,
                Membership.role == "parent_guardian",
                Membership.status == "active",
            )
        )
        is None
    ):
        raise AppError(409, "conflict", "The requester no longer has a guardian account here")
    me, at = access.principal.user.id, now()
    relation = db.scalar(
        select(GuardianStudentRelation)
        .where(
            GuardianStudentRelation.tenant_id == r.tenant_id,
            GuardianStudentRelation.guardian_user_id == r.guardian_user_id,
            GuardianStudentRelation.student_user_id == m[0],
            GuardianStudentRelation.status.in_(("pending", "active")),
        )
        .with_for_update()
    )
    if relation is None:
        relation = GuardianStudentRelation(
            tenant_id=r.tenant_id,
            guardian_user_id=r.guardian_user_id,
            student_user_id=m[0],
            relationship=r.relationship,
            created_by_user_id=me,
        )
        db.add(relation)
    if relation.status != "active":
        relation.status = "active"
        relation.verified_at, relation.verified_by_user_id = at, me
        relation.verification_method, relation.verification_note = body.method, body.note
    db.flush()
    r.status, r.decided_at, r.decided_by_user_id = "approved", at, me
    r.relation_id = relation.id
    audit.record(
        db,
        "guardian_link.approved",
        "success",
        actor_user_id=me,
        tenant_id=r.tenant_id,
        target_type="guardian_link_request",
        target_id=r.id,
        details={"relation_id": str(relation.id), "method": body.method},
    )
    _tell_guardian(db, r, "link_approved", m[1])
    return next(x for x in link_requests(db, access, school.id, None) if x.id == r.id)


def reject_link_request(
    db: Session, access: TenantAccess, school_id: uuid.UUID, request_id: uuid.UUID, reason: str
) -> LinkRequestReview:
    school = _reviewer(db, access, school_id)
    r = _pending(db, access, school, request_id)
    me = access.principal.user.id
    r.status, r.decided_at, r.decided_by_user_id, r.decision_reason = "rejected", now(), me, reason
    audit.record(
        db,
        "guardian_link.rejected",
        "success",
        actor_user_id=me,
        tenant_id=r.tenant_id,
        target_type="guardian_link_request",
        target_id=r.id,
    )
    _tell_guardian(db, r, "link_rejected")
    return next(x for x in link_requests(db, access, school.id, None) if x.id == r.id)


# --- Conversations ------------------------------------------------------------------------


def child_teachers(db: Session, tenant_id: uuid.UUID, student: uuid.UUID) -> list[TeacherOption]:
    rows = db.execute(
        select(TeacherAssignment.teacher_user_id, User.display_name, Subject.name)
        .join(User, User.id == TeacherAssignment.teacher_user_id)
        .join(Subject, Subject.id == TeacherAssignment.subject_id)
        .where(
            TeacherAssignment.tenant_id == tenant_id,
            TeacherAssignment.classroom_id.in_(
                select(Enrollment.classroom_id).where(
                    Enrollment.student_user_id == student, Enrollment.status == "active"
                )
            ),
        )
        .order_by(Subject.name)
    ).all()
    return [TeacherOption(teacher_user_id=t, display_name=n, subject_name=s) for t, n, s in rows]


@dataclass(frozen=True)
class Side:
    conversation: Conversation
    side: Literal["guardian", "staff"]


def _side(
    db: Session, access: TenantAccess, conversation_id: uuid.UUID, *, lock: bool = False
) -> Side:
    q = select(Conversation).where(
        Conversation.tenant_id == access.tenant.id, Conversation.id == conversation_id
    )
    if lock:
        q = q.with_for_update()
    c = db.scalar(q)
    me = access.principal.user.id
    if c is not None:
        if c.guardian_user_id == me:
            # Only while the relation still stands: a revoked guardian loses the thread too.
            if any(x.student_user_id == c.student_user_id for x in tenancy.my_children(db, access)):
                return Side(c, "guardian")
        elif c.teacher_user_id == me or access.has_in_school(
            Permission.NOTIFICATIONS_MANAGE, c.school_id
        ):
            return Side(c, "staff")
    raise not_found("conversation")


def _conversation_out(db: Session, side: Side) -> ConversationOut:
    c = side.conversation
    names = _names(db, [c.student_user_id, c.guardian_user_id, c.teacher_user_id])
    read = c.guardian_read_at if side.side == "guardian" else c.staff_read_at
    return ConversationOut(
        id=c.id,
        school_id=c.school_id,
        student_user_id=c.student_user_id,
        student_name=names.get(c.student_user_id, ""),
        guardian_user_id=c.guardian_user_id,
        guardian_name=names.get(c.guardian_user_id, ""),
        teacher_user_id=c.teacher_user_id,
        teacher_name=names.get(c.teacher_user_id) if c.teacher_user_id else None,
        subject=c.subject,
        status=c.status,
        last_message_at=c.last_message_at,
        unread=read is None or read < c.last_message_at,
        my_side=side.side,
    )


def _school_of_child(db: Session, access: TenantAccess, c: ChildOut) -> uuid.UUID:
    return c.school_ids[0]


def _office(db: Session, tenant_id: uuid.UUID, school_id: uuid.UUID) -> list[uuid.UUID]:
    """Staff who read the school's conversations: academic admins of the school or tenant."""
    from school_api.core.authz import tenant_permissions

    out = []
    for m in db.scalars(
        select(Membership).where(
            Membership.tenant_id == tenant_id,
            Membership.status == "active",
            (Membership.school_id == school_id) | Membership.school_id.is_(None),
        )
    ):
        if Permission.NOTIFICATIONS_MANAGE in tenant_permissions([m.role]):
            out.append(m.user_id)
    return list(dict.fromkeys(out))


def _notify_other_side(db: Session, side: Side, sender_name: str, body: str) -> None:
    c = side.conversation
    if side.side == "guardian":
        targets = (
            [c.teacher_user_id] if c.teacher_user_id else _office(db, c.tenant_id, c.school_id)
        )
    else:
        targets = [c.guardian_user_id]
    notify(
        db,
        tenant_id=c.tenant_id,
        school_id=c.school_id,
        category="conversation",
        recipients=[Recipient(t) for t in targets if t],
        params={"subject": c.subject, "sender": sender_name, "body": body[:300]},
        link=f"/t/{c.tenant_id}#conversations",
    )


def start_conversation(
    db: Session, access: TenantAccess, student: uuid.UUID, body: ConversationCreate
) -> ConversationOut:
    c_child = child(db, access, student, "conversation")
    tid, me = access.tenant.id, access.principal.user.id
    if body.teacher_user_id is not None and body.teacher_user_id not in {
        t.teacher_user_id for t in child_teachers(db, tid, student)
    }:
        raise AppError(
            422, "validation_error", "Not a teacher of this child", {"field": "teacher_user_id"}
        )
    open_count = db.scalar(
        select(func.count())
        .select_from(Conversation)
        .where(
            Conversation.tenant_id == tid,
            Conversation.guardian_user_id == me,
            Conversation.status == "open",
        )
    )
    if int(open_count or 0) >= MAX_OPEN_CONVERSATIONS:
        raise AppError(429, "too_many_requests", "Close an old conversation first")
    at = now()
    c = Conversation(
        tenant_id=tid,
        school_id=_school_of_child(db, access, c_child),
        student_user_id=student,
        guardian_user_id=me,
        teacher_user_id=body.teacher_user_id,
        subject=body.subject,
        status="open",
        last_message_at=at,
        guardian_read_at=at,
    )
    db.add(c)
    db.flush()
    db.add(
        ConversationMessage(
            tenant_id=tid,
            school_id=c.school_id,
            conversation_id=c.id,
            sender_user_id=me,
            body=body.body,
        )
    )
    db.flush()
    side = Side(c, "guardian")
    _notify_other_side(db, side, access.principal.user.display_name, body.body)
    return _conversation_out(db, side)


def my_conversations(db: Session, access: TenantAccess) -> list[ConversationOut]:
    me = access.principal.user.id
    manage = access.scope_for(Permission.NOTIFICATIONS_MANAGE)
    has_manage = Permission.NOTIFICATIONS_MANAGE in access.permissions
    cond = (Conversation.guardian_user_id == me) | (Conversation.teacher_user_id == me)
    if has_manage:
        cond = cond | (
            Conversation.school_id.in_(manage)
            if manage is not None
            else Conversation.id.isnot(None)
        )
    rows = db.scalars(
        select(Conversation)
        .where(Conversation.tenant_id == access.tenant.id, cond)
        .order_by(Conversation.last_message_at.desc())
        .limit(200)
    ).all()
    out = []
    children = {c.student_user_id for c in tenancy.my_children(db, access)}
    for c in rows:
        if c.guardian_user_id == me:
            if c.student_user_id in children:
                out.append(_conversation_out(db, Side(c, "guardian")))
        else:
            out.append(_conversation_out(db, Side(c, "staff")))
    return out


def messages(db: Session, access: TenantAccess, conversation_id: uuid.UUID) -> list[MessageOut]:
    side = _side(db, access, conversation_id)
    c, me = side.conversation, access.principal.user.id
    rows = db.scalars(
        select(ConversationMessage)
        .where(ConversationMessage.conversation_id == c.id)
        .order_by(ConversationMessage.created_at)
        .limit(1000)
    ).all()
    names = _names(db, [r.sender_user_id for r in rows])
    if side.side == "guardian":
        c.guardian_read_at = now()
    else:
        c.staff_read_at = now()
        audit.record(
            db,
            "conversation.read",
            "success",
            actor_user_id=me,
            tenant_id=c.tenant_id,
            target_type="conversation",
            target_id=c.id,
        )
    return [
        MessageOut(
            id=r.id,
            sender_user_id=r.sender_user_id,
            sender_name=names.get(r.sender_user_id, ""),
            mine=r.sender_user_id == me,
            body=r.body,
            created_at=r.created_at,
        )
        for r in rows
    ]


def post_message(
    db: Session, access: TenantAccess, conversation_id: uuid.UUID, body: str
) -> MessageOut:
    side = _side(db, access, conversation_id, lock=True)
    c, me = side.conversation, access.principal.user.id
    if c.status != "open":
        raise AppError(409, "conflict", "This conversation is closed")
    m = ConversationMessage(
        tenant_id=c.tenant_id,
        school_id=c.school_id,
        conversation_id=c.id,
        sender_user_id=me,
        body=body,
    )
    db.add(m)
    at = now()
    c.last_message_at = at
    if side.side == "guardian":
        c.guardian_read_at = at
    else:
        c.staff_read_at = at
    db.flush()
    _notify_other_side(db, side, access.principal.user.display_name, body)
    return MessageOut(
        id=m.id,
        sender_user_id=me,
        sender_name=access.principal.user.display_name,
        mine=True,
        body=m.body,
        created_at=m.created_at,
    )


def close_conversation(
    db: Session, access: TenantAccess, conversation_id: uuid.UUID
) -> ConversationOut:
    side = _side(db, access, conversation_id, lock=True)
    side.conversation.status = "closed"
    return _conversation_out(db, side)
