"""Academic planning of one school: weekly schedules, holidays, the school calendar, courses
and their curriculum units.

The school comes from the path and is checked against the caller's scope by the router (same
rule as the academic structure: a school out of scope answers 404). Timetable clashes are
found here first, so the caller learns which entry they collide with, and refused again by
the database's exclusion constraints, which also hold under concurrent writes.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from school_api.core.errors import AppError, not_found
from school_api.modules.academics.models import (
    AcademicYear,
    Classroom,
    Enrollment,
    GradeLevel,
    Subject,
    TeacherAssignment,
    Term,
)
from school_api.modules.academics.service import _get
from school_api.modules.identity.models import User
from school_api.modules.planning.models import (
    Course,
    CurriculumUnit,
    Holiday,
    Schedule,
    ScheduleEntry,
)
from school_api.modules.planning.schemas import (
    CalendarDay,
    Conflict,
    CourseCreate,
    CourseUpdate,
    EntryCreate,
    EntryOut,
    HolidayCreate,
    MyTimetableEntry,
    ScheduleCreate,
    ScheduleUpdate,
    UnitCreate,
    UnitOrder,
    UnitUpdate,
    to_clock,
    to_minutes,
)
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import School

# The Iranian weekend. Thursday is a school day in most schools, so only Friday is listed.
WEEKEND = frozenset({6})
MAX_CALENDAR_DAYS = 92


def _conflict(field: str, message: str, details: dict[str, object] | None = None) -> AppError:
    return AppError(409, "conflict", message, {"field": field, **(details or {})})


def _invalid(message: str) -> AppError:
    return AppError(422, "validation_error", message)


def iran_weekday(day: date) -> int:
    """0 = شنبه (Saturday) ... 6 = جمعه (Friday)."""
    return (day.weekday() + 2) % 7


def school_today(school: School) -> date:
    return datetime.now(UTC).astimezone(ZoneInfo(school.timezone)).date()


# --- Schedules ------------------------------------------------------------------------------


def list_schedules(
    db: Session, school: School, academic_year_id: uuid.UUID | None
) -> list[Schedule]:
    query = select(Schedule).where(
        Schedule.tenant_id == school.tenant_id, Schedule.school_id == school.id
    )
    if academic_year_id is not None:
        query = query.where(Schedule.academic_year_id == academic_year_id)
    return list(db.scalars(query.order_by(Schedule.created_at.desc())).all())


def create_schedule(db: Session, school: School, body: ScheduleCreate) -> Schedule:
    year = _get(db, AcademicYear, school, body.academic_year_id, "academic year")
    if year.status == "archived":
        raise _invalid("academic_year_id is archived")
    if body.term_id is not None:
        term = _get(db, Term, school, body.term_id, "term")
        if term.academic_year_id != year.id:
            raise _invalid("term_id belongs to another academic year")
    row = Schedule(
        tenant_id=school.tenant_id,
        school_id=school.id,
        academic_year_id=year.id,
        term_id=body.term_id,
        name=body.name,
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise _conflict("name", "A schedule with this name exists in this academic year") from None
    return row


def update_schedule(
    db: Session, school: School, schedule_id: uuid.UUID, body: ScheduleUpdate
) -> Schedule:
    row = _get(db, Schedule, school, schedule_id, "schedule", lock=True)
    if body.name is not None:
        row.name = body.name
    if body.status is not None and body.status != row.status:
        if body.status == "draft":
            raise _invalid("a schedule cannot go back to draft; archive it instead")
        if body.status == "active":
            year = _get(db, AcademicYear, school, row.academic_year_id, "academic year")
            if year.status == "archived":
                raise _invalid("the academic year of this schedule is archived")
            # One active schedule per year and term: the one it replaces is archived.
            db.execute(
                update(Schedule)
                .where(
                    Schedule.tenant_id == school.tenant_id,
                    Schedule.academic_year_id == row.academic_year_id,
                    Schedule.term_id.is_(None)
                    if row.term_id is None
                    else Schedule.term_id == row.term_id,
                    Schedule.status == "active",
                    Schedule.id != row.id,
                )
                .values(status="archived")
            )
        row.status = body.status
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise _conflict(
            "status", "Another schedule was changed at the same time; try again"
        ) from None
    return row


def delete_schedule(db: Session, school: School, schedule_id: uuid.UUID) -> Schedule:
    row = _get(db, Schedule, school, schedule_id, "schedule", lock=True)
    if row.status == "active":
        raise _conflict("status", "An active schedule cannot be deleted; archive it first")
    db.delete(row)
    db.flush()
    return row


def _entry_query() -> Select[ScheduleEntry, str, uuid.UUID, str, str]:
    return (
        select(ScheduleEntry, Classroom.name, Subject.id, Subject.name, User.display_name)
        .join(TeacherAssignment, TeacherAssignment.id == ScheduleEntry.teacher_assignment_id)
        .join(Classroom, Classroom.id == ScheduleEntry.classroom_id)
        .join(Subject, Subject.id == TeacherAssignment.subject_id)
        .join(User, User.id == ScheduleEntry.teacher_user_id)
    )


def _entry_out(
    e: ScheduleEntry, classroom: str, subject_id: uuid.UUID, subject: str, teacher: str
) -> EntryOut:
    return EntryOut(
        id=e.id,
        schedule_id=e.schedule_id,
        teacher_assignment_id=e.teacher_assignment_id,
        weekday=e.weekday,
        starts_at=to_clock(e.start_minute),
        ends_at=to_clock(e.end_minute),
        room=e.room,
        classroom_id=e.classroom_id,
        classroom_name=classroom,
        subject_id=subject_id,
        subject_name=subject,
        teacher_user_id=e.teacher_user_id,
        teacher_name=teacher,
    )


def list_entries(db: Session, school: School, schedule_id: uuid.UUID) -> list[EntryOut]:
    schedule = _get(db, Schedule, school, schedule_id, "schedule")
    rows = db.execute(
        _entry_query()
        .where(
            ScheduleEntry.tenant_id == school.tenant_id, ScheduleEntry.schedule_id == schedule.id
        )
        .order_by(ScheduleEntry.weekday, ScheduleEntry.start_minute, Classroom.name)
    ).all()
    return [_entry_out(*r) for r in rows]


def find_conflicts(
    db: Session,
    schedule: Schedule,
    *,
    classroom_id: uuid.UUID,
    teacher_user_id: uuid.UUID,
    room: str | None,
    weekday: int,
    start: int,
    end: int,
) -> list[Conflict]:
    """Entries of the schedule that overlap [start, end) on the weekday and share the
    classroom, the teacher or the room."""
    rows = db.execute(
        _entry_query().where(
            ScheduleEntry.tenant_id == schedule.tenant_id,
            ScheduleEntry.schedule_id == schedule.id,
            ScheduleEntry.weekday == weekday,
            ScheduleEntry.start_minute < end,
            ScheduleEntry.end_minute > start,
        )
    ).all()
    out: list[Conflict] = []
    for row in rows:
        entry = row[0]
        if entry.classroom_id == classroom_id:
            out.append(Conflict(kind="classroom", entry=_entry_out(*row)))
        if entry.teacher_user_id == teacher_user_id:
            out.append(Conflict(kind="teacher", entry=_entry_out(*row)))
        if room is not None and entry.room == room:
            out.append(Conflict(kind="room", entry=_entry_out(*row)))
    return out


def create_entry(
    db: Session, school: School, schedule_id: uuid.UUID, body: EntryCreate
) -> EntryOut:
    # The lock serialises writers of one schedule, so the conflict check below stays true
    # until commit; the exclusion constraints back it up regardless.
    schedule = _get(db, Schedule, school, schedule_id, "schedule", lock=True)
    if schedule.status == "archived":
        raise _conflict("schedule_id", "An archived schedule cannot be changed")
    assignment = _get(db, TeacherAssignment, school, body.teacher_assignment_id, "assignment")
    classroom = _get(db, Classroom, school, assignment.classroom_id, "classroom")
    if classroom.academic_year_id != schedule.academic_year_id:
        raise _invalid("the assignment's classroom belongs to another academic year")
    start, end = to_minutes(body.starts_at), to_minutes(body.ends_at)
    conflicts = find_conflicts(
        db,
        schedule,
        classroom_id=classroom.id,
        teacher_user_id=assignment.teacher_user_id,
        room=body.room,
        weekday=body.weekday,
        start=start,
        end=end,
    )
    if conflicts:
        raise AppError(
            409,
            "schedule_conflict",
            "This slot overlaps another entry of the schedule",
            {"conflicts": [c.model_dump(mode="json") for c in conflicts]},
        )
    row = ScheduleEntry(
        tenant_id=school.tenant_id,
        school_id=school.id,
        schedule_id=schedule.id,
        teacher_assignment_id=assignment.id,
        classroom_id=classroom.id,
        teacher_user_id=assignment.teacher_user_id,
        weekday=body.weekday,
        start_minute=start,
        end_minute=end,
        room=body.room,
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise AppError(
            409, "schedule_conflict", "This slot overlaps another entry of the schedule"
        ) from None
    subject = db.get(Subject, assignment.subject_id)
    teacher = db.get(User, assignment.teacher_user_id)
    return _entry_out(
        row,
        classroom.name,
        assignment.subject_id,
        subject.name if subject else "",
        teacher.display_name if teacher else "",
    )


def delete_entry(
    db: Session, school: School, schedule_id: uuid.UUID, entry_id: uuid.UUID
) -> ScheduleEntry:
    schedule = _get(db, Schedule, school, schedule_id, "schedule", lock=True)
    if schedule.status == "archived":
        raise _conflict("schedule_id", "An archived schedule cannot be changed")
    row = db.scalar(
        select(ScheduleEntry).where(
            ScheduleEntry.tenant_id == school.tenant_id,
            ScheduleEntry.schedule_id == schedule.id,
            ScheduleEntry.id == entry_id,
        )
    )
    if row is None:
        raise not_found("entry")
    db.delete(row)
    db.flush()
    return row


def assignment_is_scheduled(db: Session, school: School, assignment_id: uuid.UUID) -> bool:
    return (
        db.scalar(
            select(func.count())
            .select_from(ScheduleEntry)
            .where(
                ScheduleEntry.tenant_id == school.tenant_id,
                ScheduleEntry.teacher_assignment_id == assignment_id,
            )
        )
        or 0
    ) > 0


def my_timetable(
    db: Session,
    access: TenantAccess,
    on: date | None,
    *,
    student_user_id: uuid.UUID | None = None,
    student_school_ids: Sequence[uuid.UUID] = (),
) -> list[MyTimetableEntry]:
    """Relationship-based: the active weekly schedule of the classes the caller teaches or
    attends. A term schedule applies only while its term runs (on `on`, by default today in
    the school's time zone); a year-wide one applies while its year is not archived."""
    uid, tid = access.principal.user.id, access.tenant.id
    roles: dict[str, set[uuid.UUID | None]] = {
        "teacher": {a.school_id for a in access.assignments if a.role == "teacher"},
        "student": {a.school_id for a in access.assignments if a.role == "student"},
    }
    if student_user_id is not None:  # a guardian's checked child: their classes only
        uid = student_user_id
        roles = {"teacher": set(), "student": set(student_school_ids)}
    out: list[MyTimetableEntry] = []
    for role, schools in roles.items():
        schools.discard(None)
        if not schools:
            continue
        query = (
            _entry_query()
            .add_columns(Schedule, Term)
            .join(Schedule, Schedule.id == ScheduleEntry.schedule_id)
            .join(AcademicYear, AcademicYear.id == Schedule.academic_year_id)
            .outerjoin(Term, Term.id == Schedule.term_id)
            .where(
                ScheduleEntry.tenant_id == tid,
                ScheduleEntry.school_id.in_(schools),
                Schedule.status == "active",
                AcademicYear.status != "archived",
            )
        )
        if role == "teacher":
            query = query.where(ScheduleEntry.teacher_user_id == uid)
        else:
            query = query.where(
                ScheduleEntry.classroom_id.in_(
                    select(Enrollment.classroom_id).where(
                        Enrollment.tenant_id == tid,
                        Enrollment.student_user_id == uid,
                        Enrollment.status == "active",
                    )
                )
            )
        rows = db.execute(query.order_by(ScheduleEntry.weekday, ScheduleEntry.start_minute)).all()
        school_tz = {
            s.id: s
            for s in db.scalars(
                select(School).where(School.tenant_id == tid, School.id.in_(schools))
            )
        }
        for entry, classroom, subject_id, subject, teacher, schedule, term in rows:
            if term is not None:
                day = on or school_today(school_tz[entry.school_id])
                if not term.starts_on <= day <= term.ends_on:
                    continue
            base = _entry_out(entry, classroom, subject_id, subject, teacher)
            out.append(
                MyTimetableEntry(
                    **base.model_dump(),
                    role=role,
                    school_id=entry.school_id,
                    schedule_name=schedule.name,
                )
            )
    out.sort(key=lambda e: (e.weekday, e.starts_at))
    return out


# --- Holidays and calendar ------------------------------------------------------------------


def list_holidays(
    db: Session,
    tenant_id: uuid.UUID,
    school_id: uuid.UUID | None,
    start: date | None,
    end: date | None,
    *,
    tenant_only: bool = False,
) -> list[Holiday]:
    """Holidays of the school plus the tenant-wide ones (school_id None), or only the
    tenant-wide ones."""
    query = select(Holiday).where(Holiday.tenant_id == tenant_id)
    if tenant_only or school_id is None:
        query = query.where(Holiday.school_id.is_(None))
    else:
        query = query.where(or_(Holiday.school_id.is_(None), Holiday.school_id == school_id))
    if start is not None:
        query = query.where(Holiday.ends_on >= start)
    if end is not None:
        query = query.where(Holiday.starts_on <= end)
    return list(db.scalars(query.order_by(Holiday.starts_on, Holiday.name)).all())


def create_holiday(
    db: Session,
    tenant_id: uuid.UUID,
    school_id: uuid.UUID | None,
    body: HolidayCreate,
    actor_id: uuid.UUID,
) -> Holiday:
    row = Holiday(
        tenant_id=tenant_id,
        school_id=school_id,
        name=body.name,
        kind=body.kind,
        starts_on=body.starts_on,
        ends_on=body.ends_on,
        created_by_user_id=actor_id,
    )
    db.add(row)
    db.flush()
    return row


def delete_holiday(
    db: Session, tenant_id: uuid.UUID, school_id: uuid.UUID | None, holiday_id: uuid.UUID
) -> Holiday:
    """Only through the level it was created at: a school cannot remove a tenant holiday."""
    query = select(Holiday).where(Holiday.tenant_id == tenant_id, Holiday.id == holiday_id)
    query = query.where(
        Holiday.school_id.is_(None) if school_id is None else Holiday.school_id == school_id
    )
    row = db.scalar(query)
    if row is None:
        raise not_found("holiday")
    db.delete(row)
    db.flush()
    return row


def calendar(db: Session, school: School, start: date, end: date) -> list[CalendarDay]:
    if end < start:
        raise _invalid("to must not be before from")
    if (end - start).days >= MAX_CALENDAR_DAYS:
        raise _invalid(f"a calendar spans at most {MAX_CALENDAR_DAYS} days")
    holidays = list_holidays(db, school.tenant_id, school.id, start, end)
    terms = db.scalars(
        select(Term)
        .join(AcademicYear, AcademicYear.id == Term.academic_year_id)
        .where(
            Term.tenant_id == school.tenant_id,
            Term.school_id == school.id,
            AcademicYear.status != "archived",
            Term.ends_on >= start,
            Term.starts_on <= end,
        )
        .order_by(Term.starts_on)
    ).all()
    days: list[CalendarDay] = []
    day = start
    while day <= end:
        names = [h.name for h in holidays if h.starts_on <= day <= h.ends_on]
        term = next((t for t in terms if t.starts_on <= day <= t.ends_on), None)
        weekday = iran_weekday(day)
        weekend = weekday in WEEKEND
        days.append(
            CalendarDay(
                date=day,
                weekday=weekday,
                weekend=weekend,
                holidays=names,
                term_name=term.name if term else None,
                school_day=term is not None and not weekend and not names,
            )
        )
        day += timedelta(days=1)
    return days


# --- Courses and curriculum units -----------------------------------------------------------


def list_courses(db: Session, school: School, academic_year_id: uuid.UUID | None) -> list[Course]:
    query = select(Course).where(
        Course.tenant_id == school.tenant_id, Course.school_id == school.id
    )
    if academic_year_id is not None:
        query = query.where(Course.academic_year_id == academic_year_id)
    return list(db.scalars(query.order_by(Course.title)).all())


def create_course(db: Session, school: School, body: CourseCreate) -> Course:
    year = _get(db, AcademicYear, school, body.academic_year_id, "academic year")
    subject = _get(db, Subject, school, body.subject_id, "subject")
    grade = _get(db, GradeLevel, school, body.grade_level_id, "grade level")
    if subject.grade_level_id is not None and subject.grade_level_id != grade.id:
        raise _invalid("subject_id belongs to another grade")
    row = Course(
        tenant_id=school.tenant_id,
        school_id=school.id,
        academic_year_id=year.id,
        subject_id=subject.id,
        grade_level_id=grade.id,
        title=body.title,
        description=body.description,
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise _conflict(
            "subject_id", "This subject already has a course for this grade and year"
        ) from None
    return row


def get_course(db: Session, school: School, course_id: uuid.UUID, *, lock: bool = False) -> Course:
    return _get(db, Course, school, course_id, "course", lock=lock)


def update_course(db: Session, school: School, course_id: uuid.UUID, body: CourseUpdate) -> Course:
    row = get_course(db, school, course_id)
    fields = body.model_dump(exclude_unset=True)
    if "title" in fields and fields["title"] is None:
        raise _invalid("title cannot be empty")
    for key, value in fields.items():
        setattr(row, key, value)
    row.updated_at = datetime.now(UTC)
    db.flush()
    return row


def delete_course(db: Session, school: School, course_id: uuid.UUID) -> Course:
    from school_api.modules.lms.service import course_in_use

    row = get_course(db, school, course_id)
    if course_in_use(db, row.id):
        raise _conflict("course_id", "Learning content or paths use this course")
    db.delete(row)
    db.flush()
    return row


def list_units(db: Session, school: School, course_id: uuid.UUID) -> list[CurriculumUnit]:
    course = get_course(db, school, course_id)
    return list(
        db.scalars(
            select(CurriculumUnit)
            .where(
                CurriculumUnit.tenant_id == school.tenant_id,
                CurriculumUnit.course_id == course.id,
            )
            .order_by(CurriculumUnit.position)
        ).all()
    )


def create_unit(
    db: Session, school: School, course_id: uuid.UUID, body: UnitCreate
) -> CurriculumUnit:
    # Locking the course serialises appends, so two new units never take the same position.
    course = get_course(db, school, course_id, lock=True)
    last = db.scalar(
        select(func.max(CurriculumUnit.position)).where(
            CurriculumUnit.tenant_id == school.tenant_id, CurriculumUnit.course_id == course.id
        )
    )
    row = CurriculumUnit(
        tenant_id=school.tenant_id,
        school_id=school.id,
        course_id=course.id,
        position=(last or 0) + 1,
        title=body.title,
        objectives=body.objectives,
        planned_sessions=body.planned_sessions,
    )
    db.add(row)
    db.flush()
    return row


def _unit(db: Session, school: School, course: Course, unit_id: uuid.UUID) -> CurriculumUnit:
    row = db.scalar(
        select(CurriculumUnit).where(
            CurriculumUnit.tenant_id == school.tenant_id,
            CurriculumUnit.course_id == course.id,
            CurriculumUnit.id == unit_id,
        )
    )
    if row is None:
        raise not_found("unit")
    return row


def update_unit(
    db: Session, school: School, course_id: uuid.UUID, unit_id: uuid.UUID, body: UnitUpdate
) -> CurriculumUnit:
    row = _unit(db, school, get_course(db, school, course_id), unit_id)
    fields = body.model_dump(exclude_unset=True)
    if "title" in fields and fields["title"] is None:
        raise _invalid("title cannot be empty")
    for key, value in fields.items():
        setattr(row, key, value)
    db.flush()
    return row


def _renumber(db: Session, units: list[CurriculumUnit]) -> None:
    for position, unit in enumerate(units, start=1):
        unit.position = position
    db.flush()


def delete_unit(
    db: Session, school: School, course_id: uuid.UUID, unit_id: uuid.UUID
) -> CurriculumUnit:
    from school_api.modules.lms.service import unit_in_use

    course = get_course(db, school, course_id, lock=True)
    row = _unit(db, school, course, unit_id)
    if unit_in_use(db, row.id):
        raise _conflict("unit_id", "Learning content is filed under this unit")
    db.delete(row)
    db.flush()
    _renumber(db, list_units(db, school, course.id))
    return row


def reorder_units(
    db: Session, school: School, course_id: uuid.UUID, body: UnitOrder
) -> list[CurriculumUnit]:
    course = get_course(db, school, course_id, lock=True)
    units = list_units(db, school, course.id)
    by_id = {u.id: u for u in units}
    if len(body.unit_ids) != len(set(body.unit_ids)) or set(body.unit_ids) != set(by_id):
        raise _invalid("unit_ids must list every unit of the course exactly once")
    _renumber(db, [by_id[i] for i in body.unit_ids])
    return [by_id[i] for i in body.unit_ids]
