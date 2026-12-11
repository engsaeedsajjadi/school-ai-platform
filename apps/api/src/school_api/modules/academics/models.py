"""Academic structure of a school: years, terms, grades, fields, subjects, classrooms,
enrollments and teacher assignments.

Every table carries tenant_id and school_id. Composite foreign keys on (tenant_id, school_id,
parent_id) make it impossible, at the database level, for a row to point at a parent in
another school or tenant. Row-level security: migration 0003.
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
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base, CreatedAt, UUIDPk

CODE_PATTERN = r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$"
YEAR_STATUSES = ("planned", "active", "archived")
ENROLLMENT_STATUSES = ("active", "transferred", "withdrawn")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _school_fk() -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["tenant_id", "school_id"], ["schools.tenant_id", "schools.id"], ondelete="CASCADE"
    )


def _parent_fk(column: str, table: str) -> ForeignKeyConstraint:
    """(tenant_id, school_id, <column>) -> <table>(tenant_id, school_id, id)."""
    return ForeignKeyConstraint(
        ["tenant_id", "school_id", column],
        [f"{table}.tenant_id", f"{table}.school_id", f"{table}.id"],
        ondelete="RESTRICT",
    )


class SchoolOwned(UUIDPk, CreatedAt):
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    school_id: Mapped[uuid.UUID] = mapped_column(nullable=False)


class AcademicYear(SchoolOwned, Base):
    __tablename__ = "academic_years"
    __table_args__ = (
        _school_fk(),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_academic_years_scope_id"),
        UniqueConstraint("school_id", "name"),
        CheckConstraint("ends_on > starts_on", name="dates_ordered"),
        CheckConstraint(_in("status", YEAR_STATUSES), name="status_valid"),
        # At most one active year per school.
        Index(
            "uq_academic_years_one_active",
            "school_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="planned", server_default="planned"
    )


class Term(SchoolOwned, Base):
    __tablename__ = "terms"
    __table_args__ = (
        _school_fk(),
        _parent_fk("academic_year_id", "academic_years"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_terms_scope_id"),
        UniqueConstraint("academic_year_id", "name"),
        CheckConstraint("ends_on > starts_on", name="dates_ordered"),
    )

    academic_year_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date] = mapped_column(Date, nullable=False)


class GradeLevel(SchoolOwned, Base):
    """پایه تحصیلی (1 تا 12). Named grade_levels: "grades" is kept for scores (phase 6)."""

    __tablename__ = "grade_levels"
    __table_args__ = (
        _school_fk(),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_grade_levels_scope_id"),
        UniqueConstraint("school_id", "level"),
        CheckConstraint("level BETWEEN 1 AND 12", name="level_range"),
    )

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    level: Mapped[int] = mapped_column(SmallInteger, nullable=False)


class Field(SchoolOwned, Base):
    """رشته تحصیلی (e.g. ریاضی فیزیک)."""

    __tablename__ = "fields"
    __table_args__ = (
        _school_fk(),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_fields_scope_id"),
        UniqueConstraint("school_id", "code"),
        CheckConstraint(f"code ~ '{CODE_PATTERN}'", name="code_format"),
    )

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(63), nullable=False)


class Subject(SchoolOwned, Base):
    """درس. Optionally tied to one grade level."""

    __tablename__ = "subjects"
    __table_args__ = (
        _school_fk(),
        _parent_fk("grade_level_id", "grade_levels"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_subjects_scope_id"),
        UniqueConstraint("school_id", "code"),
        CheckConstraint(f"code ~ '{CODE_PATTERN}'", name="code_format"),
    )

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(63), nullable=False)
    grade_level_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)


class Classroom(SchoolOwned, Base):
    """A class (کلاس) of one grade in one academic year."""

    __tablename__ = "classrooms"
    __table_args__ = (
        _school_fk(),
        _parent_fk("academic_year_id", "academic_years"),
        _parent_fk("grade_level_id", "grade_levels"),
        _parent_fk("field_id", "fields"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_classrooms_scope_id"),
        UniqueConstraint("academic_year_id", "name"),
        CheckConstraint("capacity BETWEEN 1 AND 200", name="capacity_range"),
        CheckConstraint(_in("status", ("active", "archived")), name="status_valid"),
    )

    academic_year_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    grade_level_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    field_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    capacity: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
    )


class Enrollment(SchoolOwned, Base):
    """A student in a classroom. History is kept: a transfer ends one row and starts another."""

    __tablename__ = "enrollments"
    __table_args__ = (
        _school_fk(),
        _parent_fk("classroom_id", "classrooms"),
        _parent_fk("academic_year_id", "academic_years"),
        CheckConstraint(_in("status", ENROLLMENT_STATUSES), name="status_valid"),
        CheckConstraint("(status = 'active') = (ended_at IS NULL)", name="ended_iff_not_active"),
        # One active class per student per academic year.
        Index(
            "uq_enrollments_one_active_per_year",
            "academic_year_id",
            "student_user_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        Index("ix_enrollments_classroom", "classroom_id"),
        Index("ix_enrollments_student", "student_user_id"),
    )

    classroom_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    academic_year_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    student_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TeacherAssignment(SchoolOwned, Base):
    """Teacher X teaches subject Y to classroom Z. The teacher's data scope."""

    __tablename__ = "teacher_assignments"
    __table_args__ = (
        _school_fk(),
        _parent_fk("classroom_id", "classrooms"),
        _parent_fk("subject_id", "subjects"),
        UniqueConstraint("classroom_id", "subject_id", "teacher_user_id"),
        # Target of schedule_entries' composite key, so a timetable slot always carries the
        # classroom and teacher of its assignment (phase 4 conflict constraints use them).
        UniqueConstraint(
            "tenant_id",
            "school_id",
            "id",
            "classroom_id",
            "teacher_user_id",
            name="uq_teacher_assignments_scope_slot",
        ),
        Index("ix_teacher_assignments_teacher", "teacher_user_id"),
    )

    classroom_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    teacher_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
