"""Class attendance (phase 8): who was absent, late or excused in a lesson.

A record belongs to a teacher assignment (class + subject + teacher) on a date: one lesson
of a subject per class per day. Present is the default and is recorded only when a teacher
marks the whole class, so "no record" and "present" both mean the student was not missed.
Guardians are told about absent and late (not about excused, which the school already knows).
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
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base
from school_api.modules.academics.models import SchoolOwned, _in, _school_fk

ATTENDANCE_STATUSES = ("present", "absent", "late", "excused")


class AttendanceRecord(SchoolOwned, Base):
    __tablename__ = "attendance_records"
    __table_args__ = (
        _school_fk(),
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
            name="fk_attendance_records_assignment",
        ),
        CheckConstraint(_in("status", ATTENDANCE_STATUSES), name="status_valid"),
        CheckConstraint(
            "(status = 'late') = (late_minutes IS NOT NULL)", name="late_minutes_only_late"
        ),
        CheckConstraint(
            "late_minutes IS NULL OR late_minutes BETWEEN 1 AND 600", name="late_range"
        ),
        CheckConstraint("note IS NULL OR char_length(note) <= 500", name="note_length"),
        CheckConstraint("row_version >= 1", name="row_version_positive"),
        UniqueConstraint("teacher_assignment_id", "on_date", "student_user_id"),
        Index("ix_attendance_records_student", "student_user_id", "on_date"),
        Index("ix_attendance_records_class_day", "classroom_id", "on_date"),
    )

    teacher_assignment_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    classroom_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    # Copy of the assignment's teacher, kept honest by the composite key (like schedule slots).
    teacher_user_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    on_date: Mapped[date] = mapped_column(Date, nullable=False)
    student_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    late_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    recorded_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
