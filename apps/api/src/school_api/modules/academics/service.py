"""Academic structure, enrollment and teaching assignments of one school.

Every function takes the school from the path and first checks that it is inside the caller's
scope for the permission in play: a school outside scope answers 404, the same as a school
that does not exist, so the API is no oracle for other schools' ids.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import AppError, forbidden, not_found
from school_api.modules.academics.models import (
    AcademicYear,
    Classroom,
    Enrollment,
    Field,
    GradeLevel,
    SchoolOwned,
    Subject,
    TeacherAssignment,
    Term,
)
from school_api.modules.academics.schemas import (
    AcademicYearCreate,
    ClassroomCreate,
    ClassroomOut,
    EnrollmentOut,
    FieldCreate,
    GradeLevelCreate,
    MyClassOut,
    SubjectCreate,
    TeacherAssignmentCreate,
    TeacherAssignmentOut,
    TermCreate,
)
from school_api.modules.identity.models import User
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import Membership, School


def _conflict(field: str, message: str) -> AppError:
    return AppError(409, "conflict", message, {"field": field})


def _invalid(message: str) -> AppError:
    return AppError(422, "validation_error", message)


def require_school(
    db: Session, access: TenantAccess, permission: Permission, school_id: uuid.UUID
) -> School:
    school = db.scalar(
        select(School).where(School.tenant_id == access.tenant.id, School.id == school_id)
    )
    if school is None or not access.has_in_school(permission, school_id):
        raise not_found("school")
    return school


def _get[T: SchoolOwned](
    db: Session,
    model: type[T],
    school: School,
    row_id: uuid.UUID,
    name: str,
    *,
    lock: bool = False,
) -> T:
    """Load a row of this school, or 404. lock=True takes a row lock (FOR UPDATE) and
    re-reads it, so a check made on it holds until this transaction ends."""
    query = select(model).where(
        model.tenant_id == school.tenant_id, model.school_id == school.id, model.id == row_id
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    row = db.scalar(query)
    if row is None:
        raise not_found(name)
    return row


def _add(db: Session, row: object, field: str, message: str) -> None:
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise _conflict(field, message) from None


def _active_member(db: Session, school: School, user_id: uuid.UUID, role: str) -> Membership | None:
    return db.scalar(
        select(Membership).where(
            Membership.tenant_id == school.tenant_id,
            Membership.school_id == school.id,
            Membership.user_id == user_id,
            Membership.role == role,
            Membership.status == "active",
        )
    )


# --- Academic years and terms ---------------------------------------------------------------


def list_years(db: Session, school: School) -> list[AcademicYear]:
    return list(
        db.scalars(
            select(AcademicYear)
            .where(AcademicYear.tenant_id == school.tenant_id, AcademicYear.school_id == school.id)
            .order_by(AcademicYear.starts_on.desc())
        ).all()
    )


def create_year(db: Session, school: School, body: AcademicYearCreate) -> AcademicYear:
    year = AcademicYear(
        tenant_id=school.tenant_id,
        school_id=school.id,
        name=body.name,
        starts_on=body.starts_on,
        ends_on=body.ends_on,
    )
    _add(db, year, "name", "An academic year with this name already exists")
    return year


def activate_year(db: Session, school: School, year_id: uuid.UUID) -> AcademicYear:
    """Make this the school's active year; the previous active year is archived."""
    year = _get(db, AcademicYear, school, year_id, "academic_year")
    if year.status == "archived":
        raise _invalid("An archived academic year cannot be reactivated")
    current = db.scalar(
        select(AcademicYear)
        .where(
            AcademicYear.tenant_id == school.tenant_id,
            AcademicYear.school_id == school.id,
            AcademicYear.status == "active",
        )
        .with_for_update()
    )
    if current is not None and current.id != year.id:
        current.status = "archived"
        db.flush()  # the partial unique index allows one active year at a time
    year.status = "active"
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise _conflict("status", "Another academic year was activated at the same time") from None
    return year


