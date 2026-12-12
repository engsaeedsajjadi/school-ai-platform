import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from school_api.core.authz import Permission
from school_api.core.config import Settings
from school_api.core.crypto import decrypt, encrypt
from school_api.core.errors import AppError, forbidden, not_found
from school_api.modules.audit import service as audit
from school_api.modules.identity.models import User
from school_api.modules.safeguarding.models import CounselingNote, SafetyReport
from school_api.modules.safeguarding.schemas import (
    MyReportOut,
    NoteCreate,
    NoteOut,
    ReportCreate,
    ReportDecision,
    ReportOut,
)
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import GuardianStudentRelation, Membership, School

# More than this many open reports from one person at one school is refused (abuse guard).
MAX_OPEN_REPORTS = 10


def _school(db: Session, access: TenantAccess, school_id: uuid.UUID) -> School:
    school = db.get(School, school_id)
    if school is None or school.tenant_id != access.tenant.id:
        raise not_found("school")
    return school


def _member_of_school(db: Session, access: TenantAccess, school_id: uuid.UUID) -> bool:
    """A role covering the school, or a verified guardian of a student of that school."""
    if any(a.covers(school_id) for a in access.assignments):
        return True
    child_ids = select(GuardianStudentRelation.student_user_id).where(
        GuardianStudentRelation.tenant_id == access.tenant.id,
        GuardianStudentRelation.guardian_user_id == access.principal.user.id,
        GuardianStudentRelation.status == "active",
        GuardianStudentRelation.verified_at.is_not(None),
    )
    found = db.scalar(
        select(Membership.id).where(
            Membership.tenant_id == access.tenant.id,
            Membership.school_id == school_id,
            Membership.role == "student",
            Membership.status == "active",
            Membership.user_id.in_(child_ids),
        )
    )
    return found is not None


