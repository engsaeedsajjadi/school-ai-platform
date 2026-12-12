"""Academic planning (phase 4): weekly schedules, their entries, holidays, courses and
curriculum units.

Same rules as the academic structure: every row carries tenant_id and school_id, composite
foreign keys keep a row inside its school, and row-level security (migration 0008) keeps it
inside its tenant.

Timetable conflicts are refused by the database itself: three exclusion constraints forbid
two entries of one schedule from overlapping on the same weekday for the same classroom, the
same teacher, or the same room. Times are minutes after midnight and ranges are half-open,
so a period ending at 08:45 and the next starting at 08:45 do not clash.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base, CreatedAt, UUIDPk
from school_api.modules.academics.models import SchoolOwned, _in, _parent_fk, _school_fk

SCHEDULE_STATUSES = ("draft", "active", "archived")
HOLIDAY_KINDS = ("official", "school")
# Iranian week: 0 = شنبه (Saturday) ... 6 = جمعه (Friday).
WEEKDAYS = range(7)
NIL_UUID = "'00000000-0000-0000-0000-000000000000'::uuid"
SLOT = "int4range(start_minute, end_minute)"


class Schedule(SchoolOwned, Base):
    """A weekly timetable (برنامه هفتگی) of a school for one academic year, or one term of it.

    Drafts can be prepared side by side; at most one schedule is active per year and term.
    """

    __tablename__ = "schedules"
    __table_args__ = (
        _school_fk(),
        _parent_fk("academic_year_id", "academic_years"),
        _parent_fk("term_id", "terms"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_schedules_scope_id"),
        UniqueConstraint("academic_year_id", "name"),
        CheckConstraint(_in("status", SCHEDULE_STATUSES), name="status_valid"),
        Index(
            "uq_schedules_one_active",
            "academic_year_id",
            text(f"COALESCE(term_id, {NIL_UUID})"),
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    academic_year_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    term_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="draft", server_default="draft"
    )


class ScheduleEntry(SchoolOwned, Base):
    """One weekly slot: a teacher assignment (class + subject + teacher) on a weekday."""

    __tablename__ = "schedule_entries"
    __table_args__ = (
        _school_fk(),
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "schedule_id"],
            ["schedules.tenant_id", "schedules.school_id", "schedules.id"],
            ondelete="CASCADE",
        ),
        # classroom_id and teacher_user_id are copies of the assignment's, kept honest by this
        # key; the exclusion constraints below need them on the row.
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "teacher_assignment_id", "classroom_id", "teacher_user_id"],
            [
                "teacher_assignments.tenant_id",
                "teacher_assignments.school_id",
                "teacher_assignments.id",
                "teacher_assignments.classroom_id",
                "teacher_assignments.teacher_user_id",
            ],
            ondelete="RESTRICT",
        ),
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),
        CheckConstraint(
            "start_minute >= 0 AND end_minute <= 1440 AND end_minute > start_minute",
            name="minutes_ordered",
        ),
        ExcludeConstraint(
            ("schedule_id", "="),
            ("classroom_id", "="),
            ("weekday", "="),
            (text(SLOT), "&&"),
            name="ex_schedule_entries_classroom_overlap",
            using="gist",
        ),
        ExcludeConstraint(
            ("schedule_id", "="),
            ("teacher_user_id", "="),
            ("weekday", "="),
            (text(SLOT), "&&"),
            name="ex_schedule_entries_teacher_overlap",
            using="gist",
        ),
        ExcludeConstraint(
            ("schedule_id", "="),
            ("room", "="),
            ("weekday", "="),
            (text(SLOT), "&&"),
            name="ex_schedule_entries_room_overlap",
            using="gist",
            where=text("room IS NOT NULL"),
        ),
        Index("ix_schedule_entries_schedule", "schedule_id", "weekday", "start_minute"),
        Index("ix_schedule_entries_teacher", "teacher_user_id"),
        Index("ix_schedule_entries_assignment", "teacher_assignment_id"),
    )

    schedule_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    teacher_assignment_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    classroom_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    teacher_user_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    weekday: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    start_minute: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    end_minute: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    room: Mapped[str | None] = mapped_column(String(50), nullable=True)


class Holiday(UUIDPk, CreatedAt, Base):
    """A closed day or span (inclusive). school_id NULL = every school of the tenant."""

    __tablename__ = "holidays"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "school_id"], ["schools.tenant_id", "schools.id"], ondelete="CASCADE"
        ),
        CheckConstraint("ends_on >= starts_on", name="dates_ordered"),
        CheckConstraint("ends_on - starts_on < 62", name="span_limit"),
        CheckConstraint(_in("kind", HOLIDAY_KINDS), name="kind_valid"),
        Index("ix_holidays_tenant_dates", "tenant_id", "starts_on"),
        Index("ix_holidays_school", "school_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    school_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date] = mapped_column(Date, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class Course(SchoolOwned, Base):
    """A subject as taught to one grade in one academic year: the home of its curriculum."""

    __tablename__ = "courses"
    __table_args__ = (
        _school_fk(),
        _parent_fk("academic_year_id", "academic_years"),
        _parent_fk("subject_id", "subjects"),
        _parent_fk("grade_level_id", "grade_levels"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_courses_scope_id"),
        UniqueConstraint("academic_year_id", "subject_id", "grade_level_id"),
    )

    academic_year_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    grade_level_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CurriculumUnit(SchoolOwned, Base):
    """A unit (فصل / سرفصل) of a course, in teaching order."""

    __tablename__ = "curriculum_units"
    __table_args__ = (
        _school_fk(),
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "course_id"],
            ["courses.tenant_id", "courses.school_id", "courses.id"],
            ondelete="CASCADE",
        ),
        # Deferred, so a reorder can swap positions inside one transaction.
        UniqueConstraint(
            "course_id",
            "position",
            name="uq_curriculum_units_course_id_position",
            deferrable=True,
            initially="DEFERRED",
        ),
        # Lets learning content point at a unit of its own course (migration 0009).
        UniqueConstraint(
            "tenant_id", "school_id", "course_id", "id", name="uq_curriculum_units_scope_course_id"
        ),
        # Lets questions, exam questions and assignments name the unit they assess (0015).
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_curriculum_units_scope_id"),
        CheckConstraint("position >= 1", name="position_positive"),
        CheckConstraint(
            "planned_sessions IS NULL OR planned_sessions BETWEEN 1 AND 200",
            name="planned_sessions_range",
        ),
    )

    course_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    objectives: Mapped[str | None] = mapped_column(Text, nullable=True)
    planned_sessions: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)


def unit_fk(column: str = "unit_id") -> ForeignKeyConstraint:
    """(tenant_id, school_id, <column>) -> curriculum_units, cleared (only that column) when the
    unit is deleted: the work stays, it just no longer counts towards a unit (phase 10)."""
    return ForeignKeyConstraint(
        ["tenant_id", "school_id", column],
        ["curriculum_units.tenant_id", "curriculum_units.school_id", "curriculum_units.id"],
        ondelete=f"SET NULL ({column})",
    )