def list_terms(db: Session, school: School, year_id: uuid.UUID) -> list[Term]:
    _get(db, AcademicYear, school, year_id, "academic_year")
    return list(
        db.scalars(
            select(Term)
            .where(Term.tenant_id == school.tenant_id, Term.academic_year_id == year_id)
            .order_by(Term.starts_on)
        ).all()
    )


def create_term(db: Session, school: School, year_id: uuid.UUID, body: TermCreate) -> Term:
    # Locking the year serialises term creation in it, so two overlapping terms created at
    # the same time cannot both pass the overlap check below.
    year = _get(db, AcademicYear, school, year_id, "academic_year", lock=True)
    if body.starts_on < year.starts_on or body.ends_on > year.ends_on:
        raise _invalid("A term must fall inside its academic year")
    overlapping = db.scalar(
        select(Term.id).where(
            Term.tenant_id == school.tenant_id,
            Term.academic_year_id == year.id,
            Term.starts_on < body.ends_on,
            Term.ends_on > body.starts_on,
        )
    )
    if overlapping is not None:
        raise _conflict("starts_on", "This term overlaps another term of the year")
    term = Term(
        tenant_id=school.tenant_id,
        school_id=school.id,
        academic_year_id=year.id,
        name=body.name,
        starts_on=body.starts_on,
        ends_on=body.ends_on,
    )
    _add(db, term, "name", "A term with this name already exists in the year")
    return term


# --- Grade levels, fields, subjects ---------------------------------------------------------


def list_grade_levels(db: Session, school: School) -> list[GradeLevel]:
    return list(
        db.scalars(
            select(GradeLevel)
            .where(GradeLevel.tenant_id == school.tenant_id, GradeLevel.school_id == school.id)
            .order_by(GradeLevel.level)
        ).all()
    )


def create_grade_level(db: Session, school: School, body: GradeLevelCreate) -> GradeLevel:
    row = GradeLevel(
        tenant_id=school.tenant_id, school_id=school.id, name=body.name, level=body.level
    )
    _add(db, row, "level", "This grade level already exists")
    return row


def list_fields(db: Session, school: School) -> list[Field]:
    return list(
        db.scalars(
            select(Field)
            .where(Field.tenant_id == school.tenant_id, Field.school_id == school.id)
            .order_by(Field.name)
        ).all()
    )


def create_field(db: Session, school: School, body: FieldCreate) -> Field:
    row = Field(tenant_id=school.tenant_id, school_id=school.id, name=body.name, code=body.code)
    _add(db, row, "code", "A field with this code already exists")
    return row


def list_subjects(db: Session, school: School) -> list[Subject]:
    return list(
        db.scalars(
            select(Subject)
            .where(Subject.tenant_id == school.tenant_id, Subject.school_id == school.id)
            .order_by(Subject.name)
        ).all()
    )


def create_subject(db: Session, school: School, body: SubjectCreate) -> Subject:
    if body.grade_level_id is not None:
        _get(db, GradeLevel, school, body.grade_level_id, "grade_level")
    row = Subject(
        tenant_id=school.tenant_id,
        school_id=school.id,
        name=body.name,
        code=body.code,
        grade_level_id=body.grade_level_id,
    )
    _add(db, row, "code", "A subject with this code already exists")
    return row


# --- Classrooms -----------------------------------------------------------------------------


def _active_count(db: Session, classroom_id: uuid.UUID) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Enrollment)
            .where(Enrollment.classroom_id == classroom_id, Enrollment.status == "active")
        )
        or 0
    )


def _classroom_out(c: Classroom, enrolled: int) -> ClassroomOut:
    return ClassroomOut(
        id=c.id,
        school_id=c.school_id,
        academic_year_id=c.academic_year_id,
        grade_level_id=c.grade_level_id,
        field_id=c.field_id,
        name=c.name,
        capacity=c.capacity,
        status=c.status,
        enrolled=enrolled,
    )