def _tenant_member(db: Session, tenant_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    return (
        db.scalar(
            select(Membership.id).where(
                Membership.tenant_id == tenant_id, Membership.user_id == user_id
            )
        )
        is not None
    )


def create_report(db: Session, access: TenantAccess, body: ReportCreate) -> MyReportOut:
    _school(db, access, body.school_id)
    if not _member_of_school(db, access, body.school_id):
        raise not_found("school")
    if body.subject_user_id is not None and not _tenant_member(
        db, access.tenant.id, body.subject_user_id
    ):
        raise AppError(422, "validation_error", "The person reported is not a member here")
    me = access.principal.user.id
    open_now = db.scalar(
        select(func.count(SafetyReport.id)).where(
            SafetyReport.tenant_id == access.tenant.id,
            SafetyReport.school_id == body.school_id,
            SafetyReport.reporter_user_id == me,
            SafetyReport.status.in_(("open", "in_review")),
        )
    )
    if (open_now or 0) >= MAX_OPEN_REPORTS:
        raise AppError(
            429,
            "too_many_open_reports",
            "You have many open reports at this school; the school will answer them first",
        )
    report = SafetyReport(
        tenant_id=access.tenant.id,
        school_id=body.school_id,
        reporter_user_id=me,
        subject_user_id=body.subject_user_id,
        category=body.category,
        context=body.context,
        context_ref=body.context_ref,
        description=body.description.strip(),
        status="open",
    )
    db.add(report)
    db.flush()
    # The audit row names the report, never its text.
    audit.record(
        db,
        "safeguarding.report_filed",
        "success",
        actor_user_id=me,
        tenant_id=access.tenant.id,
        target_type="safety_report",
        target_id=report.id,
        details={"school_id": str(body.school_id), "category": body.category},
    )
    return _mine(report)


def _mine(r: SafetyReport) -> MyReportOut:
    return MyReportOut(
        id=r.id,
        school_id=r.school_id,
        category=r.category,
        context=r.context,
        status=r.status,
        created_at=r.created_at,
        handled_at=r.handled_at,
    )


def my_reports(db: Session, access: TenantAccess) -> list[MyReportOut]:
    rows = db.scalars(
        select(SafetyReport)
        .where(
            SafetyReport.tenant_id == access.tenant.id,
            SafetyReport.reporter_user_id == access.principal.user.id,
        )
        .order_by(SafetyReport.created_at.desc())
        .limit(100)
    ).all()
    return [_mine(r) for r in rows]


def _require_staff(access: TenantAccess, school_id: uuid.UUID) -> None:
    if not access.has_in_school(Permission.SAFEGUARDING_MANAGE, school_id):
        raise forbidden()


def school_reports(
    db: Session, access: TenantAccess, school_id: uuid.UUID, status: str | None
) -> list[ReportOut]:
    _school(db, access, school_id)
    _require_staff(access, school_id)
    reporter, subject = aliased(User), aliased(User)
    stmt = (
        select(SafetyReport, reporter.display_name, subject.display_name)
        .join(reporter, reporter.id == SafetyReport.reporter_user_id)
        .outerjoin(subject, subject.id == SafetyReport.subject_user_id)
        .where(SafetyReport.tenant_id == access.tenant.id, SafetyReport.school_id == school_id)
        .order_by(SafetyReport.created_at.desc())
        .limit(200)
    )
    if status is not None:
        stmt = stmt.where(SafetyReport.status == status)
    rows = db.execute(stmt).all()
    audit.record(
        db,
        "safeguarding.reports_viewed",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="school",
        target_id=school_id,
        details={"count": len(rows)},
    )
    return [_full(r, rn, sn) for r, rn, sn in rows]


def _full(r: SafetyReport, reporter_name: str, subject_name: str | None) -> ReportOut:
    return ReportOut(
        **_mine(r).model_dump(),
        reporter_user_id=r.reporter_user_id,
        reporter_name=reporter_name,
        subject_user_id=r.subject_user_id,
        subject_name=subject_name,
        context_ref=r.context_ref,
        description=r.description,
        handled_by_user_id=r.handled_by_user_id,
        resolution=r.resolution,
    )


def decide(
    db: Session,
    access: TenantAccess,
    school_id: uuid.UUID,
    report_id: uuid.UUID,
    body: ReportDecision,
) -> ReportOut:
    _school(db, access, school_id)
    _require_staff(access, school_id)
    report = db.scalar(
        select(SafetyReport)
        .where(
            SafetyReport.id == report_id,
            SafetyReport.tenant_id == access.tenant.id,
            SafetyReport.school_id == school_id,
        )
        .with_for_update()
    )
    if report is None:
        raise not_found("report")
    if report.status in ("resolved", "dismissed"):
        raise AppError(409, "report_closed", "This report is already closed")
    if body.status in ("resolved", "dismissed") and not (body.resolution or "").strip():
        raise AppError(422, "validation_error", "Say what was done before closing the report")
    previous = report.status
    report.status = body.status
    report.handled_by_user_id = access.principal.user.id
    report.handled_at = datetime.now(UTC)
    if body.resolution is not None:
        report.resolution = body.resolution.strip() or None
    db.flush()
    audit.record(
        db,
        "safeguarding.report_decided",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="safety_report",
        target_id=report.id,
        details={"from": previous, "to": body.status},
    )
    reporter = db.get(User, report.reporter_user_id)
    subject = db.get(User, report.subject_user_id) if report.subject_user_id else None
    return _full(
        report, reporter.display_name if reporter else "", subject.display_name if subject else None
    )


# --- Counseling notes ------------------------------------------------------------------------


def _student_of_school(
    db: Session, tenant_id: uuid.UUID, school_id: uuid.UUID, user_id: uuid.UUID
) -> bool:
    return (
        db.scalar(
            select(Membership.id).where(
                Membership.tenant_id == tenant_id,
                Membership.school_id == school_id,
                Membership.user_id == user_id,
                Membership.role == "student",
            )
        )
        is not None
    )


def _require_counselor(
    db: Session, access: TenantAccess, school_id: uuid.UUID, student_user_id: uuid.UUID
) -> None:
    _school(db, access, school_id)
    if not access.has_in_school(Permission.COUNSELING_NOTES, school_id):
        raise forbidden()
    if not _student_of_school(db, access.tenant.id, school_id, student_user_id):
        raise not_found("student")


def _aad(tenant_id: uuid.UUID, student_user_id: uuid.UUID) -> str:
    return f"counseling_note:{tenant_id}:{student_user_id}"


def add_note(
    db: Session,
    settings: Settings,
    access: TenantAccess,
    school_id: uuid.UUID,
    student_user_id: uuid.UUID,
    body: NoteCreate,
) -> NoteOut:
    _require_counselor(db, access, school_id, student_user_id)
    note = CounselingNote(
        tenant_id=access.tenant.id,
        school_id=school_id,
        student_user_id=student_user_id,
        author_user_id=access.principal.user.id,
        body_encrypted=encrypt(
            settings, body.body.strip(), _aad(access.tenant.id, student_user_id)
        ),
        follow_up_on=body.follow_up_on,
    )
    db.add(note)
    db.flush()
    audit.record(
        db,
        "counseling.note_added",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="user",
        target_id=student_user_id,
        details={"note_id": str(note.id)},
    )
    return NoteOut(
        id=note.id,
        student_user_id=student_user_id,
        author_user_id=note.author_user_id,
        author_name=access.principal.user.display_name,
        body=body.body.strip(),
        follow_up_on=note.follow_up_on,
        created_at=note.created_at,
    )


def list_notes(
    db: Session,
    settings: Settings,
    access: TenantAccess,
    school_id: uuid.UUID,
    student_user_id: uuid.UUID,
) -> list[NoteOut]:
    _require_counselor(db, access, school_id, student_user_id)
    rows = db.execute(
        select(CounselingNote, User.display_name)
        .join(User, User.id == CounselingNote.author_user_id)
        .where(
            CounselingNote.tenant_id == access.tenant.id,
            CounselingNote.school_id == school_id,
            CounselingNote.student_user_id == student_user_id,
        )
        .order_by(CounselingNote.created_at.desc())
        .limit(200)
    ).all()
    audit.record(
        db,
        "counseling.notes_viewed",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="user",
        target_id=student_user_id,
        details={"count": len(rows)},
    )
    aad = _aad(access.tenant.id, student_user_id)
    return [
        NoteOut(
            id=n.id,
            student_user_id=n.student_user_id,
            author_user_id=n.author_user_id,
            author_name=name,
            body=decrypt(settings, n.body_encrypted, aad),
            follow_up_on=n.follow_up_on,
            created_at=n.created_at,
        )
        for n, name in rows
    ]