def list_classrooms(
    db: Session, school: School, academic_year_id: uuid.UUID | None
) -> list[ClassroomOut]:
    counts = (
        select(Enrollment.classroom_id, func.count().label("n"))
        .where(Enrollment.tenant_id == school.tenant_id, Enrollment.status == "active")
        .group_by(Enrollment.classroom_id)
        .subquery()
    )
    stmt = (
        select(Classroom, func.coalesce(counts.c.n, 0))
        .outerjoin(counts, counts.c.classroom_id == Classroom.id)
        .where(Classroom.tenant_id == school.tenant_id, Classroom.school_id == school.id)
        .order_by(Classroom.name)
    )
    if academic_year_id is not None:
        stmt = stmt.where(Classroom.academic_year_id == academic_year_id)
    return [_classroom_out(c, n) for c, n in db.execute(stmt).all()]


def create_classroom(db: Session, school: School, body: ClassroomCreate) -> ClassroomOut:
    from school_api.modules.billing import entitlements

    entitlements.check(db, school.tenant_id, "classrooms")
    year = _get(db, AcademicYear, school, body.academic_year_id, "academic_year")
    if year.status == "archived":
        raise _invalid("Classes cannot be added to an archived academic year")
    _get(db, GradeLevel, school, body.grade_level_id, "grade_level")
    if body.field_id is not None:
        _get(db, Field, school, body.field_id, "field")
    row = Classroom(
        tenant_id=school.tenant_id,
        school_id=school.id,
        academic_year_id=year.id,
        grade_level_id=body.grade_level_id,
        field_id=body.field_id,
        name=body.name,
        capacity=body.capacity,
    )
    _add(db, row, "name", "A class with this name already exists in the year")
    return _classroom_out(row, 0)


# --- Enrollment -----------------------------------------------------------------------------


def _lock_classroom(db: Session, school: School, classroom_id: uuid.UUID) -> Classroom:
    """Row lock so concurrent enrollments cannot both pass the capacity check."""
    row = db.scalar(
        select(Classroom)
        .where(
            Classroom.tenant_id == school.tenant_id,
            Classroom.school_id == school.id,
            Classroom.id == classroom_id,
        )
        .with_for_update()
    )
    if row is None:
        raise not_found("classroom")
    return row


def _check_seat(db: Session, classroom: Classroom) -> None:
    if classroom.status != "active":
        raise _invalid("This class is archived")
    year = db.get(AcademicYear, classroom.academic_year_id)
    if year is None or year.status == "archived":
        raise _invalid("The academic year of this class is archived")
    if _active_count(db, classroom.id) >= classroom.capacity:
        raise _conflict("classroom_id", "This class is full")


def _enrollment_out(e: Enrollment, name: str) -> EnrollmentOut:
    return EnrollmentOut(
        id=e.id,
        classroom_id=e.classroom_id,
        student_user_id=e.student_user_id,
        student_name=name,
        status=e.status,
        created_at=e.created_at,
        ended_at=e.ended_at,
    )


def enroll(
    db: Session, school: School, classroom_id: uuid.UUID, student_user_id: uuid.UUID
) -> EnrollmentOut:
    classroom = _lock_classroom(db, school, classroom_id)
    student = _active_member(db, school, student_user_id, "student")
    if student is None:
        raise _invalid("student_user_id is not an active student of this school")
    _check_seat(db, classroom)
    row = Enrollment(
        tenant_id=school.tenant_id,
        school_id=school.id,
        classroom_id=classroom.id,
        academic_year_id=classroom.academic_year_id,
        student_user_id=student_user_id,
    )
    _add(db, row, "student_user_id", "This student already has a class in this academic year")
    user = db.get(User, student_user_id)
    return _enrollment_out(row, user.display_name if user else "")


def _active_enrollment(db: Session, school: School, enrollment_id: uuid.UUID) -> Enrollment:
    # Locked: a concurrent transfer and withdrawal of the same enrollment run one after the
    # other, and the second sees that it has already ended.
    row = _get(db, Enrollment, school, enrollment_id, "enrollment", lock=True)
    if row.status != "active":
        raise _conflict("status", "This enrollment has already ended")
    return row


def transfer(
    db: Session, school: School, enrollment_id: uuid.UUID, classroom_id: uuid.UUID
) -> EnrollmentOut:
    """Move a student to another class of the same year. The old row stays as history."""
    current = _active_enrollment(db, school, enrollment_id)
    if current.classroom_id == classroom_id:
        raise _invalid("The student is already in this class")
    target = _lock_classroom(db, school, classroom_id)
    if target.academic_year_id != current.academic_year_id:
        raise _invalid("A transfer must stay inside the same academic year")
    _check_seat(db, target)
    current.status = "transferred"
    current.ended_at = datetime.now(UTC)
    db.flush()  # frees the one-active-per-year slot
    row = Enrollment(
        tenant_id=school.tenant_id,
        school_id=school.id,
        classroom_id=target.id,
        academic_year_id=target.academic_year_id,
        student_user_id=current.student_user_id,
    )
    _add(db, row, "student_user_id", "The student was enrolled elsewhere at the same time")
    user = db.get(User, row.student_user_id)
    return _enrollment_out(row, user.display_name if user else "")


def withdraw(db: Session, school: School, enrollment_id: uuid.UUID) -> EnrollmentOut:
    row = _active_enrollment(db, school, enrollment_id)
    row.status = "withdrawn"
    row.ended_at = datetime.now(UTC)
    db.flush()
    user = db.get(User, row.student_user_id)
    return _enrollment_out(row, user.display_name if user else "")


def teaches(db: Session, school: School, classroom_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    return (
        db.scalar(
            select(TeacherAssignment.id).where(
                TeacherAssignment.tenant_id == school.tenant_id,
                TeacherAssignment.classroom_id == classroom_id,
                TeacherAssignment.teacher_user_id == user_id,
            )
        )
        is not None
        and _active_member(db, school, user_id, "teacher") is not None
    )


def roster(
    db: Session, access: TenantAccess, school: School, classroom_id: uuid.UUID
) -> list[EnrollmentOut]:
    """Staff with ROSTER_READ for the school, or a teacher assigned to this class."""
    classroom = _get(db, Classroom, school, classroom_id, "classroom")
    if not access.has_in_school(Permission.ROSTER_READ, school.id) and not teaches(
        db, school, classroom.id, access.principal.user.id
    ):
        raise forbidden()
    rows = db.execute(
        select(Enrollment, User.display_name)
        .join(User, User.id == Enrollment.student_user_id)
        .where(Enrollment.tenant_id == school.tenant_id, Enrollment.classroom_id == classroom.id)
        .order_by(Enrollment.status, User.display_name)
    ).all()
    return [_enrollment_out(e, name) for e, name in rows]


# --- Teacher assignments --------------------------------------------------------------------


def list_assignments(db: Session, school: School) -> list[TeacherAssignmentOut]:
    rows = db.execute(
        select(TeacherAssignment, Classroom.name, Subject.name, User.display_name)
        .join(Classroom, Classroom.id == TeacherAssignment.classroom_id)
        .join(Subject, Subject.id == TeacherAssignment.subject_id)
        .join(User, User.id == TeacherAssignment.teacher_user_id)
        .where(
            TeacherAssignment.tenant_id == school.tenant_id,
            TeacherAssignment.school_id == school.id,
        )
        .order_by(Classroom.name, Subject.name)
    ).all()
    return [
        TeacherAssignmentOut(
            id=a.id,
            classroom_id=a.classroom_id,
            classroom_name=c_name,
            subject_id=a.subject_id,
            subject_name=s_name,
            teacher_user_id=a.teacher_user_id,
            teacher_name=t_name,
        )
        for a, c_name, s_name, t_name in rows
    ]


def create_assignment(
    db: Session, school: School, body: TeacherAssignmentCreate
) -> TeacherAssignmentOut:
    classroom = _get(db, Classroom, school, body.classroom_id, "classroom")
    subject = _get(db, Subject, school, body.subject_id, "subject")
    if subject.grade_level_id is not None and subject.grade_level_id != classroom.grade_level_id:
        # A grade-specific subject (e.g. grade 7 maths) is taught only to classes of that grade.
        raise _invalid("subject_id belongs to another grade than the classroom")
    if _active_member(db, school, body.teacher_user_id, "teacher") is None:
        raise _invalid("teacher_user_id is not an active teacher of this school")
    row = TeacherAssignment(
        tenant_id=school.tenant_id,
        school_id=school.id,
        classroom_id=classroom.id,
        subject_id=subject.id,
        teacher_user_id=body.teacher_user_id,
    )
    _add(db, row, "teacher_user_id", "This teacher already teaches this subject to this class")
    teacher = db.get(User, body.teacher_user_id)
    return TeacherAssignmentOut(
        id=row.id,
        classroom_id=classroom.id,
        classroom_name=classroom.name,
        subject_id=subject.id,
        subject_name=subject.name,
        teacher_user_id=row.teacher_user_id,
        teacher_name=teacher.display_name if teacher else "",
    )


def delete_assignment(db: Session, school: School, assignment_id: uuid.UUID) -> TeacherAssignment:
    row = db.scalar(
        select(TeacherAssignment).where(
            TeacherAssignment.tenant_id == school.tenant_id,
            TeacherAssignment.school_id == school.id,
            TeacherAssignment.id == assignment_id,
        )
    )
    if row is None:
        raise not_found("assignment")
    # Local import: planning depends on academics, not the other way round at import time.
    from school_api.modules.planning.service import assignment_is_scheduled

    if assignment_is_scheduled(db, school, row.id):
        raise _conflict("assignment_id", "This assignment has timetable entries; remove them first")
    db.delete(row)
    db.flush()
    return row


# --- The caller's own classes ---------------------------------------------------------------


def my_classes(db: Session, access: TenantAccess) -> list[MyClassOut]:
    """Relationship-based: classes the caller teaches or attends, in non-archived years."""
    uid, tid = access.principal.user.id, access.tenant.id
    teacher_schools = {a.school_id for a in access.assignments if a.role == "teacher"}
    student_schools = {a.school_id for a in access.assignments if a.role == "student"}
    out: list[MyClassOut] = []
    if teacher_schools:
        rows = db.execute(
            select(TeacherAssignment, Classroom, AcademicYear.name, Subject.name)
            .join(Classroom, Classroom.id == TeacherAssignment.classroom_id)
            .join(AcademicYear, AcademicYear.id == Classroom.academic_year_id)
            .join(Subject, Subject.id == TeacherAssignment.subject_id)
            .where(
                TeacherAssignment.tenant_id == tid,
                TeacherAssignment.teacher_user_id == uid,
                TeacherAssignment.school_id.in_(teacher_schools),
                AcademicYear.status != "archived",
            )
            .order_by(Classroom.name, Subject.name)
        ).all()
        out += [
            MyClassOut(
                role="teacher",
                school_id=c.school_id,
                classroom_id=c.id,
                classroom_name=c.name,
                academic_year_name=year_name,
                subject_id=a.subject_id,
                subject_name=subject_name,
            )
            for a, c, year_name, subject_name in rows
        ]
    if student_schools:
        rows2 = db.execute(
            select(Classroom, AcademicYear.name)
            .join(Enrollment, Enrollment.classroom_id == Classroom.id)
            .join(AcademicYear, AcademicYear.id == Classroom.academic_year_id)
            .where(
                Enrollment.tenant_id == tid,
                Enrollment.student_user_id == uid,
                Enrollment.status == "active",
                Enrollment.school_id.in_(student_schools),
                AcademicYear.status != "archived",
            )
        ).all()
        out += [
            MyClassOut(
                role="student",
                school_id=c.school_id,
                classroom_id=c.id,
                classroom_name=c.name,
                academic_year_name=year_name,
                subject_id=None,
                subject_name=None,
            )
            for c, year_name in rows2
        ]
    return out
